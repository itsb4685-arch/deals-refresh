#!/bin/bash
# Dutchie step for the Michigan brands. Hard cap 25 min; on failure the previous dutchie-mi/rows.json stays.
cd "$(dirname "$(readlink -f "$0")")" || exit 1
PY=/workspace/ohio-deals-data/.venv-cffi/bin/python; [ -x "$PY" ] || PY=python3
timeout --kill-after=10 1500 "$PY" -u fetch.py || echo "dutchie-mi fetch failed or hit its time cap (previous menus kept)" >&2
python3 build_rows.py || exit 1
