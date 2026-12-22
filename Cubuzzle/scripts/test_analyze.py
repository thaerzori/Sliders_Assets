import tempfile
import unittest
from pathlib import Path
import json

from PIL import Image
import analyze as a


class AnalyzerTests(unittest.TestCase):
    def test_boundaries(self):
        self.assertEqual([a.tier(v) for v in [1,25,26,50,51,75,76,100]],
                         [1,1,2,2,3,3,4,4])
        for v in [0,101,2.5]:
            with self.assertRaises(ValueError):
                a.tier(v)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for t in a.TIERS:
            (self.root/'Levels'/t).mkdir(parents=True)
        (self.root/'Incoming').mkdir()
        self.source = self.root/'Incoming'/'Test Image.PNG'
        Image.new('RGB', (120,160), 'blue').save(self.source)
        self.override = self.root/'overrides.json'
        self.override.write_text('{}')

    def test_classification_and_override(self):
        before = self.source.read_bytes()
        a.run(self.root)
        manifest = self.root/'manifest.json'
        result = manifest.read_bytes()
        entry = json.loads(result)['images'][0]
        self.assertEqual(entry['difficulty'], 4)
        self.assertEqual(entry['boardComplexity'], {'4':100,'5':100,'6':100})
        self.assertEqual((self.root/entry['file']).read_bytes(), before)
        a.run(self.root)
        self.assertEqual(result, manifest.read_bytes())
        self.override.write_text('{"test-image":{"complexity":15}}')
        a.run(self.root)
        self.assertTrue((self.root/'Levels/01-Easy'/self.source.name).exists())

    def test_duplicate_and_bad_file_leave_inputs(self):
        other = self.source.with_name('z.png')
        other.write_bytes(self.source.read_bytes())
        with self.assertRaises(ValueError):
            a.run(self.root)
        other.write_bytes(b'invalid')
        with self.assertRaises(OSError):
            a.run(self.root)
        self.assertTrue(self.source.exists())
