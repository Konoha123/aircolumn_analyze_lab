#!/usr/bin/env bash
set -euo pipefail
PY="${PY:-$HOME/anaconda3/envs/aircloumn-analyze-env/bin/python}"
exec "$PY" "$(dirname "$0")/verify.py" "$@"
