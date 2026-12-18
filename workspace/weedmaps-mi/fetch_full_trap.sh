#!/bin/bash
# full menu of Trap Stars - Monroe (Weedmaps slug joyology-of-monroe), 50/page, ~1 req/s
mkdir -p raw/trap_full
for p in $(seq 1 85); do
  c=$(curl -sg -m 40 -A curl/8 -o raw/trap_full/p$p.json -w '%{http_code}' "https://api-g.weedmaps.com/discovery/v1/listings/dispensaries/joyology-of-monroe/menu_items?page_size=50&page=$p")
  n=$(python3 -c "import json;print(len(json.load(open('raw/trap_full/p$p.json'))['data']['menu_items']))" 2>/dev/null)
  echo "$p $c $n $(date +%T)"
  [ "$n" = "0" ] && break
  sleep 0.8
done
