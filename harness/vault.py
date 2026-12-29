"""Encrypted local backup + tested restore (pure stdlib, RFC 8439 ChaCha20-Poly1305 AEAD).

We implement the published RFC 8439 primitives rather than inventing a cipher; Poly1305 is
checked against the RFC test vector in harness/tests, and the AEAD round-trip, tamper and
wrong-passphrase cases are tested. Key derivation: scrypt (hashlib.scrypt), random 16-byte salt
per archive. Archive format: b"A1BK1" + salt(16) + nonce(12) + ciphertext + tag(16) over a gzip
of {"files": {relpath: {"sha256","size","content_b64"}}}. Only `state/`, `tasks`, `policy/`
and `evidence/` or `memory/` bounded UTF-8 text are selected; unrelated paths, common secret filenames, links and binaries are excluded. Restore is to an absent destination under a trusted local parent. Existing archives are read with strict member validation; this is experimental crypto, not a credential vault, certified secure erase, hostile concurrent filesystem isolation, or complete disaster-recovery qualification.
"""
import base64, gzip, hashlib, hmac, io, json, os, re, stat, struct, time, unicodedata, zlib
from pathlib import Path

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
    if not hmac.compare_digest(tag, expect):
        raise VaultError("authentication failed (wrong passphrase or tampered archive)")
    return chacha20_xor(key, 1, nonce, ct)

# ---------- backup / restore ----------
MAGIC = b"A1BK1"
# Purposefully narrow backup selection; this is not a credential vault.
ROOT_GROUPS = {"state", "tasks", "policy", "evidence", "memory"}
TEXT_SUFFIXES = {".json", ".jsonl", ".txt", ".md", ".yaml", ".yml"}
MAX_MEMBER = 2_000_000
MAX_TOTAL = 16_000_000
MAX_CONTAINER = 32_000_000
MAX_FILES = 4096
SECRET_NAME = re.compile(r"(?:^|[._-])(?:secrets?|credentials?|tokens?|passwords?|private[-_]?keys?|api[-_]?keys?|env)(?:[._-]|$)", re.I)
WINDOWS_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1,10)), *(f"LPT{i}" for i in range(1,10))}


def derive_key(passphrase, salt):
    if not isinstance(passphrase, str) or not passphrase:
        raise VaultError("a nonempty passphrase is required")
    return hashlib.scrypt(passphrase.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32, maxmem=64 * 1024 * 1024)


def _canonical_path(rel):
    if not isinstance(rel, str) or not rel or len(rel) > 1024 or "\\" in rel:
        raise VaultError("invalid archive path")
    parts = rel.split("/")
    if any(not part or part in {".", ".."} or part[-1] in {"."," "}
           or any(ord(c) < 32 or c in ':*?"<>|' for c in part)
           or part.split(".")[0].upper() in WINDOWS_RESERVED
           for part in parts):
        raise VaultError("invalid archive path")
    return parts


def _selected(rel):
    parts = _canonical_path(rel)
    if any(p.startswith(".") or SECRET_NAME.search(p) for p in parts):
        return False
    if Path(parts[-1]).suffix.lower() not in TEXT_SUFFIXES:
        return False
    return parts[0] in ROOT_GROUPS if len(parts) > 1 else Path(parts[0]).stem in ROOT_GROUPS


def _local_path(value):
    # Require trusted local parent directories; do not traverse symlinks or
    # parent components. Not a defence against a same-user concurrent rename.
    p = Path(os.path.abspath(value))
    for candidate in reversed([p, *p.parents]):
        try:
            mode = candidate.lstat().st_mode
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(mode):
            raise VaultError("symlink path refused")
        if candidate != p and not stat.S_ISDIR(mode):
            raise VaultError("non-directory path ancestor")
    return p


