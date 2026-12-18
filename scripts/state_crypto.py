#!/usr/bin/env python3
"""Encrypt/decrypt last-good pipeline fallback state for GitHub Actions cache (AES-256-GCM).
Never prints TELEGRAM_BOT_PASSWORD. Format: 'DSC1' | iter(4B BE) | salt(16B) | nonce(12B) | ct+tag.
"""
import hashlib, io, os, secrets, struct, sys, tarfile
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ITER = 200000
CTX = b"deals-state-cache-v1:"


def get_pw() -> str:
    pw = os.environ.get("TELEGRAM_BOT_PASSWORD")
    if not pw:
        sys.exit("state_crypto: TELEGRAM_BOT_PASSWORD is not set")
    return pw


def derive(pw: str, salt: bytes, it: int = ITER) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), CTX + salt, it, 32)


def pack(base_dir: str, rel_paths: list[str], out_enc: str) -> None:
    buf = io.BytesIO()
    count = 0
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for rel in rel_paths:
            full = os.path.join(base_dir, rel)
            if os.path.isfile(full):
                tf.add(full, arcname=rel)
                count += 1
    if count == 0:
        print("state_crypto: no files to pack, skipping")
        return
    raw = buf.getvalue()
    salt = secrets.token_bytes(16)
    nonce = secrets.token_bytes(12)
    header = b"DSC1" + struct.pack(">I", ITER) + salt + nonce
    ct = AESGCM(derive(get_pw(), salt)).encrypt(nonce, raw, header)
    os.makedirs(os.path.dirname(os.path.abspath(out_enc)), exist_ok=True)
    tmp = out_enc + ".tmp"
    with open(tmp, "wb") as f:
        f.write(header + ct)
    os.replace(tmp, out_enc)
    print(f"state_crypto: packed {count} files -> {out_enc} ({len(header) + len(ct)} bytes)")


def unpack(in_enc: str, base_dir: str) -> None:
    if not os.path.isfile(in_enc):
        print(f"state_crypto: no cache file at {in_enc} (fresh run)")
        return
    blob = open(in_enc, "rb").read()
    if blob[:4] != b"DSC1" or len(blob) < 52:
        print("state_crypto: invalid cache header, ignoring")
        return
    it = struct.unpack(">I", blob[4:8])[0]
    salt = blob[8:24]
    nonce = blob[24:36]
    try:
        raw = AESGCM(derive(get_pw(), salt, it)).decrypt(nonce, blob[36:], blob[:36])
    except Exception as e:
        print(f"state_crypto: decrypt failed ({type(e).__name__}), starting fresh")
        return
    count = 0
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tf:
        for m in tf.getmembers():
            if not m.isfile() or m.name.startswith("/") or ".." in m.name.split("/"):
                continue
            dest = os.path.join(base_dir, m.name)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with tf.extractfile(m) as src, open(dest, "wb") as dst:
                dst.write(src.read())
            count += 1
    print(f"state_crypto: restored {count} fallback files from {in_enc}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "pack":
        pack(sys.argv[2], sys.argv[4:], sys.argv[3])
    elif cmd == "unpack":
        unpack(sys.argv[2], sys.argv[3])
    else:
        sys.exit("Usage: state_crypto.py pack BASE OUT.enc REL... | unpack IN.enc BASE")
