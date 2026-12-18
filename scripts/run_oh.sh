#!/bin/bash
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CACHE_DIR="${CACHE_DIR:-$REPO_ROOT/.cache}"
mkdir -p "$CACHE_DIR"

# In GitHub Actions (where /workspace does not exist yet), symlink /workspace -> $REPO_ROOT/workspace
if [ ! -e /workspace ]; then
  sudo ln -s "$REPO_ROOT/workspace" /workspace
fi

# Ensure .venv-cffi/bin/python points to the active Python (which has curl_cffi installed)
if [ ! -x /workspace/ohio-deals-data/.venv-cffi/bin/python ]; then
  mkdir -p /workspace/ohio-deals-data/.venv-cffi/bin
  ln -sf "$(which python3)" /workspace/ohio-deals-data/.venv-cffi/bin/python
fi

FALLBACK_FILES=(
  ohio-deals-data/store_cache.json
  ohio-deals-data/raw/dutchie_rows.json
  ohio-deals-data/raw/dutchie_listings.json
  ohio-deals-data/raw/jane_rows.json
  ohio-deals-data/raw/jane_listings.json
  ohio-deals-data/raw/jc_rows.json
  ohio-deals-data/raw/bloom_rows.json
  ohio-deals-data/raw/bloom_listings.json
  ohio-deals-data/raw/jc_listings.json
)

# 1) Restore encrypted last-good fallback state (if cached)
python3 "$REPO_ROOT/scripts/state_crypto.py" unpack "$CACHE_DIR/oh_state.enc" /workspace

# 2) Run Ohio fetchers (each keeps last-good data on failure)
cd /workspace/ohio-deals-data
mkdir -p raw
timeout 360 python3 fetch_wm.py >| raw/fetch_wm.log 2>&1 || echo "fetch_wm.py failed (using cached menus)"
tail -n 3 raw/fetch_wm.log || true

timeout 360 /workspace/ohio-deals-data/.venv-cffi/bin/python fetch_dutchie.py >| raw/fetch_dutchie.log 2>&1 || echo "fetch_dutchie.py failed (using last good Dutchie menus)"
tail -n 3 raw/fetch_dutchie.log || true

timeout 240 /workspace/ohio-deals-data/.venv-cffi/bin/python fetch_jane.py >| raw/fetch_jane.log 2>&1 || echo "fetch_jane.py failed (using last good Jane menus)"
tail -n 3 raw/fetch_jane.log || true

# Dec 18, 2026: Bloom Akron, West Columbus and Seven Mile from Bloom's own site (bloommarijuana.com menu API); last good Bloom menus kept on failure; 300 s cap.
timeout 300 /workspace/ohio-deals-data/.venv-cffi/bin/python /workspace/bloom-oh/fetch_bloom.py >| /workspace/bloom-oh/fetch_bloom.log 2>&1 || echo "fetch_bloom.py failed (using last good Bloom menus)"
python3 /workspace/bloom-oh/bloom_rows.py || echo "bloom_rows.py failed (using last good Bloom rows)"

timeout 240 python3 fetch_jc.py >| raw/fetch_jc.log 2>&1 || echo "fetch_jc.py failed (using last good JointCommerce menus)"
tail -n 3 raw/fetch_jc.log || true

# 3) Build compact app JSON and run sharp-drop guard before publishing
TMP_JSON="$(mktemp /tmp/oh_deals_XXXXXX.json)"
trap 'rm -f "$TMP_JSON"' EXIT
python3 /workspace/ohio-deals-data/build_data.py "$TMP_JSON"
python3 "$REPO_ROOT/scripts/guard.py" --state oh --deals "$TMP_JSON" --min-items 1000 --max-drop 0.40

# 4) Encrypt and publish to itsb4685-arch/oh-deals-menu (skips push if DRY_RUN=1)
if [ "${DRY_RUN:-0}" = "1" ]; then
  echo "run_oh: DRY_RUN=1 — skipping git push"
else
  (cd /workspace/ohio-deals-android && ./publish_menu.sh)
fi

# 5) Save updated encrypted fallback state for next Actions run
python3 "$REPO_ROOT/scripts/state_crypto.py" pack /workspace "$CACHE_DIR/oh_state.enc" "${FALLBACK_FILES[@]}"
