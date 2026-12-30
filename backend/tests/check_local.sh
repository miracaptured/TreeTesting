#!/usr/bin/env bash
# Use a local development build and disposable PostgreSQL only.
set -euo pipefail
cd "$(dirname "$0")/../.."
python_bin="${IA_PYTHON:-.venv/bin/python}"
runner=backend/tests/run_disposable_pg.py
unset IA_RAPID IA_KEYBOARD IA_TRACE_FILE IA_DISPOSABLE_DB
export MPLBACKEND=Agg

case "${1:-all}" in
  core|all)
    "$python_bin" -m unittest discover -s backend/tests -p test_report_regression.py -v
    "$python_bin" "$runner"
    "$python_bin" "$runner" --privacy
    "$python_bin" "$runner" --browser
    ;;
  extra) ;;
  *) echo "Usage: bash backend/tests/check_local.sh [core|extra|all]" >&2; exit 2 ;;
esac

if [[ "${1:-all}" != core ]]; then
  IA_RAPID=1 "$python_bin" "$runner" --browser
  IA_RAPID=touch "$python_bin" "$runner" --browser
  IA_KEYBOARD=1 "$python_bin" "$runner" --browser
  # Captures existing behavior, including the known duplicate-label issue.
  "$python_bin" "$runner" --same-label
fi
echo "PASS ${1:-all}"
