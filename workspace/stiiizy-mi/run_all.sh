#!/bin/bash
# STIIIZY Michigan deals pipeline. Re-fetches JointCommerce menus and regenerates
# final.json (summary numbers + rows) and data.ts (DEALS array to paste into the Page).
set -e
cd "$(dirname "$0")"
python3 fetch_jc.py      # discover MI stores carrying STIIIZY, download brand-filtered menus
python3 parse_jc.py      # parse product cards -> jcrows.json, jcstores.json
python3 norm.py          # classify types, sizes, % off, drop med menus / non-cannabis merch
python3 build.py         # select cheapest / biggest-discount rows -> final.json
python3 gen_ts.py        # -> data.ts
echo "done $(date '+%Y-%m-%d %H:%M %Z')"; python3 -c "import json;d=json.load(open('final.json'));print({k:v for k,v in d.items() if k!='items'})"
