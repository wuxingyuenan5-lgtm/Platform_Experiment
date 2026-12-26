#!/bin/sh
set -eu
if [ -x platform-api/.venv/Scripts/python.exe ]; then
  python=platform-api/.venv/Scripts/python.exe
elif command -v python3 >/dev/null 2>&1; then
  python=python3
else
  python=python
fi
exec "$python" -B -X utf8 scripts/scan-secrets.py "$@"