def _read_regular(path, limit):
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_size > limit:
        raise VaultError("not an eligible bounded regular file")
    fd = os.open(path, flags)
    try:
        with os.fdopen(fd, "rb", closefd=False) as source:
            opened = os.fstat(fd)
            if (not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1
                    or (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino)):
                raise VaultError("source identity changed")
            data = source.read(limit + 1)
            after = os.fstat(fd)
            if (len(data) > limit or (after.st_size, after.st_mtime_ns) != (opened.st_size, opened.st_mtime_ns)
                    or len(data) != opened.st_size):
                raise VaultError("source size or content changed")
            return data
    finally:
        os.close(fd)


def collect(root):
    root = _local_path(root)
    if not root.is_dir():
        raise VaultError("backup root must be a directory")
    files = {}; total = 0
    for d, dirs, fs in os.walk(root, followlinks=False):
        d = Path(d)
        dirs[:] = sorted(x for x in dirs if not x.startswith(".") and not SECRET_NAME.search(x)
                         and not (d / x).is_symlink()
                         and (d != root or x in ROOT_GROUPS))
        for name in sorted(fs):
            p = d / name
            rel = p.relative_to(root).as_posix()
            if not _selected(rel):
                continue
            try:
                data = _read_regular(_local_path(p), MAX_MEMBER)
            except (OSError, VaultError):
                continue  # excluded/unreadable inputs; not a whole-tree backup
            if b"\x00" in data:
                continue
            try:
                data.decode("utf-8")
            except UnicodeError:
                continue
            total += len(data)
            if total > MAX_TOTAL or len(files) >= MAX_FILES:
                raise VaultError("backup selection exceeds configured bounds")
            files[rel] = {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data),
                          "content_b64": base64.b64encode(data).decode("ascii")}
    _validate_files(files)
    return files


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise VaultError("duplicate JSON key in archive")
        result[key] = value
    return result


