#!/bin/bash
# Muha Meds Michigan deals: re-fetch JointCommerce menus and regenerate the Page data.
# Output: /workspace/muhameds-mi/data.ts (block between // DATA-START and // DATA-END), summary.json, rows.json
set -e
cd "$(dirname "$(readlink -f "$0")")"
python3 fetch.py
python3 parse.py
python3 build.py
echo "OK: data.ts regenerated at $(date '+%b %-d %Y %-I:%M %p %Z')"
