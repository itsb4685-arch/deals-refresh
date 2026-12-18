#!/bin/bash
# One command: export the latest menu, encrypt it, and upload it (overwriting) to the public data-feed repo.
# Needs TELEGRAM_BOT_PASSWORD in env (never printed) and a GitHub login on this box (gh auth login, or GH_TOKEN).
# Exit codes: 0 ok, 2 export/encrypt failed, 3 no GitHub credential, 4 push failed, 5 published copy failed to verify, 124 timeout.
# Overrides (for testing): MENU_REMOTE (git URL or local path), MENU_URL (URL to verify), MENU_TIMEOUT (seconds, default 240).
set -uo pipefail
cd "$(dirname "$0")"
REPO_SLUG=itsb4685-arch/mi-deals-menu
REMOTE=${MENU_REMOTE:-https://github.com/$REPO_SLUG.git}
URL=${MENU_URL:-https://raw.githubusercontent.com/$REPO_SLUG/main/menu.enc}
T=${MENU_TIMEOUT:-240}
fail() { echo "publish_menu: FAILED - $2" >&2; exit "$1"; }
if [ -z "${_MENU_INNER:-}" ]; then
  _MENU_INNER=1 timeout --kill-after=10 "$T" "$0" "$@"; rc=$?
  [ $rc -eq 124 ] && echo "publish_menu: FAILED - timed out after ${T}s" >&2
  exit $rc
fi
[ -n "${TELEGRAM_BOT_PASSWORD:-}" ] || fail 2 "TELEGRAM_BOT_PASSWORD is not set"
LOG=$(mktemp)
# camera list (OpenStreetMap, via Overpass): refreshed at most every 6 h, 100 s budget, and the last good alpr/alpr_mi.json is kept on any failure
ALPR_BUDGET=100 timeout --kill-after=5 110 python3 alpr/fetch_alpr.py 2>&1 | sed 's/^/  /' || true
python3 publish_menu.py menu-feed >"$LOG" 2>&1 || { sed 's/^/  /' "$LOG" >&2; rm -f "$LOG"; fail 2 "export/encrypt step failed"; }
cat "$LOG"
# credentials: GH_TOKEN/GITHUB_TOKEN or an existing gh login, used through gh's git helper. Token never echoed.
CRED=()
case "$REMOTE" in
  https://*)
    if command -v gh >/dev/null && gh auth status -h github.com >/dev/null 2>&1; then CRED=(-c credential.helper= -c 'credential.helper=!gh auth git-credential')
    else rm -f "$LOG"; fail 3 "no GitHub login on this box (run: gh auth login -h github.com -p https -w), or set GH_TOKEN"; fi ;;
esac
# first run only: create the public feed repo if it does not exist yet (needs the gh login)
if [ ${#CRED[@]} -gt 0 ] && ! gh repo view "$REPO_SLUG" >/dev/null 2>&1; then
  gh repo create "$REPO_SLUG" --public --description "data feed" >/dev/null 2>&1 || { rm -f "$LOG"; fail 4 "could not create github.com/$REPO_SLUG"; }
  echo "created public repo github.com/$REPO_SLUG"
fi
W=menu-repo; rm -rf "$W"; mkdir -p "$W"
cp menu-feed/menu.enc menu-feed/manifest.json "$W"/
[ -f menu-feed/alpr.enc ] && cp menu-feed/alpr.enc "$W"/
# public camera map (GitHub Pages: /map/). Camera locations only (public OpenStreetMap data), as plain JSON; the menu stays encrypted.
if [ -f alpr/alpr_mi.json ] && [ -d map-site ]; then
  mkdir -p "$W/map/leaflet" && cp map-site/index.html web/cammap.js web/cammap.css "$W/map/" && cp -r web/leaflet/. "$W/map/leaflet/" && touch "$W/.nojekyll"
  python3 -c "import json;d=json.load(open('alpr/alpr_mi.json'));json.dump({k:d[k] for k in ('v','fields','generated','source','counts','cams') if k in d},open('$W/map/cams.json','w'),separators=(',',':'))"
fi
cat > "$W/README.md" <<'EOF'
# data feed

Encrypted data feed used by a private app. Files are AES-256-GCM encrypted and are not readable without a key.

- menu.enc - encrypted payload
- alpr.enc - encrypted payload (map data)
- manifest.json - timestamp, size and checksum
- map/ - public camera map (OpenStreetMap camera data): https://itsb4685-arch.github.io/mi-deals-menu/map/
EOF
( cd "$W" && git init -q -b main && git add -A \
  && git -c user.name="data feed" -c user.email="feed@users.noreply.github.com" commit -q -m "update feed" \
  && GIT_TERMINAL_PROMPT=0 git "${CRED[@]}" push -q --force "$REMOTE" main:main ) >"$LOG" 2>&1 \
  || { sed -E 's#https://[^@/]*@#https://***@#g' "$LOG" >&2; rm -f "$LOG"; fail 4 "git push to $REMOTE failed"; }
rm -f "$LOG"
echo "pushed to $REMOTE (single commit, history replaced)"
# GitHub Pages for /map/ (first run only; harmless if already on)
if [ -d "$W/map" ] && [ ${#CRED[@]} -gt 0 ] && ! gh api "repos/$REPO_SLUG/pages" >/dev/null 2>&1; then
  gh api -X POST "repos/$REPO_SLUG/pages" -f 'source[branch]=main' -f 'source[path]=/' >/dev/null 2>&1 && echo "enabled GitHub Pages: https://${REPO_SLUG%%/*}.github.io/${REPO_SLUG#*/}/map/" || echo "note: could not enable GitHub Pages (map/ is still pushed)"
fi
# verify the public copy. ?t=<epoch> makes each request a fresh URL, so GitHub's ~5 min raw cache cannot hide a failed push
want=$(python3 -c "import json;print(json.load(open('menu-feed/manifest.json'))['sha256'])")
wanta=$(python3 -c "import json;print(json.load(open('menu-feed/manifest.json')).get('alpr',{}).get('sha256',''))")
AURL=${URL%menu.enc}alpr.enc
for i in 1 2 3 4 5 6; do
  sfx="?t=$(date +%s)$i"
  if curl -fsSL --max-time 30 -o menu-feed/check.enc "$URL$sfx"; then
    got=$(sha256sum menu-feed/check.enc | cut -d' ' -f1)
    if [ "$got" = "$want" ] && python3 publish_menu.py --decrypt menu-feed/check.enc >/dev/null; then
      rm -f menu-feed/check.enc
      if [ -n "$wanta" ]; then
        curl -fsSL --max-time 30 -o menu-feed/check.enc "$AURL$sfx" && [ "$(sha256sum menu-feed/check.enc | cut -d' ' -f1)" = "$wanta" ] && python3 publish_menu.py --decrypt menu-feed/check.enc >/dev/null || { rm -f menu-feed/check.enc; sleep 10; continue; }
        rm -f menu-feed/check.enc
      fi
      echo "publish_menu: OK - $URL serves the new menu and it decrypts"; [ -n "$wanta" ] && echo "publish_menu: OK - $AURL serves the camera list and it decrypts"; exit 0
    fi
  fi
  sleep 10
done
if [ -f menu-feed/check.enc ] && python3 publish_menu.py --decrypt menu-feed/check.enc >/dev/null 2>&1; then
  echo "publish_menu: OK - pushed; the public URL is still serving the previous copy from cache (updates within ~5 min)"; exit 0
fi
fail 5 "pushed, but $URL did not return a decryptable menu"
