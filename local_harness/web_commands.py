"""Browser controls shared by explicit web entry points."""

import subprocess

from .terminal_text import terminal_text
from .web_service import ensure_service, open_browser, service_status, stop_service


def run_web(config, *, port=None, no_open=False, status=False, stop=False, foreground=False):
    if (status or stop) and (port is not None or no_open):
        raise ValueError('--status and --stop do not take --port or --no-open')
    if foreground:
        from .deepseek_launch import launch
        return launch(config, port=config.web_port if port is None else port, no_open=no_open)
    if stop:
        print('Browser server stopped.' if stop_service(config) else 'No managed browser server is running.')
        return 0
    if status:
        record = service_status(config)
        if record is None:
            print('No managed browser server is running.')
            return 0
        print(terminal_text(f"Browser {record['phase']} | PID {record['pid']} | {record.get('url', 'waiting for readiness')}"))
        return 0
    record = ensure_service(config, port=port)
    print(terminal_text('Browser: ' + record['url']), flush=True)
    print('The server stays available after this command exits. Stop it with qode web --stop.', flush=True)
    if not no_open:
        try:
            open_browser(config, record['url'])
        except (OSError, ValueError, subprocess.SubprocessError):
            print('Could not open the browser automatically. Open the complete URL above.')
    return 0
