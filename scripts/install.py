#!/usr/bin/env python3
"""Install pinned project dependencies; external harnesses are optional."""

import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from local_harness.installation import prerequisites, prerequisite_help
from local_harness.model_transport import SERVICE_DIR


def main(argv=None):
    parser = argparse.ArgumentParser(description="Install Qode dependencies and begin guided setup")
    parser.add_argument("--config")
    parser.add_argument("--no-setup", action="store_true", help="Install dependencies only")
    parser.add_argument("--no-path", action="store_true", help="Skip launcher and PATH registration")
    parser.add_argument("--check", action="store_true", help="Check prerequisites without installing")
    args = parser.parse_args(argv)
    try:
        node, npm = prerequisites()
        print("Linux Python, Node, and npm prerequisites passed.", flush=True)
        if args.check:
            return 0
        from local_harness.terminal_dependencies import install_terminal_dependencies
        install_terminal_dependencies()
        environment = {**os.environ, "PATH": str(Path(node).parent) + os.pathsep + os.environ.get("PATH", "")}
        subprocess.run([npm, "ci", "--no-audit", "--no-fund"], cwd=SERVICE_DIR, env=environment, check=True)
        from local_harness.harnesses import install_deepseek
        install_deepseek(node)
        from local_harness.browser import install as install_browser
        install_browser(node)
        if args.no_setup:
            return 0
        from local_harness.setup_workflow import guided_setup
        return guided_setup(args.config, register_path=not args.no_path)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(str(exc) + "\n" + prerequisite_help(), file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        print("\nSetup stopped. Existing data remains available.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
