#!/bin/bash
# Ohio Deals refresh (add to the twice-daily routine). Needs TELEGRAM_BOT_PASSWORD in env (never printed; it is the app/menu password).
# 1) Weedmaps Ohio menus (~5 min, cached 6 h) 1b) Dutchie menus (~4 min) 1c) Jane menus (~1 min) 1d) JointCommerce (~1 min, headless Chrome)  2) publish: refreshes Ohio plate-reader cameras (keeps last good file on failure),
#    rebuilds the menu (build_data.py), encrypts it and pushes to github.com/itsb4685-arch/oh-deals-menu (+ /map/).
# Does not touch any Michigan file, bot or menu. Exit code = publish_menu.sh's (0 ok).
set -uo pipefail
cd /workspace/ohio-deals-data
exec 9>/workspace/ohio-deals-data/.refresh.lock; flock -n 9 || { echo "another Ohio refresh is running"; exit 3; }
timeout 360 python3 fetch_wm.py >| raw/fetch_wm.log 2>&1 || echo "fetch_wm.py failed (using cached menus)"
tail -1 raw/fetch_wm.log
# v1.1: Dutchie (stores' own embedded menus, rec pricing). Needs the curl_cffi venv; on failure the last good raw/dutchie_rows.json is kept (fetcher writes atomically).
timeout 360 /workspace/ohio-deals-data/.venv-cffi/bin/python fetch_dutchie.py >| raw/fetch_dutchie.log 2>&1 || echo "fetch_dutchie.py failed (using last good Dutchie menus)"
tail -1 raw/fetch_dutchie.log
# v1.2: Jane / iHeartJane (Beyond Hello, RISE, Consume, ...): public Algolia search used by the Jane embed; last good raw/jane_rows.json kept on failure.
timeout 240 /workspace/ohio-deals-data/.venv-cffi/bin/python fetch_jane.py >| raw/fetch_jane.log 2>&1 || echo "fetch_jane.py failed (using last good Jane menus)"
tail -1 raw/fetch_jane.log
# v1.3: JointCommerce via headless Chrome. v1.3.1 (Dec 13): JointCommerce is a fallback only. build_data.py uses a store's JointCommerce rows only
# when no other source has that store (3 Bloom + Bear River) or Weedmaps/Dutchie/Jane show under 60% as many of our brands' rows (thin menus).
# Last good raw/jc_rows.json kept on failure (used up to 36 h); hard 240 s cap so it can never hang the refresh.
# Dec 18, 2026: Bloom Akron, West Columbus and Seven Mile from Bloom's own site (bloommarijuana.com menu API). Last good bloom menus kept on failure; 300 s cap.
timeout 300 /workspace/ohio-deals-data/.venv-cffi/bin/python /workspace/bloom-oh/fetch_bloom.py >| /workspace/bloom-oh/fetch_bloom.log 2>&1 || echo "fetch_bloom.py failed (using last good Bloom menus)"
python3 /workspace/bloom-oh/bloom_rows.py || echo "bloom_rows.py failed (using last good Bloom rows)"
timeout 240 python3 fetch_jc.py >| raw/fetch_jc.log 2>&1 || echo "fetch_jc.py failed (using last good JointCommerce menus)"
tail -1 raw/fetch_jc.log
/workspace/ohio-deals-android/publish_menu.sh
rc=$?
python3 -c "import json;[print(' ',k,v['listings'],'listings /',v['stores'],'stores') for k,v in json.load(open('brand_counts.json')).items()]"
exit $rc
