#!/bin/bash
# Refresh pipeline for Fear of Boof MI deals. Output: data.ts (ROWS + UPDATED for the canvas) + final.json
set -e
cd /workspace/fearofboof-mi
python3 fetch.py
python3 parse_jc.py
python3 build.py
echo done
