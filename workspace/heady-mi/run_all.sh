#!/bin/bash
set -e
cd "$(dirname "$(readlink -f "$0")")"
python3 run.py
echo "OK: heady rows regenerated at $(date "+%b %-d %Y %-I:%M %p %Z")"
