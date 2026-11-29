'use strict';
const $ = id => document.getElementById(id);
const escapeHtml = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let data, tracksById, recordingsById, mode = 'all', limit = 30, recordingLimit = 9, toastTimer;
let searchTimer, routeVersion = 0;
const detailCache = new Map();
let newTracks = new Set(), changedRecordings = new Set();
let saved = new Set();
try { const stored = JSON.parse(localStorage.getItem('pyka-signal-saved') || '[]'); if (Array.isArray(stored)) saved = new Set(stored.filter(x => typeof x === 'string')); } catch {}
const number = n => new Intl.NumberFormat().format(n);
const stamp = n => { n = Math.floor(n || 0); return `${Math.floor(n / 3600)}:${String(Math.floor(n / 60) % 60).padStart(2, '0')}:${String(n % 60).padStart(2, '0')}`; };
const date = value => value ? new Date(`${value}T12:00:00`).toLocaleDateString(undefined, {month:'short',day:'numeric',year:'numeric'}) : 'Date unknown';
function notify(message) { $('toast').textContent = message; $('toast').hidden = false; clearTimeout(toastTimer); toastTimer = setTimeout(() => $('toast').hidden = true, 2300); }
function recordingDate(r) {
  return r.startTime ? date(r.date) + ' · ' + r.startTime : date(r.date);
}
let filterCache;
function filterTracks() {
  const query = $('search').value.trim().toLocaleLowerCase(), recording = $('recording-filter').value;
  const sort = $('sort').value;
  const key = JSON.stringify([query, recording, sort, mode]);
  if (filterCache?.key === key) return filterCache.rows;
  const pool = recording === 'all' ? data.tracks : [...recordingsById.get(recording).entries.keys()].map(id => tracksById.get(id));
  const filtered = pool.filter(t => {
    const entry = recording === 'all' ? null : recordingsById.get(recording)?.entries.get(t.id);
    return (recording === 'all' || entry) && (!query || t.searchText.includes(query)) &&
      (mode !== 'saved' || saved.has(t.id)) && (mode !== 'new' || newTracks.has(t.id));
  });
  const metric = t => recording === 'all' ? t.detections : recordingsById.get(recording).entries.get(t.id).detections;
  filtered.sort((a,b) => sort === 'title' ? a.title.localeCompare(b.title) : sort === 'detections' ? metric(b) - metric(a) || a.title.localeCompare(b.title) : b.recordings.length - a.recordings.length || metric(b) - metric(a) || a.title.localeCompare(b.title));
  filterCache = {key, rows: filtered};
  return filtered;
}
function render() {
  const filtered = filterTracks(), recording = $('recording-filter').value;
  $('saved-count').textContent = [...saved].filter(id => tracksById.has(id)).length;
  $('tracks').innerHTML = filtered.slice(0,limit).map((t,i) => {
    const entry = recording === 'all' ? null : recordingsById.get(recording).entries.get(t.id);
    return `<tr><td>${String(i+1).padStart(2,'0')}</td><td><button class="track-button" data-track="${t.id}">${escapeHtml(t.title)}</button><span class="track-artist">${escapeHtml(t.artist)}</span></td><td>${number(t.recordings.length)}</td><td>${number(entry ? entry.detections : t.detections)}</td><td><button class="save ${saved.has(t.id) ? 'saved' : ''}" data-save="${t.id}" aria-pressed="${saved.has(t.id)}" aria-label="${saved.has(t.id) ? 'Unsave' : 'Save'} ${escapeHtml(t.title)}">${saved.has(t.id) ? '♥' : '♡'}</button></td></tr>`;
  }).join('') || '<tr><td colspan="5">No tracks here yet. Try another filter or save a few finds.</td></tr>';
  $('result-count').textContent = `Showing ${Math.min(limit,filtered.length)} of ${number(filtered.length)} tracks · recordings = appearances in files; detections = matched samples`;
  $('more').hidden = filtered.length <= limit;
  $('download').disabled = !filtered.length;
}
function showDetail(html) { $('detail-content').innerHTML = html; if (!$('detail').open) $('detail').showModal(); }
function trackDetail(id) {
  const t = tracksById.get(id); if (!t) return;
  const search = `https://www.youtube.com/results?search_query=${encodeURIComponent(`${t.artist} ${t.title}`)}`;
  showDetail(`<h2 class="detail-title">${escapeHtml(t.title)}</h2><p class="detail-sub">${escapeHtml(t.artist)} · ${number(t.recordings.length)} recording${t.recordings.length === 1 ? '' : 's'} · ${number(t.detections)} detections</p><a class="external" href="${escapeHtml(search)}" target="_blank" rel="noopener noreferrer">Search for this track on YouTube ↗</a><p class="detail-sub">Where the signal appeared. Open a recording for sample detection times.</p><ul class="detail-list">${t.recordings.map(rid => { const r = recordingsById.get(rid), entry = r.entries.get(id); return `<li><div><button data-recording="${rid}">${escapeHtml(r.name)}</button><small>${recordingDate(r)}</small></div><small>${entry.detections} detections · Open recording for times</small></li>`; }).join('')}</ul>`);
}
async function recordingDetail(id, version) {
  const summary = recordingsById.get(id); if (!summary) return;
  showDetail('<p role="status">Loading recording details…</p>');
  let r;
  try {
    if (!detailCache.has(id)) {
      const response = await fetch('./data/' + summary.detail);
      if (!response.ok) throw new Error('Recording unavailable');
      detailCache.set(id, await response.json());
    }
    r = detailCache.get(id);
  } catch {
    if (version === routeVersion) showDetail('<p>Could not load this recording. Please try again.</p><button class="text-button" data-retry>Try again</button>');
    return;
  }
  if (version !== routeVersion) return;
  const entries = [...r.tracks].sort((a,b) => (a.times[0] ?? Infinity) - (b.times[0] ?? Infinity));
  const last = Math.max(1,...entries.flatMap(t => t.times));
  const end = Math.max(last,r.duration || 0);
  const marks = entries.flatMap(t => t.times.map(time => `<i style="left:${Math.min(99.5,100*time/end)}%" title="${escapeHtml(tracksById.get(t.id).title)} · ${stamp(time)}"></i>`)).join('');
  showDetail(`<h2 class="detail-title">${escapeHtml(r.name)}</h2><p class="detail-sub">${recordingDate(summary)} · ${r.tracks.length} candidate tracks · ${r.complete ? 'Sampling complete' : 'Partial scan'}<br>${number(r.matched)} / ${number(r.samples)} samples matched${r.duration ? ` · ${stamp(r.duration)} recording length` : ''}</p><div class="timeline" role="img" aria-label="Sample detections across the recording">${marks}</div><div class="timeline-labels"><span>0:00:00</span><span>${r.duration ? 'Recording end' : 'Last detection'} · ${stamp(end)}</span></div><p class="detail-sub">Each mark is a detection, not a song boundary. Blank spaces may include music that wasn't identified.</p><ul class="detail-list">${entries.map(e => { const t = tracksById.get(e.id); return `<li><div><button data-track="${e.id}">${escapeHtml(t.title)}</button><small>${escapeHtml(t.artist)}</small></div><small>${e.times.length ? stamp(e.times[0]) : 'Time unknown'}<br>${e.detections} detections</small></li>`; }).join('')}</ul>`);
}
function download() {
  const cell = value => '"' + String(value).replaceAll('"','""').replace(/^[=+@\-\t\r]/, "'$&") + '"';
  const selected = $('recording-filter').value;
  const rows = [['Track','Artist','Recordings','Detections'], ...filterTracks().map(t => { const e = selected === 'all' ? null : recordingsById.get(selected).entries.get(t.id); return [t.title,t.artist,t.recordings.length,e ? e.detections : t.detections]; })];
  const url = URL.createObjectURL(new Blob(['\uFEFF'+rows.map(r => r.map(cell).join(',')).join('\r\n')], {type:'text/csv;charset=utf-8'}));
  const link = document.createElement('a'); link.href = url; link.download = 'pyka-signal-tracks.csv'; link.click(); setTimeout(() => URL.revokeObjectURL(url),1000);
}
document.addEventListener('click',event => {
  if (!data) return;
  const save = event.target.closest('[data-save]'), track = event.target.closest('[data-track]'), recording = event.target.closest('[data-recording]'), tab = event.target.closest('[data-mode]');
  if (save) { filterCache = undefined; const id = save.dataset.save; saved.has(id) ? saved.delete(id) : saved.add(id); try {localStorage.setItem('pyka-signal-saved',JSON.stringify([...saved]));} catch {notify('Saved for this visit; browser storage is unavailable.');} render(); }
  else if (track) navigateDetail('track', track.dataset.track);
  else if (recording) navigateDetail('recording', recording.dataset.recording);
  else if (tab) { mode = tab.dataset.mode; limit = 30; document.querySelectorAll('[data-mode]').forEach(b => { const active = b === tab; b.classList.toggle('active',active); b.setAttribute('aria-pressed',active); }); render(); renderRecordings(); }
  else if (event.target.closest('[data-retry]')) applyRoute();
});
$('close-detail').addEventListener('click', closeDetail);
$('detail').addEventListener('cancel', event => { event.preventDefault(); closeDetail(); });
$('detail').addEventListener('click',e => { if (e.target === $('detail')) { const r = $('detail').getBoundingClientRect(); if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) closeDetail(); } });
for (const id of ['search','recording-filter','sort']) $(id).addEventListener(id === 'search' ? 'input' : 'change',() => { if (data) { limit = 30; clearTimeout(searchTimer); if (id === 'search') searchTimer = setTimeout(render, 150); else render(); } });
$('more').addEventListener('click',() => {limit += 30; render();});
$('download').addEventListener('click',download);
$('shuffle').disabled = true; $('download').disabled = true;
$('shuffle').addEventListener('click',() => {const pool = filterTracks(); if (!pool.length) {notify('Try a different filter to find a track.'); return;} navigateDetail('track', pool[Math.floor(Math.random()*pool.length)].id);});
function renderRecordings() {
    const recordings = mode === 'new' ? data.recordings.filter(r => changedRecordings.has(r.id)) : data.recordings;
    $('recording-cards').innerHTML = recordings.slice(0,recordingLimit).map((r,i) => `<button class="recording-card" data-recording="${r.id}"><div class="cover"><span>PYKA / ARCHIVE ${String(i+1).padStart(2,'0')}</span></div><span class="meta">${recordingDate(r).toUpperCase()} · ${r.complete ? 'SAMPLING COMPLETE' : 'PARTIAL SCAN'}</span><h3>${escapeHtml(r.name)}</h3><div class="card-bottom"><span>${number(r.tracks.length)} finds · ${r.duration ? stamp(r.duration) : 'Length unknown'}</span><b>Dig in ↗</b></div></button>`).join('') || '<p>No recordings match this view.</p>';
    $('recording-count').textContent = `Showing ${Math.min(recordingLimit,recordings.length)} of ${recordings.length} recordings · newest first`;
    $('more-recordings').hidden = recordingLimit >= recordings.length;
}
$('more-recordings').addEventListener('click',() => {recordingLimit += 9; renderRecordings();});
const vibes = {
  chill: {message: 'The dumpster is open. Make yourself at home.', sign: 'DUMPSTER OPEN'},
  ham: {message: 'HAM levels: unreasonable. Track selection: impeccable.', sign: 'FULL HAM HOURS'},
  fire: {message: 'The bass is hot. The fries are cold. The dumpster has excellent acoustics.', sign: 'THIS IS FINE 🔥'}
};
function setVibe(vibe) {
  if (!vibes[vibe]) return;
  document.body.dataset.vibe = vibe;
  document.querySelectorAll('[data-vibe]').forEach(button => {
    const active = button.dataset.vibe === vibe;
    button.classList.toggle('active', active);
    button.setAttribute('aria-pressed', active);
  });
  $('vibe-message').textContent = vibes[vibe].message;
  $('bin-sign').textContent = vibes[vibe].sign;
}
document.querySelectorAll('[data-vibe]').forEach(button => button.addEventListener('click', () => setVibe(button.dataset.vibe)));
setVibe('chill');
function renderHamSpecial() {
  const ham = data.recordings.find(r => /\bham\s+saturday\b/i.test(r.name));
  if (!ham) { $('ham-meta').textContent = 'No HAM Saturday in this snapshot yet.'; return; }
  $('ham-meta').textContent = `${date(ham.date)} · ${number(ham.tracks.length)} candidate tracks · ${ham.duration ? stamp(ham.duration) : 'Length unknown'}`;
  $('ham-special').dataset.recording = ham.id;
  $('ham-special').disabled = false;
}
async function init() {
  try {
    const response = await fetch('./data/playlists.json?v=3'); if (!response.ok) throw new Error(`HTTP ${response.status}`);
    data = await response.json();
    for (const t of data.tracks) t.recordings = t.recordings.map(i => data.recordings[i].id);
    for (const r of data.recordings) r.tracks = r.tracks.map(([i, detections]) => ({id: data.tracks[i].id, detections}));
    for (const t of data.tracks) t.searchText = `${t.title} ${t.artist}`.toLocaleLowerCase();
    for (const r of data.recordings) r.entries = new Map(r.tracks.map(t => [t.id, t]));
    newTracks = new Set(data.changes.tracks);
    changedRecordings = new Set([...data.changes.recordings, ...data.changes.updatedRecordings]);
    $('new-count').textContent = number(newTracks.size);
    $('changes-summary').textContent = data.changes.previousAt ? `${number(newTracks.size)} new candidate tracks · ${data.changes.recordings.length} newly added recordings · ${data.changes.updatedRecordings.length} recordings with more samples since ${new Date(data.changes.previousAt).toLocaleDateString()}. New means added to the archive, not newly released or recently played.` : 'This is the first archive snapshot. New finds will appear after the next update.';
    tracksById = new Map(data.tracks.map(t => [t.id,t])); recordingsById = new Map(data.recordings.map(r => [r.id,r]));
    $('stat-recordings').textContent = number(data.totals.recordings); $('stat-tracks').textContent = number(data.totals.tracks); $('stat-samples').textContent = number(data.totals.samples); $('stat-rate').textContent = data.totals.samples ? `${Math.round(100*data.totals.matched/data.totals.samples)}%` : '—';
    $('snapshot').textContent = `${data.source} · refreshed ${new Date(data.generatedAt).toLocaleString(undefined,{month:'short',day:'numeric',year:'numeric',hour:'numeric',minute:'2-digit'})} · ${data.recordings.filter(r => !r.complete).length} partial recordings`;
    $('recording-filter').insertAdjacentHTML('beforeend',data.recordings.map(r => `<option value="${r.id}">${escapeHtml(r.name)} (${recordingDate(r)})</option>`).join(''));
    renderRecordings();
    renderHamSpecial();
    $('shuffle').disabled = !data.tracks.length; render(); applyRoute();
  } catch (error) {
    console.error(error); $('snapshot').textContent = 'The archive could not load. Please refresh or try again later.'; $('tracks').innerHTML = '<tr><td colspan="5">Unable to load tracks. Serve this folder over HTTP and check data/playlists.json.</td></tr>';
  }
}
function navigateDetail(kind, id) {
  history.pushState({detailNavigation: true}, '', '#' + kind + '=' + encodeURIComponent(id));
  applyRoute();
}
function closeDetail() {
  if (history.state?.detailNavigation) history.back();
  else { history.replaceState(null, '', location.pathname + location.search + '#crate'); applyRoute(); }
}
function applyRoute() {
  if (!data) return;
  const version = ++routeVersion;
  const match = /^#(track|recording)=([a-f0-9]{16})$/.exec(location.hash);
  if (!match) { if ($('detail').open) $('detail').close(); return; }
  const [,kind,id] = match;
  if (!(kind === 'track' ? tracksById : recordingsById).has(id)) {
    showDetail('<p>This item is not in the current archive. Close this panel to browse other finds.</p>');
  } else if (kind === 'track') trackDetail(id);
  else recordingDetail(id, version);
}
window.addEventListener('hashchange', applyRoute);
$('share-detail').addEventListener('click', async () => {
  try { await navigator.clipboard.writeText(location.href); notify('Link copied'); }
  catch { notify('Copy the link from your browser’s address bar.'); }
});
init();
