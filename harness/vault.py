"""Encrypted local backup + tested restore (pure stdlib, RFC 8439 ChaCha20-Poly1305 AEAD).

We implement the published RFC 8439 primitives rather than inventing a cipher; Poly1305 is
checked against the RFC test vector in harness/tests, and the AEAD round-trip, tamper and
wrong-passphrase cases are tested. Key derivation: scrypt (hashlib.scrypt), random 16-byte salt
per archive. Archive format: b"A1BK1" + salt(16) + nonce(12) + ciphertext + tag(16) over a gzip
of {"files": {relpath: {"sha256","size","content_b64"}}}. Only `state/`, `tasks`, `policy/`
and `evidence/` style JSON/text files under the root are included; binaries are skipped.
"""
import base64, gzip, hashlib, json, os, struct, time

class VaultError(Exception): pass

# ---------- RFC 8439 ChaCha20 ----------
def _rotl(v, n): return ((v << n) & 0xffffffff) | (v >> (32 - n))
def _quarter(x, a, b, c, d):
    x[a] = (x[a] + x[b]) & 0xffffffff; x[d] = _rotl(x[d] ^ x[a], 16)
    x[c] = (x[c] + x[d]) & 0xffffffff; x[b] = _rotl(x[b] ^ x[c], 12)
    x[a] = (x[a] + x[b]) & 0xffffffff; x[d] = _rotl(x[d] ^ x[a], 8)
    x[c] = (x[c] + x[d]) & 0xffffffff; x[b] = _rotl(x[b] ^ x[c], 7)

def chacha20_block(key, counter, nonce):
    const = b"expand 32-byte k"
    st = list(struct.unpack("<4I", const)) + list(struct.unpack("<8I", key)) + [counter & 0xffffffff] + list(struct.unpack("<3I", nonce))
    w = st[:]
    for _ in range(10):
        _quarter(w, 0, 4, 8, 12); _quarter(w, 1, 5, 9, 13); _quarter(w, 2, 6, 10, 14); _quarter(w, 3, 7, 11, 15)
        _quarter(w, 0, 5, 10, 15); _quarter(w, 1, 6, 11, 12); _quarter(w, 2, 7, 8, 13); _quarter(w, 3, 4, 9, 14)
    return struct.pack("<16I", *[(w[i] + st[i]) & 0xffffffff for i in range(16)])

def chacha20_xor(key, counter, nonce, data):
    out = bytearray()
    for i in range(0, len(data), 64):
        ks = chacha20_block(key, counter + i // 64, nonce)
        chunk = data[i:i + 64]
        out.extend(bytes(a ^ b for a, b in zip(chunk, ks)))
    return bytes(out)

# ---------- RFC 8439 Poly1305 ----------
def poly1305(key32, msg):
    r = int.from_bytes(key32[:16], "little") & 0x0ffffffc0ffffffc0ffffffc0fffffff
    s = int.from_bytes(key32[16:32], "little")
    p = (1 << 130) - 5
    acc = 0
    for i in range(0, len(msg), 16):
        n = int.from_bytes(msg[i:i + 16] + b"\x01", "little")
        acc = ((acc + n) * r) % p
    return ((acc + s) & ((1 << 128) - 1)).to_bytes(16, "little")

def _pad16(b): return b"\x00" * ((16 - len(b) % 16) % 16)

def _aead_tag(key, nonce, aad, ct):
    otk = chacha20_block(key, 0, nonce)[:32]
    mac_data = aad + _pad16(aad) + ct + _pad16(ct) + struct.pack("<QQ", len(aad), len(ct))
    return poly1305(otk, mac_data)

def aead_encrypt(key, nonce, plaintext, aad=b""):
    ct = chacha20_xor(key, 1, nonce, plaintext)
    return ct + _aead_tag(key, nonce, aad, ct)

def aead_decrypt(key, nonce, ciphertext_with_tag, aad=b""):
    if len(ciphertext_with_tag) < 16: raise VaultError("ciphertext too short")
    ct, tag = ciphertext_with_tag[:-16], ciphertext_with_tag[-16:]
    expect = _aead_tag(key, nonce, aad, ct)
    if not hashlib.sha256(tag + expect).digest() == hashlib.sha256(expect + tag).digest() or tag != expect:
        raise VaultError("authentication failed (wrong passphrase or tampered archive)")
    return chacha20_xor(key, 1, nonce, ct)

# ---------- backup / restore ----------
MAGIC = b"A1BK1"
SKIP_DIRS = {".git", "__pycache__", ".work-demo"}

def derive_key(passphrase, salt):
    return hashlib.scrypt(passphrase.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32, maxmem=64 * 1024 * 1024)

def collect(root):
    files = {}
    for d, dirs, fs in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not os.path.join(d, x).startswith(os.path.join(root, "backups"))]
        for f in fs:
            p = os.path.join(d, f)
            rel = os.path.relpath(p, root).replace(os.sep, "/")
            if rel.startswith("backups/") or f.endswith(".lock"): continue
            try: data = open(p, "rb").read()
            except OSError: continue
            if b"\x00" in data[:2048] or len(data) > 2_000_000: continue  # skip binaries and huge files
            files[rel] = {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data), "content_b64": base64.b64encode(data).decode("ascii")}
    return files

