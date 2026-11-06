import shutil
import subprocess
import unittest
from pathlib import Path


class PtcAdmissionTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node is unavailable')
    def test_selection_is_per_agent_without_mutating_native_registry(self):
        subprocess.run(['node', str(Path(__file__).with_suffix('.mjs'))], check=True,
                       capture_output=True, text=True, timeout=10)


if __name__ == '__main__':
    unittest.main()
