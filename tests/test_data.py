import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('build_data', Path(__file__).resolve().parents[1] / 'scripts/build_data.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class PublicDataTests(unittest.TestCase):
    def state(self, path='/mnt/private/pyka - 2026-09-24 00h00m00s - Test set.mp4', count=2, version=2):
        match = dict(title='A Song (Extended Mix)', artist='Artist', score=None, isrc=None)
        return dict(identity=dict(path=path, size=10, mtime_ns=11, provider='shazam', version=version),
                    sampling=dict(complete=False, duration_seconds=400), results={str(i * 45): [match] for i in range(count)})

    def write(self, root, folder, name, document):
        p = root / folder / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(document))

    def test_checkpoint_wins_and_public_data_omits_private_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stale = module.state_document(self.state(count=10))
            self.write(root, 'recording', 'playlist.json', stale)
            self.write(root, 'recording', 'checkpoint.json', self.state(count=2))
            result = module.build(root, root / 'output.json', 'Test')
            self.assertEqual(result['totals']['samples'], 2)
            self.assertEqual(result['tracks'][0]['detections'], 2)
            self.assertEqual(result['recordings'][0]['date'], '2026-09-24')
            self.assertEqual(result['recordings'][0]['name'], 'Test set')
            self.assertFalse(result['recordings'][0]['complete'])
            self.assertNotIn('/mnt/private', json.dumps(result))
            self.assertNotIn('scan_state', json.dumps(result))

    def test_copies_deduplicate_but_different_recordings_count_recurrence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for folder,count in [('a',2),('b',3)]:
                self.write(root, folder, 'checkpoint.json', self.state(count=count))
            self.write(root, 'c', 'checkpoint.json', self.state(path='/mnt/private/other.mp4',count=4))
            result = module.build(root, root / 'output.json', 'Test')
            self.assertEqual(result['totals']['recordings'], 2)
            self.assertEqual(result['tracks'][0]['detections'], 7)
            self.assertEqual(len(result['tracks'][0]['recordings']), 2)

    def test_known_bad_decoder_is_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write(root, 'bad', 'checkpoint.json', self.state(version=1))
            result = module.build(root, root / 'output.json', 'Test')
            self.assertEqual(result['totals']['tracks'], 0)

    def test_versions_group_without_collapsing_parts_or_artists(self):
        self.assertEqual(module.song_key('Artist','Song (Extended Mix)'),module.song_key('Artist','Song'))
        self.assertNotEqual(module.song_key('Artist','Song (Part Two)'),module.song_key('Artist','Song'))
        self.assertNotEqual(module.song_key('Other','Song'),module.song_key('Artist','Song'))


class SplitSnapshotTests(unittest.TestCase):
    state = PublicDataTests.state
    write = PublicDataTests.write
    def test_lazy_details_and_changes_survive_subsequent_refresh(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); output = root / 'public/data/playlists.json'
            self.write(root / 'source', 'one', 'checkpoint.json', self.state(count=2))
            first = module.build(root / 'source', output, 'Test')
            self.assertIsNone(first['changes']['previousAt'])
            self.assertEqual(first['changes']['tracks'], [])
            r = first['recordings'][0]
            self.assertEqual(r['tracks'], [[0, 2]])
            detail = json.loads((output.parent / r['detail']).read_text())
            self.assertEqual(detail['tracks'][0]['times'], [0, 45])
            self.assertNotIn('times', json.dumps(first))
            old_detail = r['detail']
            self.write(root / 'source', 'one', 'checkpoint.json', self.state(count=3))
            other = self.state(path='/mnt/private/other.mp4')
            other['results']['0'][0]['title'] = 'New song'
            self.write(root / 'source', 'two', 'checkpoint.json', other)
            second = module.build(root / 'source', output, 'Test')
            repeat = module.build(root / 'source', output, 'Test', previous=first)
            self.assertEqual(repeat, second)
            published = module.build(root / 'source', output, 'Test', previous=second)
            self.assertEqual(published, second)
            self.assertEqual(r['startTime'], '00:00:00')
            self.assertEqual(len(second['changes']['tracks']), 1)
            self.assertEqual(len(second['changes']['recordings']), 1)
            self.assertEqual(second['changes']['updatedRecordings'], [r['id']])
            self.assertTrue((output.parent / old_detail).exists())
            for track in second['tracks']:
                self.assertTrue(all(0 <= i < len(second['recordings']) for i in track['recordings']))

if __name__ == '__main__':
    unittest.main()