def create_backup(root, out_path, passphrase, aad=None):
    if not passphrase: raise VaultError("a passphrase/secret is required")
    files = collect(root)
    container = {"created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "root": os.path.abspath(root), "files": files}
    blob = gzip.compress(json.dumps(container, sort_keys=True).encode("utf-8"), mtime=0)
    salt = os.urandom(16); nonce = os.urandom(12)
    key = derive_key(passphrase, salt)
    ct = aead_encrypt(key, nonce, blob, aad=aad or b"A1BK1")
    archive = MAGIC + salt + nonce + ct
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "wb") as f: f.write(archive)
    return {"archive": os.path.basename(out_path), "bytes": len(archive), "files": len(files), "sha256_of_archive": hashlib.sha256(archive).hexdigest()}

def restore_backup(archive_path, dest, passphrase, aad=None):
    raw = open(archive_path, "rb").read()
    if raw[:5] != MAGIC: raise VaultError("not an A1 backup")
    salt, nonce, ct = raw[5:21], raw[21:33], raw[33:]
    key = derive_key(passphrase, salt)
    blob = aead_decrypt(key, nonce, ct, aad=aad or b"A1BK1")
    try:
        container = json.loads(gzip.decompress(blob).decode("utf-8"))
    except Exception as e:
        raise VaultError("archive content unreadable: %s" % e)
    os.makedirs(dest, exist_ok=True)
    restored = {}
    for rel, rec in container["files"].items():
        if rel.startswith("/") or ".." in rel.split("/"): raise VaultError("unsafe path in archive: %s" % rel)
        target = os.path.join(dest, rel)
        os.makedirs(os.path.dirname(target) or dest, exist_ok=True)
        data = base64.b64decode(rec["content_b64"])
        with open(target, "wb") as f: f.write(data)
        got = hashlib.sha256(data).hexdigest()
        if got != rec["sha256"]: raise VaultError("hash mismatch after restore: %s" % rel)
        restored[rel] = got
    return {"restored_files": len(restored), "created_at": container.get("created_at"), "hashes": restored}

def verify_archive(archive_path, passphrase):
    """Decrypt and verify every file hash WITHOUT writing (restore check pre-flight)."""
    raw = open(archive_path, "rb").read()
    if raw[:5] != MAGIC: raise VaultError("not an A1 backup")
    key = derive_key(passphrase, raw[5:21])
    container = json.loads(gzip.decompress(aead_decrypt(key, raw[21:33], raw[33:], aad=b"A1BK1")).decode("utf-8"))
    ok = all(hashlib.sha256(base64.b64decode(r["content_b64"])).hexdigest() == r["sha256"] for r in container["files"].values())
    if not ok: raise VaultError("file hash mismatch inside archive")
    return {"verified_files": len(container["files"]), "created_at": container.get("created_at")}
