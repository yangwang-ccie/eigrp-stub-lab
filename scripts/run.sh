#!/usr/bin/env bash
# Usage: bash scripts/run.sh render|build|test|destroy
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
VENV_ACTIVATE="${VENV_DIR:-$REPO_ROOT/.venv}/bin/activate"
if [ -f "$VENV_ACTIVATE" ]; then
  # shellcheck disable=SC1090
  source "$VENV_ACTIVATE"
fi

export PYTHONUTF8=1
exec python3 "$SCRIPT_DIR/lab.py" "${1:?usage: run.sh render|build|test|destroy}"
