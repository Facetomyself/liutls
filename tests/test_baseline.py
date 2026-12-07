import json
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest

from tools.verify_baseline import ROOT, verify


class BaselineTests(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads((ROOT / 'docs/evidence/baseline.json').read_text())

    def test_pinned_archives(self):
        self.assertEqual(verify(ROOT, self.manifest), [])

    def test_missing_archives(self):
        with TemporaryDirectory() as directory:
            self.assertEqual(len(verify(Path(directory), self.manifest)), 4)

    def test_digest_mismatch(self):
        self.manifest['wheels'][0]['sha256'] = '0' * 64
        self.assertIn('mismatch', verify(ROOT, self.manifest)[0])

    def test_duplicate_entries_rejected(self):
        self.manifest['wheels'][1] = self.manifest['wheels'][0]
        with self.assertRaises(ValueError):
            verify(ROOT, self.manifest)
