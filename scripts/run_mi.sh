#!/bin/bash
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CACHE_DIR="${CACHE_DIR:-$REPO_ROOT/.cache}"
mkdir -p "$CACHE_DIR"

# In GitHub Actions (where /workspace does not exist yet), symlink /workspace -> $REPO_ROOT/workspace
if [ ! -e /workspace ]; then
  sudo ln -s "$REPO_ROOT/workspace" /workspace
fi

FALLBACK_FILES=(
  710labs-mi/final.json 710labs-mi/norm.json 710labs-mi/rows.json 710labs-mi/jcrows.json 710labs-mi/jcstores.json
  fearofboof-mi/final.json
  superdope-mi/final.json superdope-mi/wm_listings.json
  stiiizy-mi/final.json stiiizy-mi/norm.json
  bodegaboyz-mi/final.json
  muhameds-mi/rows.json muhameds-mi/summary.json
  cloutking-mi/rows.json cloutking-mi/summary.json
  monopolymelts-mi/rows.json monopolymelts-mi/summary.json
  flight-mi/rows.json
  backpackboyz-mi/rows.json
  brands19-mi/rows.json
  heady-mi/rows.json
  weedmaps-mi/rows.json weedmaps-mi/listings.json weedmaps-mi/qty.json weedmaps-mi/osrm_cache.json
  combined-mi/store_distances.json combined-mi/store_addresses.json
  dutchie-mi/rows.json dutchie-mi/listings.json
)

# 1) Restore encrypted last-good fallback state (if cached)
python3 "$REPO_ROOT/scripts/state_crypto.py" unpack "$CACHE_DIR/mi_state.enc" /workspace

# 2) Run all MI pipelines + combined build (skipping Telegram alerts in Actions)
python3 /workspace/telegram-deals-bot/update_job.py --no-alerts

# 3) Export compact app JSON and run sharp-drop guard before publishing
TMP_JSON="$(mktemp /tmp/mi_deals_XXXXXX.json)"
trap 'rm -f "$TMP_JSON"' EXIT
python3 /workspace/deals-android/export_data.py "$TMP_JSON"
python3 "$REPO_ROOT/scripts/guard.py" --state mi --deals "$TMP_JSON" --min-items 1000 --max-drop 0.40

# 4) Encrypt and publish to itsb4685-arch/mi-deals-menu (skips push if DRY_RUN=1)
if [ "${DRY_RUN:-0}" = "1" ]; then
  echo "run_mi: DRY_RUN=1 — skipping git push"
else
  (cd /workspace/deals-android && ./publish_menu.sh)
fi

# 5) Save updated encrypted fallback state for next Actions run
python3 "$REPO_ROOT/scripts/state_crypto.py" pack /workspace "$CACHE_DIR/mi_state.enc" "${FALLBACK_FILES[@]}"
