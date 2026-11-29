import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from sync_pi import REMOTE, receive


class StreamTests(unittest.TestCase):
    def test_sender_receiver_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'source'
            source.mkdir()
            target = Path(tmp) / 'target'
            for name in ('checkpoint.json', 'playlist.json'):
                (source / name).write_text(json.dumps({'sample': name}))
            with subprocess.Popen([sys.executable, '-c', REMOTE, str(source)],
                                  stdout=subprocess.PIPE, text=True) as sender:
                receive(sender.stdout, target)
                self.assertEqual(sender.wait(), 0)
            for path in source.iterdir():
                self.assertEqual(json.loads(path.read_text()), json.loads((target / path.name).read_text()))

    def test_truncated_and_count_mismatch_fail(self):
        row = json.dumps(dict(folder='one', name='playlist.json', document={}))
        for trailer in ('', '{"count":2}'):
            with tempfile.TemporaryDirectory() as tmp, self.assertRaises(ValueError):
                receive(io.StringIO(row + '\n' + trailer), Path(tmp))
