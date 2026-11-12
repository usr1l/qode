#!/usr/bin/env bash
if [ -z "${BASH_VERSION:-}" ]; then
  echo "Run setup.sh with Linux Bash." >&2
  exit 1
fi
set -euo pipefail
if [[ "$(uname -s)" != Linux ]]; then
  echo "Qode requires Linux Bash, including WSL2. Native Windows is not supported." >&2
  exit 1
fi
if ! command -v python3 >/dev/null; then
  echo "Install Python 3.10+ with your Linux distribution's package manager." >&2
  exit 1
fi
if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
  echo "Qode requires Python 3.10 or newer." >&2
  exit 1
fi
QODE_INSTALL_ROOT="$(dirname -- "$(readlink -f -- "${BASH_SOURCE[0]}")")"
exec python3 "$QODE_INSTALL_ROOT/scripts/install.py" "$@"
