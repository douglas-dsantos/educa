#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ "${EDUCA_NO_BROWSER:-0}" == "1" ]]; then
  exec python3 educa_app.py --no-browser "$@"
else
  exec python3 educa_app.py --open "$@"
fi
