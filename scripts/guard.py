#!/usr/bin/env python3
"""Sharp-drop & minimum-count guard before publishing menu.enc.
Compares newly exported deals.json against both an absolute floor (--min-items) and the
currently live published menu.enc (decrypted using TELEGRAM_BOT_PASSWORD). Refuses to publish
if item count drops sharply (> --max-drop fraction below live baseline).
"""
import argparse, gzip, hashlib, json, os, struct, sys, urllib.request
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

CTX = b"mi-menu-key-v1:"
REPO_URLS = {
    "mi": "https://raw.githubusercontent.com/itsb4685-arch/mi-deals-menu/main/menu.enc",
    "oh": "https://raw.githubusercontent.com/itsb4685-arch/oh-deals-menu/main/menu.enc",
}


def decrypt_mdm1(blob: bytes, pw: str) -> dict:
    if blob[:4] != b"MDM1" or blob[4] != 1:
        raise ValueError("not an MDM1 file")
    it = struct.unpack(">I", blob[5:9])[0]
    salt = blob[9:25]
    nonce = blob[25:37]
    key = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), CTX + salt, it, 32)
    plain = gzip.decompress(AESGCM(key).decrypt(nonce, blob[37:], blob[:37]))
    return json.loads(plain)


def fetch_live_baseline(state: str, pw: str) -> tuple[int | None, str | None]:
    url = REPO_URLS[state]
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "deals-refresh-guard/1.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            blob = resp.read()
        d = decrypt_mdm1(blob, pw)
        return len(d.get("items", [])), d.get("updated")
    except Exception as e:
        print(f"guard: could not read live baseline from {url} ({type(e).__name__}: {e})")
        return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", choices=["mi", "oh"], required=True)
    ap.add_argument("--deals", required=True)
    ap.add_argument("--min-items", type=int, default=1000)
    ap.add_argument("--max-drop", type=float, default=0.40)
    args = ap.parse_args()

    pw = os.environ.get("TELEGRAM_BOT_PASSWORD")
    if not pw:
        sys.exit("guard: TELEGRAM_BOT_PASSWORD is not set")

    d = json.load(open(args.deals))
    new_items = len(d.get("items", []))
    new_stores = len(d.get("stores", []))
    updated = d.get("updated", "unknown")

    if d.get("v") != 1 or new_items < args.min_items:
        sys.exit(
            f"guard: REFUSING TO PUBLISH {args.state.upper()} — only {new_items} items "
            f"(floor is {args.min_items}, stores={new_stores})"
        )

    base_items, base_updated = fetch_live_baseline(args.state, pw)
    if base_items is not None and base_items >= args.min_items:
        min_allowed = int(base_items * (1.0 - args.max_drop))
        ratio = new_items / base_items
        print(
            f"guard: {args.state.upper()} new={new_items} items ({new_stores} stores, updated={updated}) "
            f"vs live={base_items} (updated={base_updated}) -> {ratio:.1%}"
        )
        if new_items < min_allowed:
            sys.exit(
                f"guard: REFUSING TO PUBLISH {args.state.upper()} — sharp drop: "
                f"{new_items} items < {min_allowed} (>{int(args.max_drop * 100)}% below live {base_items})"
            )
    else:
        print(f"guard: {args.state.upper()} new={new_items} items ({new_stores} stores, updated={updated}); no live baseline")

    print(f"guard: OK for {args.state.upper()}")


if __name__ == "__main__":
    main()
