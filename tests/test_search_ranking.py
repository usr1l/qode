"""Local capability ranking must preserve mixed requests across smaller bundles."""
from pathlib import Path
import shutil
import subprocess
import unittest


class SearchRankingTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node is unavailable')
    def test_mixed_capabilities(self):
        subprocess.run(['node', str(Path(__file__).with_suffix('.mjs'))], check=True,
                       capture_output=True, timeout=15)
