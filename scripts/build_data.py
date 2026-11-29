#!/usr/bin/env python3
"""Turn private scanner snapshots into a small, path-free public dataset."""
import argparse
import hashlib
import json
import re
import unicodedata
import time
from urllib.request import urlopen
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def song_key(artist, title):
    title = unicodedata.normalize('NFKC', title).casefold()
    version = r'\b(remix|mix|edit|version|remaster(?:ed)?|instrumental|acapella)\b'
    title = re.sub(r'\([^()]*\)|\[[^\[\]]*\]', lambda m: '' if re.search(version, m[0]) else m[0], title)
    parts = re.split(r'\s+[-–—]\s+', title)
    if len(parts) > 1 and re.search(version, parts[-1]):
        title = ' - '.join(parts[:-1])
    return tuple(' '.join(re.findall(r'\w+', unicodedata.normalize('NFKC', s).casefold())) for s in (artist, title))

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()[:16]

def state_document(state):
    identity, sampling = state['identity'], state.get('sampling', {})
    groups = {}
    for offset, matches in state['results'].items():
        for match in matches:
            key = song_key(match['artist'], match['title'])
            row = groups.setdefault(key, {'artist': match['artist'], 'variants': Counter(), 'times': set()})
            row['variants'][match['title']] += 1
            row['times'].add(float(offset))
    playlist = []
    for row in groups.values():
        times = sorted(row['times'])
        playlist.append(dict(artist=row['artist'], title=row['variants'].most_common(1)[0][0],
                             detections=len(times), detection_seconds=times,
                             status='review_versions' if len(row['variants']) > 1 else 'supported' if len(times) >= 2 else 'review'))
    return dict(source=dict(path=identity['path'], size_bytes=identity.get('size'), mtime_ns=identity.get('mtime_ns'),
                            duration_seconds=sampling.get('duration_seconds')),
                recognition=dict(sampling_complete=sampling.get('complete', False)), playlist=playlist,
                summary=dict(samples_processed=len(state['results']), matched_samples=sum(bool(v) for v in state['results'].values())))

def published_catalog():
    url = 'https://dailypush.github.io/pyka-signal/data/playlists.json'
    with urlopen(f'{url}?baseline={time.time_ns()}', timeout=30) as response:
        catalog = json.load(response)
    if catalog.get('schema') != 2 or not catalog.get('generatedAt'):
        raise ValueError('Unexpected published catalog')
    return catalog


def results(catalog):
    # Filename start times are display metadata added after schema 2 launched.
    return (catalog.get('source'), catalog.get('tracks'), [
        {k: v for k, v in row.items() if k != 'startTime'}
        for row in catalog.get('recordings', [])])


