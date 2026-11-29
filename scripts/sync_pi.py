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
count = 0
for name in ("playlist.json", "checkpoint.json"):
    for path in sorted(root.rglob(name)):
        for attempt in range(3):
            try:
                document = json.loads(path.read_text())
                print(json.dumps({"folder": str(path.parent.relative_to(root)), "name": name, "document": document}), flush=True)
                count += 1
                del document
                break
            except (OSError, ValueError):
                if attempt == 2: raise
                time.sleep(0.2)
if not count: raise SystemExit("No playlist or checkpoint JSONs found")
print(json.dumps({"count": count}))
'''

def receive(lines, source):
    count = 0
    complete = False
    for line in lines:
        record = json.loads(line)
        if complete:
            raise ValueError('Unexpected data after transfer finished')
        if 'count' in record:
            if not count or count != record['count']:
                raise ValueError('Incomplete transfer')
            complete = True
            continue
        folder = source / record['folder']
        if not folder.resolve().is_relative_to(source.resolve()) or record['name'] not in ('playlist.json', 'checkpoint.json'):
            raise ValueError('Unexpected remote filename')
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / record['name']).open('x') as output:
            json.dump(record['document'], output)
        count += 1
    if not complete:
        raise ValueError('Missing end of transfer')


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
    # Raw snapshots stay private; public output includes only an explicit allowlist.
    private = ROOT / '.private'
    private.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=private) as temp:
        source = Path(temp)
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True) as process:
            try:
                receive(process.stdout, source)
                if process.wait():
                    raise RuntimeError('SSH transfer failed')
            except BaseException:
                process.kill()
                raise
        snapshot = private / ('pi-results-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
        source.rename(snapshot)
        build(snapshot, ROOT / 'public/data/playlists.json', 'Raspberry Pi snapshot')
    print(f'Private original JSONs retained at {snapshot}')
    print('Snapshot refreshed. Scanner and recognition cache were not modified.')

if __name__ == '__main__':
    main()
