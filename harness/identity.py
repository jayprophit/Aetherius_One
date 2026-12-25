"""Round 14 (PI-003/PI-008 partial) — Secure Enclave-compatible ECDSA P-256 challenge-response
identity for owner and reviewer actions. Stdlib-only verification; private keys never reach Python.
This authenticates possession of an enrolled P-256 key for a one-use, action-bound challenge; it
does not by itself prove an independent human review — reviewer keys must be enrolled separately
from the owner's key and the UI still reports who signed."""
import base64, hashlib, json, os, secrets, time

class IdentityError(Exception): pass
P = 0xffffffff00000001000000000000000000000000ffffffffffffffffffffffff
A = P - 3
B = 0x5ac635d8aa3a93e7b3ebbd55769886bc651d06b0cc53b0f63bce3c3e27d2604b
N = 0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551
GX = 0x6b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945d898c296
GY = 0x4fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f5

def _inv(x, m): return pow(x, m - 2, m)
def _add(p, q):
    if p is None: return q
    if q is None: return p
    x1, y1 = p; x2, y2 = q
    if x1 == x2 and (y1 + y2) % P == 0: return None
    if p == q: lam = (3 * x1 * x1 + A) * _inv(2 * y1, P) % P
    else: lam = (y2 - y1) * _inv((x2 - x1) % P, P) % P
    x3 = (lam * lam - x1 - x2) % P
    return (x3, (lam * (x1 - x3) - y1) % P)
def _mul(k, pt):
    r = None
    while k:
        if k & 1: r = _add(r, pt)
        pt = _add(pt, pt); k >>= 1
    return r
def _on_curve(x, y): return 0 <= x < P and 0 <= y < P and (y * y - (x * x * x + A * x + B)) % P == 0

def canonical(payload):
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

def action_digest(action, binding):
    return "sha256:" + hashlib.sha256(canonical({"action": action, "binding": binding})).hexdigest()

def public_key_xy(b64):
    """Accept rawXYBase64 (64 bytes) or SPKI DER base64 (terminal uncompressed point)."""
    raw = base64.b64decode(b64)
    if len(raw) >= 65 and raw[-65] == 4: raw = raw[-65:]
    if len(raw) == 65 and raw[0] == 4: raw = raw[1:]
    if len(raw) != 64: raise IdentityError("unsupported public key encoding")
    x = int.from_bytes(raw[:32], "big"); y = int.from_bytes(raw[32:], "big")
    if not _on_curve(x, y): raise IdentityError("public key is not a valid P-256 point")
    return x, y

def _der_sig(sig_b64):
    raw = base64.b64decode(sig_b64)
    def rd_len(i):
        l = raw[i]; i += 1
        if l & 0x80:
            n = l & 0x7f; l = int.from_bytes(raw[i:i + n], "big"); i += n
        return l, i
    if raw[0] != 0x30: raise IdentityError("bad DER signature")
    _, i = rd_len(1)
    if raw[i] != 0x02: raise IdentityError("bad DER r")
    rl, i = rd_len(i + 1); r = int.from_bytes(raw[i:i + rl], "big"); i += rl
    if raw[i] != 0x02: raise IdentityError("bad DER s")
    sl, i = rd_len(i + 1); s = int.from_bytes(raw[i:i + sl], "big")
    if not (1 <= r < N and 1 <= s < N): raise IdentityError("signature out of range")
    return r, s

def verify_signature(public_key_b64, message_bytes, sig_b64):
    qx, qy = public_key_xy(public_key_b64)
    r, s = _der_sig(sig_b64)
    e = int.from_bytes(hashlib.sha256(message_bytes).digest(), "big")
    w = _inv(s, N); u1 = e * w % N; u2 = r * w % N
    pt = _add(_mul(u1, (GX, GY)), _mul(u2, (qx, qy)))
    if pt is None or pt[0] % N != r: raise IdentityError("signature verification failed")
    return True