def build(source, output, label, previous=None):
    local = json.loads(output.read_text()) if output.exists() else {}
    if previous is None:
        previous = published_catalog() if output.resolve() == ROOT / 'public/data/playlists.json' else local
    # Working checkpoints take precedence over potentially stale exports.
    folders = sorted({p.parent for name in ('playlist.json', 'checkpoint.json') for p in source.rglob(name)})
    selected = {}
    for folder in folders:
        checkpoint, archive = folder / 'checkpoint.json', folder / 'playlist.json'
        if checkpoint.exists():
            state = json.loads(checkpoint.read_text())
            if state['identity'].get('provider') == 'shazam' and state['identity'].get('version', 0) < 2:
                continue
            doc = state_document(state)
        else:
            doc = json.loads(archive.read_text())
            state = doc.get('scan_state')
            if state and state['identity'].get('provider') == 'shazam' and state['identity'].get('version', 0) < 2:
                continue
        s = doc['source']
        identity = (s.get('path') or s.get('filename'), s.get('size_bytes'), s.get('mtime_ns'))
        if identity not in selected or doc['summary']['samples_processed'] > selected[identity]['summary']['samples_processed']:
            selected[identity] = doc
    recordings, tracks = [], {}
    start_times = {}
    for identity, doc in selected.items():
        if not doc['playlist']:
            continue
        rid = digest(identity)
        filename = (doc['source'].get('filename') or identity[0]).replace('\\', '/').split('/')[-1]
        start = re.search(r'\d{4}-\d{2}-\d{2}\s+(\d{2})h(\d{2})m(\d{2})s', filename)
        if start:
            start_times[rid] = ':'.join(start.groups())
        date = re.search(r'\d{4}-\d{2}-\d{2}', filename)
        name = re.sub(r'\.[^.]+$', '', filename)
        name = re.sub(r'^pyka\s*-\s*\d{4}-\d{2}-\d{2}\s+\d{2}h\d{2}m\d{2}s\s*-\s*', '', name, flags=re.I).strip()
        summary = doc['summary']
        recording = dict(id=rid, name=name, date=date[0] if date else None,
                         duration=doc['source'].get('duration_seconds'), complete=doc.get('recognition', {}).get('sampling_complete') is True,
                         samples=summary['samples_processed'], matched=summary['matched_samples'], tracks=[])
        for row in doc['playlist']:
            key = song_key(row['artist'], row['title'])
            tid = digest(key)
            track = tracks.setdefault(tid, dict(id=tid, title=row['title'], artist=row['artist'], recordings=[], detections=0, supported=False))
            if rid not in track['recordings']:
                track['recordings'].append(rid)
            track['detections'] += row['detections']
            track['supported'] |= row['status'] == 'supported'
            recording['tracks'].append(dict(id=tid, status=row['status'], detections=row['detections'], times=row.get('detection_seconds', [])))
        recordings.append(recording)
    recordings.sort(key=lambda r: (r['date'] or '', r['name']), reverse=True)
    songs = sorted(tracks.values(), key=lambda t: (-len(t['recordings']), -t['detections'], t['title']))
    payload = dict(schema=2, generatedAt=datetime.now(timezone.utc).isoformat(), source=label,
                   recordings=recordings, tracks=songs,
                   totals=dict(recordings=len(recordings), tracks=len(songs), samples=sum(r['samples'] for r in recordings),
                               matched=sum(r['matched'] for r in recordings)))
    old_tracks = {t['id']: t for t in previous.get('tracks', [])}
    old_recordings = {r['id']: r for r in previous.get('recordings', [])}
    payload['changes'] = dict(previousAt=previous.get('generatedAt'),
        tracks=[t['id'] for t in songs if t['id'] not in old_tracks] if previous else [],
        recordings=[r['id'] for r in recordings if r['id'] not in old_recordings] if previous else [],
        updatedRecordings=[r['id'] for r in recordings if r['id'] in old_recordings
                           and r['samples'] > old_recordings[r['id']]['samples']])
    output.parent.mkdir(parents=True, exist_ok=True)
    details = output.parent / 'recordings'
    details.mkdir(exist_ok=True)
    for recording in recordings:
        content = json.dumps(recording, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
        filename = recording['id'] + '-' + hashlib.sha256(content.encode()).hexdigest()[:12] + '.json'
        detail_path = details / filename
        temporary_detail = detail_path.with_suffix('.tmp')
        temporary_detail.write_text(content + '\n')
        temporary_detail.replace(detail_path)
        if recording['id'] in start_times:
            recording['startTime'] = start_times[recording['id']]
        recording['detail'] = 'recordings/' + filename
        recording['tracks'] = [dict(id=t['id'], detections=t['detections']) for t in recording['tracks']]

    track_indices = {t['id']: i for i, t in enumerate(songs)}
    recording_indices = {r['id']: i for i, r in enumerate(recordings)}
    for r in recordings:
        r['tracks'] = [[track_indices[t['id']], t['detections']] for t in r['tracks']]
    for t in songs:
        t['recordings'] = [recording_indices[rid] for rid in t['recordings']]
    if previous and results(payload) == results(previous):
        payload['generatedAt'] = previous['generatedAt']
        payload['changes'] = previous['changes']
    elif local and local.get('changes') == payload['changes'] and results(local) == results(payload):
        payload['generatedAt'] = local['generatedAt']
    temporary = output.with_suffix('.json.tmp')
    temporary.write_text(json.dumps(payload, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n')
    temporary.replace(output)
    print(f"Built {len(recordings)} recordings / {len(songs)} candidate tracks → {output}")
    return payload

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=ROOT / 'public/data/playlists.json')
    parser.add_argument('--label', default='Raspberry Pi snapshot')
    parser.add_argument('--previous', type=Path, help='Explicit prior public snapshot for comparison')
    args = parser.parse_args()
    build(args.input, args.output, args.label, json.loads(args.previous.read_text()) if args.previous else None)
