#!/usr/bin/env bash
set -euo pipefail
PY="${PY:-$HOME/anaconda3/envs/aircloumn-analyze-env/bin/python}"
cd "$(dirname "$0")/.."
run() { echo "== $1"; shift; "$@"; }
run "L0 compileall" "$PY" -m compileall -q src tests
run "L1 ruff" "$PY" -m ruff check --no-fix src tests
run "L2 pyright" "$PY" -m pyright --pythonpath "$PY"
run "L3-A deptry" "$PY" -m deptry src
run "L3-B pip check" "$PY" -m pip check
run "L3-C lint-imports" "$(dirname "$PY")/lint-imports"
run "L4 import" "$PY" -c "import aircloumn_analyze, aircloumn_analyze.core, aircloumn_analyze.io, aircloumn_analyze.render, aircloumn_analyze.cli, aircloumn_analyze.api"
run "L4 --help" "$PY" -m aircloumn_analyze --help
run "L5 pytest" "$PY" -m pytest -q
echo "L0–L5 全部通过"
