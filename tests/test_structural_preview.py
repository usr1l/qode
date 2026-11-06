import shutil
import subprocess
import unittest
from pathlib import Path


class StructuralPreviewTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node is unavailable')
    def test_bounds_and_native_denial_are_preserved(self):
        subprocess.run(['node', str(Path(__file__).with_suffix('.mjs'))], capture_output=True,
                       text=True, check=True, timeout=10)


if __name__ == '__main__':
    unittest.main()
