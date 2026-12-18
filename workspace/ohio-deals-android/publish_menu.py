#!/usr/bin/env python3
"""Export the app menu (same JSON as the bundled data.js), gzip it, and encrypt it with AES-256-GCM.

Key = PBKDF2-HMAC-SHA256(password, b"mi-menu-key-v1:" + salt, ITER) -> 32 bytes.
The password comes from env TELEGRAM_BOT_PASSWORD and is never printed. The salt is random (made once,
kept in menu_key_salt.hex so installed apps can keep their derived key) and is stored in the file header.
This is a different construction (context string, salt, KDF) from the app's unlock hash.

File layout (menu.enc):  "MDM1" | ver(1)=1 | iter(uint32 BE) | salt(16) | nonce(12) | ciphertext+tag(16)
AAD = the 37-byte header. Plaintext = gzip(JSON).
Usage: publish_menu.py OUTDIR      -> OUTDIR/menu.enc, OUTDIR/alpr.enc (camera list, same format/key), OUTDIR/manifest.json
       publish_menu.py --decrypt FILE  -> checks decryption, prints item count only
"""
import gzip, hashlib, json, os, secrets, struct, subprocess, sys, tempfile, time
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

HERE = os.path.dirname(os.path.abspath(__file__))
ITER = 250000
CTX = b"mi-menu-key-v1:"
SALT_FILE = os.path.join(HERE, "menu_key_salt.hex")

def password():
    pw = os.environ.get("TELEGRAM_BOT_PASSWORD")
    if not pw: sys.exit("publish_menu: TELEGRAM_BOT_PASSWORD is not set")
    return pw

def salt():
    if not os.path.exists(SALT_FILE):
        with open(SALT_FILE, "w") as f: f.write(secrets.token_hex(16))
    return bytes.fromhex(open(SALT_FILE).read().strip())

def derive(pw, s, it=ITER):
    return hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), CTX + s, it, 32)

def encrypt(plain_json_bytes, pw):
    s = salt(); nonce = secrets.token_bytes(12)
    header = b"MDM1" + bytes([1]) + struct.pack(">I", ITER) + s + nonce
    ct = AESGCM(derive(pw, s)).encrypt(nonce, gzip.compress(plain_json_bytes, 9, mtime=0), header)
    return header + ct

def decrypt(blob, pw):
    if blob[:4] != b"MDM1" or blob[4] != 1: raise ValueError("not a menu file")
    it = struct.unpack(">I", blob[5:9])[0]; s = blob[9:25]; nonce = blob[25:37]
    return gzip.decompress(AESGCM(derive(pw, s, it)).decrypt(nonce, blob[37:], blob[:37]))

def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--decrypt":
        try: d = json.loads(decrypt(open(sys.argv[2], "rb").read(), password()))
        except Exception as e: sys.exit("publish_menu: decrypt FAILED (%s)" % type(e).__name__)
        if "cams" in d: print("decrypt ok: alpr cameras=%d generated=%s" % (len(d["cams"]), d.get("generated"))); return
        print("decrypt ok: v=%s items=%d stores=%d updated=%s" % (d.get("v"), len(d["items"]), len(d["stores"]), d["updated"])); return
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "menu-feed")
    os.makedirs(out, exist_ok=True)
    pw = password()
    with tempfile.TemporaryDirectory() as td:
        j = os.path.join(td, "deals.json")
        subprocess.run([sys.executable, "/workspace/ohio-deals-data/build_data.py", j], check=True, stdout=subprocess.DEVNULL)
        raw = open(j, "rb").read()
    d = json.loads(raw)
    if d.get("v") != 1 or len(d.get("items", [])) < 100: sys.exit("publish_menu: export looks wrong (%d items), not publishing" % len(d.get("items", [])))
    blob = encrypt(raw, pw)
    assert decrypt(blob, pw) == raw
    tmp = os.path.join(out, "menu.enc.tmp"); open(tmp, "wb").write(blob); os.replace(tmp, os.path.join(out, "menu.enc"))
    man = {"v": 1, "format": "MDM1", "file": "menu.enc", "updated": d["updated"], "generated": d["generated"],
           "bytes": len(blob), "sha256": hashlib.sha256(blob).hexdigest(), "published": int(time.time())}
    # camera list (public OpenStreetMap data, shipped encrypted like the menu); keeps the previous alpr.enc if no camera file exists
    ap = os.path.join(HERE, "alpr", "alpr_oh.json")
    if os.path.exists(ap):
        araw = open(ap, "rb").read(); ad = json.loads(araw)
        if len(ad.get("cams", [])) >= 50:
            ablob = encrypt(araw, pw); assert decrypt(ablob, pw) == araw
            tmp = os.path.join(out, "alpr.enc.tmp"); open(tmp, "wb").write(ablob); os.replace(tmp, os.path.join(out, "alpr.enc"))
            man["alpr"] = {"file": "alpr.enc", "generated": ad.get("generated"), "cameras": len(ad["cams"]), "bytes": len(ablob), "sha256": hashlib.sha256(ablob).hexdigest()}
            print("alpr.enc %d bytes, %d cameras (data from %s)" % (len(ablob), len(ad["cams"]), ad.get("generated")))
    json.dump(man, open(os.path.join(out, "manifest.json"), "w"), indent=1)
    print("menu.enc %d bytes, %d items, data as of %s" % (len(blob), len(d["items"]), d["updated"]))

if __name__ == "__main__": main()