class IdentityStore:
    DOC = "identities"
    def __init__(self, root, owner_key=None):
        from .store import JsonStore
        self.store = JsonStore(root); self.owner_key = owner_key
        self._d = self.store.read(self.DOC, {"schema": "identities/v1", "identities": {}, "challenges": {}})
    def _save(self): self.store.write(self.DOC, self._d)
    def _tx(self, fn, *a, **kw):
        lock = self.store.lock(self.DOC, timeout=10)
        try:
            self._d = self.store.read(self.DOC, {"schema": "identities/v1", "identities": {}, "challenges": {}})
            return fn(*a, **kw)
        finally:
            self.store.unlock(lock)
    def enroll(self, role, actor, public_key_b64, owner_key=None):
        return self._tx(self._enroll_locked, role, actor, public_key_b64, owner_key)
    def _enroll_locked(self, role, actor, public_key_b64, owner_key=None):
        import hmac
        if role not in ("owner", "reviewer"): raise IdentityError("role must be owner or reviewer")
        if not actor: raise IdentityError("actor required")
        # Enrolment of the first identity requires the owner key; later enrollments require it too.
        if self.owner_key is None or not hmac.compare_digest(str(owner_key or ""), str(self.owner_key)):
            raise IdentityError("owner authorisation required to enroll an identity")
        px, py = public_key_xy(public_key_b64)  # validate
        fp = "%064x:%064x" % (px, py)
        for other in self._d["identities"].values():
            if other.get("role") != role:
                try: ox, oy = public_key_xy(other["public_key"])
                except Exception: continue
                if "%064x:%064x" % (ox, oy) == fp:
                    raise IdentityError("owner and reviewer identities must use distinct cryptographic keys")
        key = role + ":" + actor; existing = self._d["identities"].get(key)
        if existing and existing.get("public_key") != public_key_b64: raise IdentityError("identity already enrolled with a different key; revoke first")
        self._d["identities"][key] = {"role": role, "actor": actor, "public_key": public_key_b64, "enrolled_at": time.time()}
        revoked = 0
        for c in self._d["challenges"].values():
            if c.get("role") == role and c.get("actor") == actor and not c.get("used"):
                c["used"] = True; c["revoked_by_reenrollment"] = True; revoked += 1
        self._save(); return {"role": role, "actor": actor, "challenges_revoked": revoked}
    def revoke(self, role, actor, owner_key=None):
        return self._tx(self._revoke_locked, role, actor, owner_key)
    def _revoke_locked(self, role, actor, owner_key=None):
        import hmac
        if self.owner_key is None or not hmac.compare_digest(str(owner_key or ""), str(self.owner_key)): raise IdentityError("owner authorisation required")
        key = role + ":" + actor
        if key not in self._d["identities"]: raise IdentityError("unknown identity")
        del self._d["identities"][key]; self._save(); return {"revoked": key}
    def request_challenge(self, role, actor, action, binding_digest, ttl=120):
        return self._tx(self._challenge_locked, role, actor, action, binding_digest, ttl)
    def _challenge_locked(self, role, actor, action, binding_digest, ttl=120):
        key = role + ":" + actor
        if key not in self._d["identities"]: raise IdentityError("unknown identity: %s" % key)
        cid = "chal_" + secrets.token_hex(12)
        payload = {"challenge_id": cid, "role": role, "actor": actor, "action": action, "binding_digest": binding_digest,
                   "expires": int(time.time()) + int(ttl)}
        self._d["challenges"][cid] = payload; self._save()
        return {"payload": payload, "sign_message_note": "Sign canonical JSON (sorted keys, no spaces) with the enrolled key via Pi receipt_sign"}
    def verify(self, signed_payload, signature_b64, action=None, binding_digest=None):
        """Checks challenge exists, matches bindings, is unexpired and unused, and the signature
        verifies against the enrolled key for payload.role+payload.actor. One-use: marked consumed."""
        lock = self.store.lock(self.DOC, timeout=10)
        try:
            self._d = self.store.read(self.DOC, self._d)
            return self._verify_locked(signed_payload, signature_b64, action, binding_digest)
        finally:
            self.store.unlock(lock)
    def _verify_locked(self, signed_payload, signature_b64, action, binding_digest):
        if not isinstance(signed_payload, dict): raise IdentityError("signed payload must be an object")
        cid = signed_payload.get("challenge_id"); rec = self._d["challenges"].get(cid)
        if not rec: raise IdentityError("unknown challenge")
        if rec.get("used"): raise IdentityError("challenge already used (replay refused)")
        for k in ("role", "actor", "action", "binding_digest", "expires"):
            if rec.get(k) != signed_payload.get(k): raise IdentityError("challenge binding mismatch: %s" % k)
        if time.time() > rec["expires"]:
            rec["used"] = True; rec["expired"] = True; self._save(); raise IdentityError("challenge expired")
        ident = self._d["identities"].get(rec["role"] + ":" + rec["actor"])
        if not ident: raise IdentityError("signing identity not enrolled")
        if action is not None and rec["action"] != action: raise IdentityError("action mismatch")
        if binding_digest is not None and rec["binding_digest"] != binding_digest: raise IdentityError("binding mismatch")
        verify_signature(ident["public_key"], canonical(signed_payload), signature_b64)
        rec["used"] = True; rec["used_at"] = time.time(); self._save()
        return {"verified": True, "role": rec["role"], "actor": rec["actor"], "action": rec["action"], "binding_digest": rec["binding_digest"]}

    # --- owner key-loss recovery (one-time hashed recovery codes) -----------------------------
    def _code_hash(self, code, salt):
        return hashlib.pbkdf2_hmac("sha256", str(code).encode("utf-8"), salt, 120000).hex()
    def issue_recovery_codes(self, count=8, owner_key=None):
        return self._tx(self._issue_codes_locked, count, owner_key)
    def _issue_codes_locked(self, count=8, owner_key=None):
        """Owner-only: (re)issues one-time recovery codes. Plaintext is returned ONCE and never stored.
        Reissues invalidate any previous unused codes."""
        import hmac
        if self.owner_key is None or not hmac.compare_digest(str(owner_key or ""), str(self.owner_key)):
            raise IdentityError("owner authorisation required to issue recovery codes")
        if not (1 <= int(count) <= 32): raise IdentityError("count must be 1..32")
        codes = ["AER-" + "-".join(secrets.token_hex(2).upper() for _ in range(4)) for _ in range(int(count))]
        entries = []
        for c in codes:
            salt = secrets.token_bytes(16)
            entries.append({"salt": salt.hex(), "hash": self._code_hash(c, salt)})
        self._d["recovery"] = {"codes": entries, "issued_at": time.time(), "used": [], "failed_attempts": 0, "audit": []}
        self._save()
        return {"codes": codes, "note": "Store offline; each code is single-use. Issuing again invalidates remaining old codes."}
    def recovery_status(self):
        self._d = self.store.read(self.DOC, self._d)
        r = self._d.get("recovery") or {}
        return {"remaining_codes": len(r.get("codes") or []), "used": len(r.get("used") or []),
                "failed_attempts": int(r.get("failed_attempts", 0)), "locked": int(r.get("failed_attempts", 0)) >= 10}
    def redeem_recovery_code(self, actor, new_public_key_b64, recovery_code):
        """Owner key-loss path: consumes one unused recovery code, replaces the enrolled owner key for
        `actor` (must already be an enrolled owner), revokes all outstanding challenges for that actor
        and invalidates the consumed code. Does not require AETHERIUS_OWNER_KEY; cannot run if no codes exist."""
        import hmac
        lock = self.store.lock(self.DOC, timeout=10)
        try:
            self._d = self.store.read(self.DOC, self._d)
            return self._redeem_locked(actor, new_public_key_b64, recovery_code)
        finally:
            self.store.unlock(lock)
    def _redeem_locked(self, actor, new_public_key_b64, recovery_code):
        import hmac
        key = "owner:" + str(actor)
        ident = self._d["identities"].get(key)
        if not ident: raise IdentityError("no enrolled owner identity: %s" % actor)
        npx, npy = public_key_xy(new_public_key_b64); nfp = "%064x:%064x" % (npx, npy)
        for other in self._d["identities"].values():
            if other.get("role") != "owner":
                try: ox, oy = public_key_xy(other["public_key"])
                except Exception: continue
                if "%064x:%064x" % (ox, oy) == nfp:
                    raise IdentityError("recovery cannot rotate owner onto a reviewer key")
        rec = self._d.get("recovery") or {}
        entries = list(rec.get("codes") or [])
        if int(rec.get("failed_attempts", 0)) >= 10: raise IdentityError("recovery locked after too many failed attempts; reissue codes with the owner key")
        if not entries: raise IdentityError("no recovery codes available; issue codes while owner key is available")
        code = str(recovery_code or "")
        matched = None
        for i, e in enumerate(entries):
            try: salt = bytes.fromhex(e["salt"])
            except Exception: continue
            if hmac.compare_digest(self._code_hash(code, salt), e["hash"]): matched = i; break
        if matched is None:
            rec["failed_attempts"] = int(rec.get("failed_attempts", 0)) + 1
            rec["audit"] = list(rec.get("audit") or [])[-49:] + [{"at": time.time(), "event": "failed_attempt", "actor": actor}]
            self._d["recovery"] = rec; self._save(); raise IdentityError("invalid recovery code")
        entries.pop(matched)
        rec["codes"] = entries; rec["used"] = list(rec.get("used") or []) + [{"actor": actor, "at": time.time()}]
        rec["failed_attempts"] = 0
        rec["audit"] = list(rec.get("audit") or [])[-49:] + [{"at": time.time(), "event": "redeemed", "actor": actor}]
        self._d["recovery"] = rec
        old = ident.get("public_key"); ident["public_key"] = new_public_key_b64; ident["recovered_at"] = time.time()
        ident.setdefault("previous_keys", []).append(old)
        revoked = 0
        for c in self._d["challenges"].values():
            if c.get("role") == "owner" and c.get("actor") == actor and not c.get("used"):
                c["used"] = True; c["revoked_by_recovery"] = True; revoked += 1
        self._save()
        return {"recovered": True, "actor": actor, "role": "owner", "remaining_codes": len(entries), "challenges_revoked": revoked}
