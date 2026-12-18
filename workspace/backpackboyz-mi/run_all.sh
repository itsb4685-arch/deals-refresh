#!/bin/bash
set -e
cd "$(dirname "$(readlink -f "$0")")"
python3 fetch.py
python3 parse.py
python3 build.py
echo "OK: data.ts regenerated at $(date "+%b %-d %Y %-I:%M %p %Z")"
