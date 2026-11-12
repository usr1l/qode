"""The experimental SDK projection rejects unverified prompt forms."""
import shutil
import subprocess
import unittest
from pathlib import Path


class WireProjectionTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node is unavailable')
    def test_template_reasoning_tool_identity_and_unsupported_inputs(self):
        subprocess.run(['node', str(Path(__file__).with_suffix('.mjs'))], capture_output=True,
                       text=True, check=True, timeout=10)


if __name__ == '__main__':
    unittest.main()
