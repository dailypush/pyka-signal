#!/usr/bin/env python3
"""Read JSON results over SSH without stopping or altering the Pi scanner."""
import argparse
import json
import shlex
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from build_data import ROOT, build

REMOTE = '''import json, pathlib, sys, time
root = pathlib.Path(sys.argv[1])
if not root.is_dir(): raise SystemExit("Results folder not found")
records = []
for name in ("playlist.json", "checkpoint.json"):
    for path in sorted(root.rglob(name)):
        for attempt in range(3):
            try:
                document = json.loads(path.read_text())
                records.append({"folder": str(path.parent.relative_to(root)), "name": name, "document": document})
                break
            except (OSError, ValueError):
                if attempt == 2: raise
                time.sleep(0.2)
if not records: raise SystemExit("No playlist or checkpoint JSONs found")
print(json.dumps(records))
'''

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', required=True, help='SSH target, e.g. root@YOUR_PI')
    parser.add_argument('--remote-path', default='/var/lib/playlist-extractor')
    parser.add_argument('--identity', type=Path)
    args = parser.parse_args()
    if args.host.startswith('-'):
        parser.error('Invalid SSH target')
    cmd = ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10']
    if args.identity:
        cmd += ['-i', str(args.identity.expanduser())]
    cmd += [args.host, 'python3 -c ' + shlex.quote(REMOTE) + ' ' + shlex.quote(args.remote_path)]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    records = json.loads(result.stdout)
    # Raw snapshots stay private; public output includes only an explicit allowlist.
    private = ROOT / '.private'
    private.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=private) as temp:
        source = Path(temp)
        for record in records:
            folder = source / record['folder']
            if not folder.resolve().is_relative_to(source.resolve()) or record['name'] not in ('playlist.json', 'checkpoint.json'):
                raise ValueError('Unexpected remote filename')
            folder.mkdir(parents=True, exist_ok=True)
            (folder / record['name']).write_text(json.dumps(record['document']))
        snapshot = private / ('pi-results-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
        source.rename(snapshot)
        build(snapshot, ROOT / 'public/data/playlists.json', 'Raspberry Pi snapshot')
    print(f'Private original JSONs retained at {snapshot}')
    print('Snapshot refreshed. Scanner and recognition cache were not modified.')

if __name__ == '__main__':
    main()
