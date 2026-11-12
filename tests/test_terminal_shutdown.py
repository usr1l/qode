"""Terminal restoration under repeated signals, without models or user state."""

import fcntl
import os
from pathlib import Path
import pty
import select
import signal
import struct
import subprocess
import sys
import tempfile
import termios
import time
import unittest
from unittest.mock import Mock, patch

from local_harness.config import RuntimeConfig, save_settings
from local_harness.terminal_chat import run_terminal
from local_harness.terminal_dependencies import enable_terminal_dependencies

ROOT = Path(__file__).resolve().parents[1]


class TerminalCleanupTests(unittest.TestCase):
    def test_failure_still_closes_both_resources_and_restores_signal_handlers(self):
        for failure in ('monitor-init', 'start', 'monitor-start', 'chat', 'screen', 'monitor'):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as directory:
                screen, monitor = Mock(session_id=None), Mock()
                create_monitor = Mock(return_value=monitor)
                chat = Mock(return_value=0)
                failing = {'monitor-init': create_monitor, 'start': screen.start,
                           'monitor-start': monitor.start, 'chat': chat, 'screen': screen.close,
                           'monitor': monitor.close}[failure]
                failing.side_effect = RuntimeError('fixture failure')
                previous = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM)}
                try:
                    with patch('local_harness.terminal_screen.screen_available', return_value=True), patch(
                            'local_harness.terminal_screen.TerminalScreen', return_value=screen), patch(
                            'local_harness.model_monitor.ModelMonitor', create_monitor), patch(
                            'local_harness.terminal_chat._chat_loop', chat):
                        with self.assertRaisesRegex(RuntimeError, 'fixture failure'):
                            run_terminal(RuntimeConfig(state_dir=directory), ask=input)
                    screen.close.assert_called_once()
                    if failure == 'monitor-init':
                        monitor.close.assert_not_called()
                    else:
                        monitor.close.assert_called_once()
                    for sig, handler in previous.items():
                        self.assertEqual(signal.getsignal(sig), handler)
                finally:
                    for sig, handler in previous.items():
                        signal.signal(sig, handler)


@unittest.skipUnless(enable_terminal_dependencies(), 'install pinned terminal dependencies with setup.sh')
class TerminalShutdownPtyTests(unittest.TestCase):
    def test_exit_restores_terminal_despite_repeated_signals_during_cleanup(self):
        for action, expected in ((b'\x04', 0), (b'/exit\r', 0), (signal.SIGTERM, 143)):
            with self.subTest(action=action), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                config = root / 'config.json'
                save_settings(RuntimeConfig(state_dir=str(root / 'state')), config)
                script = '''import os, signal, sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import cli
from local_harness.terminal_screen import TerminalScreen
import local_harness.model_monitor as model_monitor
root = Path(sys.argv[2])
previous = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM)}
def gate(stage):
    (root / stage).touch()
    deadline = time.monotonic() + 8
    while not (root / (stage + '-release')).exists():
        if time.monotonic() > deadline:
            raise RuntimeError('cleanup gate timed out: ' + stage)
        time.sleep(.01)
class Monitor:
    def __init__(self, *args): pass
    def start(self): pass
    def close(self): gate('monitor')
model_monitor.ModelMonitor = Monitor
original_close = TerminalScreen.close
def close(self):
    gate('screen')
    original_close(self)
TerminalScreen.close = close
try:
    result = cli.main(['--no-web', '--config', str(root / 'config.json')])
except SystemExit as exc:
    result = exc.code
assert all(signal.getsignal(sig) == handler for sig, handler in previous.items())
print('SHELL_READY', flush=True)
raise SystemExit(result)
'''
                master, slave = pty.openpty()
                fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack('HHHH', 30, 110, 0, 0))
                original_modes = termios.tcgetattr(slave)
                process = subprocess.Popen([sys.executable, '-c', script, str(ROOT), directory],
                                           stdin=slave, stdout=slave, stderr=slave, cwd=directory,
                                           env={**os.environ, 'HOME': directory, 'TERM': 'xterm-256color',
                                                'PROMPT_TOOLKIT_NO_CPR': '1',
                                                'LOCAL_HARNESS_CONFIG': str(config)})
                transcript = bytearray()

                def drain(timeout=.02):
                    if select.select([master], [], [], timeout)[0]:
                        transcript.extend(os.read(master, 65536))

                def until(condition):
                    deadline = time.monotonic() + 10
                    while not condition() and time.monotonic() < deadline:
                        drain()
                        if process.poll() is not None:
                            break
                    self.assertTrue(condition(), transcript.decode(errors='replace')[-2000:])

                try:
                    until(lambda: b'Enter send' in transcript)
                    self.assertIn(b'\x1b[?1049h', transcript)
                    if isinstance(action, bytes):
                        os.write(master, action)
                    else:
                        process.send_signal(action)
                    # Hold each cleanup step open and interrupt it more than once.
                    # Discover the stage so this also reproduces the old monitor-first bug.
                    for _ in range(2):
                        stages = ('screen', 'monitor')
                        until(lambda: any((root / stage).exists() and not
                                          (root / (stage + '-release')).exists() for stage in stages))
                        stage = next(stage for stage in stages if (root / stage).exists() and not
                                     (root / (stage + '-release')).exists())
                        for sig in (signal.SIGINT, signal.SIGINT, signal.SIGTERM):
                            process.send_signal(sig)
                            drain()
                        (root / (stage + '-release')).touch()
                    until(lambda: process.poll() is not None)
                    while select.select([master], [], [], 0)[0]:
                        drain(0)
                    self.assertEqual(process.returncode, expected, transcript.decode(errors='replace')[-2000:])
                    self.assertEqual(termios.tcgetattr(slave), original_modes)
                    # Screen, mouse reporting, paste and cursor must be restored before shell output.
                    shell = transcript.index(b'SHELL_READY')
                    for sequence in (b'\x1b[?1049l', b'\x1b[?1000l', b'\x1b[?1006l',
                                     b'\x1b[?2004l', b'\x1b[?25h'):
                        self.assertIn(sequence, transcript[:shell])
                    self.assertNotIn(b'\x1b[?1049h', transcript[shell:])
                    self.assertNotIn(b'qode: stopped', transcript)
                finally:
                    if process.poll() is None:
                        process.kill()
                        process.wait(timeout=5)
                    os.close(master)
                    os.close(slave)
