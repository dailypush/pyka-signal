# Pyka Signal

An unofficial fan analytics archive, built from Playlist Extractor results. A static HTML/CSS/JavaScript site that runs on GitHub Pages without a server, API key, npm, or build step.

## Preview

From this folder:

```sh
python3 -m http.server 8080 --directory public
```

Open http://localhost:8080. Features: track/artist search, recording filters, recurrence and detection sorting, browser-local saved tracks, random discovery, filtered CSV download, recording timelines, and track appearance details. Fonts load from Google Fonts, with local fallbacks.

## Refresh from the Pi

Run from your Mac on the Pi's network, with working SSH key authentication:

```sh
python3 scripts/sync_pi.py --host root@YOUR_PI --identity ~/.ssh/id_ed25519
```

The default results directory is `/var/lib/playlist-extractor`; override it with `--remote-path`. This reads playlist/checkpoint JSONs without stopping the scanner or making recognition requests. Checkpoints take precedence over exports in the same folder. Original JSONs are retained in timestamped `.private/pi-results-*` folders, ignored by Git and excluded from the deployed `public/` folder. Only explicitly selected public fields are written to `public/data/playlists.json`; source paths, raw provider responses, cache digests, host addresses, and credentials aren't published.

To import an existing local archive:

```sh
python3 scripts/build_data.py --input ../scan_results --label 'Local archive'
```

The UI shows the data source and refresh time. This is a snapshot, not a live feed. After a successful refresh, commit all generated files under `public/data/` to publish an update. A hosted GitHub runner cannot access a private LAN Pi; run the sync locally rather than putting SSH credentials in the website.

## GitHub Pages

This project lives in its own repository: https://github.com/dailypush/pyka-signal. The live site is https://dailypush.github.io/pyka-signal/. GitHub Pages uses **GitHub Actions** as its publishing source. Push changes to `main` to publish an update. The included `.github/workflows/pages.yml` publishes only `public/`. Relative asset paths support both a project URL (`username.github.io/pyka-signal/`) and a custom domain.

If you keep this nested inside Playlist-extractor instead, copy its workflow into the parent repository's `.github/workflows/` and change the artifact path to `fan-site/public`. Nested workflows do not run automatically. Do not upload the entire extractor or raw results as the Pages artifact.

Official setup reference: https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages

## Data meaning

- Recordings are source files, not reconciled Twitch sessions. Split files and renamed copies may count separately.
- Recurrence counts distinct recordings with a candidate match, not recognition samples or exact plays.
- Detections count matched sample offsets. Repeated detections don't establish repeat plays.
- "Repeat evidence" means at least two detections without conflicting versions in at least one recording; it is not manual confirmation.
- Working checkpoints are used before older exports. Separate scans of the same path/size/modification time use the most sampled result. Known-bad Shazam decoder version-1 states are excluded.
- Explicit remix/version labels group using the extractor's title rules; meaningful title suffixes and different artist credits remain separate.
- Missing matches don't prove absence. Timeline marks are detections, not exact track boundaries. Partial scans are labeled.
- Dates come from filenames. Unknown dates and durations remain unknown.

No audio or artwork is copied from recordings. The vinyl and cover graphics are original CSS.

## Checks

```sh
python3 -m unittest discover -s tests -v
```

## Community flavor

The Dumpster / “all rats welcome” context comes from [Pyka’s Twitch About page](https://www.twitch.tv/pyka/about), checked October 6, 2026. HAM SATURDAY is a real recording in the imported dataset, surfaced by title rather than a hard-coded recording ID. The Wendy’s dumpster-fire theme is a user-supplied fan joke; the vibe selector changes decorative art and copy, not analytics or recognition evidence. It does not assert a real fire or restaurant affiliation. The dumpster and rat are original inline SVG artwork.

## Catalog and recording details

Schema 2 loads a compact `public/data/playlists.json` catalog first. Track
recording references are recording-array indices; recording track entries are
`[track-array index, detection count]` pairs. The browser expands these once
and builds lookup maps and search text. Search waits 150 ms after typing.

Each recording points to a content-hashed JSON file under `data/recordings/`.
It contains the full detection times and is fetched only when that recording
opens. Successful detail responses are cached for the visit. Keep older detail
files when publishing so open browser sessions can still load their snapshot.

Track and recording dialogs use `#track=ID` and `#recording=ID` links, support
Back/Forward and direct entry, and offer Copy link. Track pages list recording
appearances; open a recording for its detection times.

For production refreshes the importer fetches the live GitHub Pages catalog and compares IDs and sample counts with that published snapshot
before replacing the local catalog. Identical results preserve the published date and change list. A transfer must finish with a matching file count and a successful SSH exit before the build runs. “New since last update” filters tracks newly present in
the catalog and recordings newly added or with additional samples. It does not
mean new releases or recent performances. The initial import has no comparison;
`build_data.py --previous PATH` can supply an explicit prior snapshot during a
migration. This release compares the November 28 Pi snapshot against the prior
October 6 published snapshot. Raw snapshots remain private.