def _validate_files(files):
    if not isinstance(files, dict) or len(files) > MAX_FILES:
        raise VaultError("invalid archive member list")
    # A case-normalised directory/file prefix conflict is invalid on any OS.
    normalized = {}
    for rel in files:
        parts = _canonical_path(rel)
        # The authenticated reader must enforce the same selection policy
        # as the writer. A valid AEAD tag is not permission to restore
        # paths outside the bounded textual backup scope.
        if not _selected(rel):
            raise VaultError("archive member outside backup selection policy")
        folded = []
        for i, part in enumerate(parts):
            folded.append(unicodedata.normalize("NFC", part).casefold())
            key = "/".join(folded)
            identity = ("/".join(parts[:i+1]), i == len(parts)-1)
            if key in normalized and normalized[key] != identity:
                raise VaultError("archive path collision")
            normalized[key] = identity
    decoded = {}; total = 0
    for rel, rec in files.items():
        if not isinstance(rec, dict) or set(rec) != {"sha256","size","content_b64"}:
            raise VaultError("invalid archive member")
        size, digest, encoded = rec["size"], rec["sha256"], rec["content_b64"]
        if (type(size) is not int or not 0 <= size <= MAX_MEMBER
                or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
                or not isinstance(encoded, str) or len(encoded) > ((MAX_MEMBER+2)//3)*4):
            raise VaultError("invalid archive member metadata")
        try:
            data = base64.b64decode(encoded, validate=True)
        except (ValueError, TypeError) as exc:
            raise VaultError("invalid archive member encoding") from exc
        if (len(data) != size or base64.b64encode(data).decode("ascii") != encoded
                or not hmac.compare_digest(hashlib.sha256(data).hexdigest(), digest)):
            raise VaultError("archive member integrity mismatch")
        # A hand-built or older authenticated archive cannot smuggle
        # binary bytes through an otherwise permitted text extension.
        if b"\x00" in data:
            raise VaultError("archive member is not selected UTF-8 text")
        try:
            data.decode("utf-8")
        except UnicodeError:
            raise VaultError("archive member is not selected UTF-8 text") from None
        total += size
        if total > MAX_TOTAL:
            raise VaultError("archive exceeds total size bound")
        decoded[rel] = data
    return decoded


def _aad(value):
    if value is None:
        return MAGIC
    if not isinstance(value, bytes):
        raise VaultError("AAD must be bytes")
    return value


def create_backup(root, out_path, passphrase, aad=None):
    files = collect(root)
    # Avoid leaking absolute local path information in new archives.
    container = {"created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "files": files}
    encoded = json.dumps(container, sort_keys=True, allow_nan=False).encode("utf-8")
    if len(encoded) > MAX_CONTAINER:
        raise VaultError("archive container exceeds configured bound")
    blob = gzip.compress(encoded, mtime=0)
    salt = os.urandom(16); nonce = os.urandom(12)
    key = derive_key(passphrase, salt)
    archive = MAGIC + salt + nonce + aead_encrypt(key, nonce, blob, aad=_aad(aad))
    path = _local_path(out_path)
    created = False
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os,"O_BINARY",0), 0o600)
        created = True
        with os.fdopen(fd, "wb") as f:
            f.write(archive)
            f.flush()
            os.fsync(f.fileno())
    except OSError as exc:
        if created:
            path.unlink(missing_ok=True)
        raise VaultError("could not exclusively create backup archive") from exc
    return {"archive": path.name, "bytes": len(archive), "files": len(files), "sha256_of_archive": hashlib.sha256(archive).hexdigest()}


def _unpack(archive_path, passphrase, aad):
    try:
        raw = _read_regular(_local_path(archive_path), MAX_CONTAINER + 1024)
        if len(raw) < 49 or raw[:5] != MAGIC:
            raise VaultError("not an A1 backup")
        key = derive_key(passphrase, raw[5:21])
        blob = aead_decrypt(key, raw[21:33], raw[33:], aad=_aad(aad))
        with gzip.GzipFile(fileobj=io.BytesIO(blob)) as gz:
            plain = gz.read(MAX_CONTAINER + 1)
        if len(plain) > MAX_CONTAINER:
            raise VaultError("archive container exceeds configured bound")
        container = json.loads(plain.decode("utf-8"), object_pairs_hook=_unique_pairs,
                               parse_constant=lambda _: (_ for _ in ()).throw(VaultError("invalid JSON constant")))
        if not isinstance(container, dict) or "files" not in container:
            raise VaultError("invalid archive container")
        data = _validate_files(container["files"])
        return container, data
    except VaultError:
        raise
    except (OSError, ValueError, TypeError, EOFError, UnicodeError, zlib.error) as exc:
        raise VaultError("archive content unreadable") from exc


def restore_backup(archive_path, dest, passphrase, aad=None):
    # Preflight every byte before creating a fresh private destination.
    # Never restore over existing state or follow user-supplied symlink parents.
    container, files = _unpack(archive_path, passphrase, aad)
    dest = _local_path(dest)
    try:
        dest.mkdir(mode=0o700)
    except OSError as exc:
        raise VaultError("restore destination must be fresh and parent must exist") from exc
    created_dirs = {dest}; created_files = []
    try:
        restored = {}
        for rel, data in sorted(files.items()):
            target = dest.joinpath(*_canonical_path(rel))
            for parent in reversed(target.parents):
                if parent == dest or dest not in parent.parents or parent in created_dirs:
                    continue
                parent.mkdir(mode=0o700)
                created_dirs.add(parent)
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os,"O_BINARY",0), 0o600)
            created_files.append(target)
            with os.fdopen(fd, "wb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            restored[rel] = hashlib.sha256(_read_regular(target,MAX_MEMBER)).hexdigest()
            if not hmac.compare_digest(restored[rel], container["files"][rel]["sha256"]):
                raise VaultError("restored member integrity mismatch")
        return {"restored_files": len(restored), "created_at": container.get("created_at"), "hashes": restored}
    except (OSError, VaultError) as exc:
        for p in reversed(created_files):
            p.unlink(missing_ok=True)
        for p in sorted(created_dirs,key=lambda x:len(x.parts),reverse=True):
            p.rmdir()
        raise VaultError("restore failed; fresh output cleaned") from exc


def verify_archive(archive_path, passphrase, aad=None):
    """Authenticate and preflight every member WITHOUT writing."""
    container, files = _unpack(archive_path, passphrase, aad)
    return {"verified_files": len(files), "created_at": container.get("created_at")}
