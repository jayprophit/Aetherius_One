"""Reusable auth/RBAC/session source injected into generated applications.

Uses stdlib hashlib.pbkdf2_hmac (PBKDF2-HMAC-SHA256), secrets, hmac.compare_digest.
No default credentials; initial admin provisioned only via environment variables.
"""
from __future__ import annotations

AUTH_SOURCE = r'''"""Authentication, RBAC, ownership and audit support for generated apps."""
from __future__ import annotations
import hashlib, hmac, os, re, secrets, sqlite3, time
from datetime import datetime, timezone

PBKDF2_ITER = 310_000
SESSION_TTL = int(os.environ.get("SESSION_TTL_SECONDS", "3600"))
EMAIL_RE = re.compile(r"^[^@\s]{1,120}@[^@\s]{1,120}\.[^@\s]{1,40}$")
ROLE_PERMISSIONS = {"user": {"resource.read", "resource.create", "resource.update_own"},
                    "admin": {"resource.read", "resource.create", "resource.update_own", "admin.users", "admin.all"}}

class AuthError(PermissionError):
    def __init__(self, message, code="unauthenticated"):
        super().__init__(message); self.code = code

def now_ts(): return time.time()
def iso(ts=None): return datetime.fromtimestamp(ts if ts is not None else time.time(), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def _conn(db_path):
    con = sqlite3.connect(db_path, timeout=10); con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON"); return con

class AuthService:
    def __init__(self, db_path):
        self.db_path = str(db_path); self.init_schema(); self._login_attempts = {}
    def init_schema(self):
        con = _conn(self.db_path)
        try:
            con.executescript("""
            CREATE TABLE IF NOT EXISTS users (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              email TEXT NOT NULL UNIQUE COLLATE NOCASE,
              password_hash TEXT NOT NULL,
              role TEXT NOT NULL DEFAULT 'user' CHECK(role IN ('user','admin')),
              created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              token_hash TEXT NOT NULL UNIQUE,
              user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
              csrf_token TEXT NOT NULL,
              created_at REAL NOT NULL,
              expires_at REAL NOT NULL,
              revoked INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS audit_events (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              at TEXT NOT NULL,
              actor_id INTEGER,
              action TEXT NOT NULL,
              target TEXT,
              detail TEXT
            );
            CREATE TABLE IF NOT EXISTS ownership (
              resource_type TEXT NOT NULL,
              resource_id INTEGER NOT NULL,
              owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
              created_at TEXT NOT NULL,
              PRIMARY KEY(resource_type, resource_id)
            );
            CREATE INDEX IF NOT EXISTS idx_sessions_hash ON sessions(token_hash);
            CREATE INDEX IF NOT EXISTS idx_ownership_owner ON ownership(owner_id);
            """)
            con.commit()
        finally: con.close()
        self.ensure_admin_from_env()
    @staticmethod
    def _hash_password(password):
        salt = secrets.token_bytes(16)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITER, dklen=32)
        return "pbkdf2_sha256$%d$%s$%s" % (PBKDF2_ITER, salt.hex(), dk.hex())
    @staticmethod
    def _verify_password(password, encoded):
        try:
            alg, iters, salt_hex, hash_hex = encoded.split("$", 3)
            if alg != "pbkdf2_sha256": return False
            dk = hashlib.pbkdf2_hmac("sha256", str(password).encode("utf-8"), bytes.fromhex(salt_hex), int(iters), dklen=len(bytes.fromhex(hash_hex)))
            return hmac.compare_digest(dk, bytes.fromhex(hash_hex))
        except Exception: return False
    def audit(self, actor_id, action, target=None, detail=None):
        con = _conn(self.db_path)
        try:
            con.execute("INSERT INTO audit_events(at,actor_id,action,target,detail) VALUES (?,?,?,?,?)",
                        (iso(), actor_id, str(action)[:80], str(target)[:120] if target is not None else None, str(detail)[:200] if detail else None))
            con.commit()
        finally: con.close()
    def ensure_admin_from_env(self):
        email = os.environ.get("APP_ADMIN_EMAIL", "").strip().lower(); password = os.environ.get("APP_ADMIN_PASSWORD", "")
        if not email or not password: return
        self._create_user(email, password, role="admin", audit_actor=None, allow_existing=True)
    def _create_user(self, email, password, role="user", audit_actor=None, allow_existing=False):
        email = str(email or "").strip().lower(); password = str(password or "")
        if not EMAIL_RE.fullmatch(email): raise AuthError("valid email required", "validation")
        if len(password) < 8: raise AuthError("password must be at least 8 characters", "validation")
        con = _conn(self.db_path)
        try:
            existing = con.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
            if existing:
                if allow_existing: return dict(con.execute("SELECT id,email,role FROM users WHERE id=?", (existing["id"],)).fetchone())
                raise AuthError("email already registered", "conflict")
            cur = con.execute("INSERT INTO users(email,password_hash,role,created_at) VALUES (?,?,?,?)",
                              (email, self._hash_password(password), role, iso()))
            uid = cur.lastrowid; con.commit()
        finally: con.close()
        self.audit(audit_actor, "user_registered", email, "role=" + role)
        return {"id": uid, "email": email, "role": role}
    def register(self, email, password):
        return self._create_user(email, password, role="user", audit_actor=None)
    def login(self, email, password, client_key="local"):
        email = str(email or "").strip().lower(); now = now_ts()
        arr = [t for t in self._login_attempts.get(client_key, []) if now - t < 300]
        self._login_attempts[client_key] = arr
        if len(arr) >= 5:
            self.audit(None, "login_rate_limited", client_key)
            raise AuthError("too many login attempts; try later", "rate_limit")
        con = _conn(self.db_path)
        try:
            row = con.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
            if not row or not self._verify_password(password, row["password_hash"]):
                self._login_attempts.setdefault(client_key, []).append(now)
                self.audit(row["id"] if row else None, "login_failed", email)
                raise AuthError("invalid credentials", "invalid_credentials")
            token = secrets.token_urlsafe(32); csrf = secrets.token_urlsafe(24); thash = hashlib.sha256(token.encode()).hexdigest()
            exp = now + SESSION_TTL
            con.execute("INSERT INTO sessions(token_hash,user_id,csrf_token,created_at,expires_at,revoked) VALUES (?,?,?,?,?,0)", (thash, row["id"], csrf, now, exp))
            con.commit(); user = {"id": row["id"], "email": row["email"], "role": row["role"]}
        finally: con.close()
        self._login_attempts.pop(client_key, None)
        self.audit(user["id"], "login_success", user["email"])
        return {"token": token, "csrf_token": csrf, "user": user, "expires_at": exp}
    def authenticate(self, token):
        if not token: raise AuthError("authentication required")
        thash = hashlib.sha256(str(token).encode()).hexdigest(); now = now_ts()
        con = _conn(self.db_path)
        try:
            row = con.execute("""SELECT s.*, u.email, u.role FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=?""", (thash,)).fetchone()
            if not row: raise AuthError("invalid session")
            if row["revoked"]: raise AuthError("session revoked")
            if row["expires_at"] <= now:
                con.execute("UPDATE sessions SET revoked=1 WHERE id=?", (row["id"],)); con.commit()
                raise AuthError("session expired")
            return {"id": row["user_id"], "email": row["email"], "role": row["role"], "csrf_token": row["csrf_token"], "session_id": row["id"]}
        finally: con.close()
    def require_csrf(self, session, presented):
        if not presented or not hmac.compare_digest(str(presented), str(session["csrf_token"])):
            raise AuthError("invalid CSRF token", "csrf")
    def logout(self, token):
        if not token: return
        thash = hashlib.sha256(str(token).encode()).hexdigest(); con = _conn(self.db_path)
        try:
            row = con.execute("SELECT user_id FROM sessions WHERE token_hash=?", (thash,)).fetchone()
            con.execute("UPDATE sessions SET revoked=1 WHERE token_hash=?", (thash,)); con.commit()
        finally: con.close()
        if row: self.audit(row["user_id"], "logout")
    def list_users(self, session):
        if session.get("role") != "admin": raise AuthError("forbidden", "forbidden")
        con = _conn(self.db_path)
        try: return [dict(r) for r in con.execute("SELECT id,email,role,created_at FROM users ORDER BY id").fetchall()]
        finally: con.close()
    def claim(self, resource_type, resource_id, owner_id):
        con = _conn(self.db_path)
        try:
            con.execute("INSERT OR IGNORE INTO ownership(resource_type,resource_id,owner_id,created_at) VALUES (?,?,?,?)",
                        (str(resource_type), int(resource_id), int(owner_id), iso())); con.commit()
        finally: con.close()
    def owned_ids(self, resource_type, user):
        if user.get("role") == "admin": return None
        con = _conn(self.db_path)
        try: return {int(r["resource_id"]) for r in con.execute("SELECT resource_id FROM ownership WHERE resource_type=? AND owner_id=?", (resource_type, user["id"])).fetchall()}
        finally: con.close()
    def can_access(self, resource_type, resource_id, user):
        if user.get("role") == "admin": return True
        con = _conn(self.db_path)
        try: return con.execute("SELECT 1 FROM ownership WHERE resource_type=? AND resource_id=? AND owner_id=?", (resource_type, int(resource_id), user["id"])).fetchone() is not None
        finally: con.close()
    def require_access(self, resource_type, resource_id, user):
        if not self.can_access(resource_type, resource_id, user): raise AuthError("forbidden resource access", "forbidden")
'''

AUTH_HTML = r'''
<div id="auth-screen" style="position:fixed;inset:0;z-index:9999;background:#f5f2ea;display:flex;align-items:center;justify-content:center;padding:18px">
 <div style="max-width:420px;width:100%;background:#fffdf8;border:1px solid #d9d4c8;border-radius:16px;padding:20px;box-shadow:0 8px 30px rgba(16,59,56,.12)">
  <h1 id="auth-title" style="margin:0 0 8px;font-size:1.35rem">Sign in</h1>
  <p class="meta" id="auth-sub">Authentication is required to access this application.</p>
  <form id="login-form"><label for="login-email">Email</label><input id="login-email" type="email" autocomplete="username" required>
   <label for="login-password">Password</label><input id="login-password" type="password" autocomplete="current-password" required>
   <button type="submit" id="login-submit">Sign in</button></form>
  <form id="register-form" class="hidden" style="margin-top:14px"><h2 style="font-size:1rem">Create account</h2>
   <label for="register-email">Email</label><input id="register-email" type="email" autocomplete="username" required>
   <label for="register-password">Password (minimum 8 characters)</label><input id="register-password" type="password" autocomplete="new-password" required minlength="8">
   <button type="submit" class="secondary" id="register-submit">Create account</button></form>
  <p><button type="button" class="secondary" id="auth-toggle">Create account instead</button></p>
  <div id="auth-msg" class="error" role="alert"></div>
 </div>
</div>
<div id="session-bar" class="hidden" style="background:#0b2e2b;color:#f3f0e6;padding:8px 18px;display:flex;justify-content:space-between;align-items:center;font-size:.88rem">
 <span id="session-user"></span><button id="logout-button" class="secondary" style="margin:0;padding:5px 10px">Sign out</button>
</div>
'''

AUTH_JS = r'''
(function(){
  window.__csrfToken = null;
  const nativeFetch = window.fetch.bind(window);
  window.fetch = function(url, opts){
    opts = opts || {};
    const method = String(opts.method || 'GET').toUpperCase();
    const headers = Object.assign({}, opts.headers || {});
    if (!['GET','HEAD','OPTIONS'].includes(method) && window.__csrfToken) headers['X-CSRF-Token'] = window.__csrfToken;
    return nativeFetch(url, Object.assign({}, opts, {headers: headers, credentials: 'same-origin'}));
  };
  const q = id => document.getElementById(id);
  async function authApi(path, opts){
    const res = await window.fetch(path, opts); const data = await res.json().catch(()=>({error:'invalid response'}));
    if (!res.ok) throw new Error(data.error || ('HTTP '+res.status)); return data;
  }
  function showAuth(msg){ q('auth-screen').style.display='flex'; q('session-bar').classList.add('hidden'); if(msg) q('auth-msg').textContent=msg; }
  function hideAuth(user){ q('auth-screen').style.display='none'; q('session-bar').classList.remove('hidden'); q('session-user').textContent='Signed in as '+user.email+' ('+user.role+')'; }
  async function waitApp(){ if (window.__startApp) { try { await window.__startApp(); } catch(e) { console.error(e); } } }
  async function boot(){
    try {
      const me = await authApi('/api/auth/me');
      window.__csrfToken = me.csrf_token; hideAuth(me.user); await waitApp();
    } catch (e) { showAuth(''); }
  }
  q('auth-toggle').addEventListener('click', ()=>{ q('login-form').classList.toggle('hidden'); q('register-form').classList.toggle('hidden'); q('auth-title').textContent = q('login-form').classList.contains('hidden') ? 'Create account' : 'Sign in'; q('auth-msg').textContent=''; });
  q('register-form').addEventListener('submit', async e=>{ e.preventDefault(); q('auth-msg').textContent=''; try { await authApi('/api/auth/register',{method:'POST',body:JSON.stringify({email:q('register-email').value,password:q('register-password').value})}); q('login-email').value=q('register-email').value; q('login-password').value=''; q('register-form').classList.add('hidden'); q('login-form').classList.remove('hidden'); q('auth-title').textContent='Sign in'; q('auth-msg').textContent='Account created. Please sign in.'; q('auth-msg').className='ok'; } catch(err){ q('auth-msg').className='error'; q('auth-msg').textContent=err.message; } });
  q('login-form').addEventListener('submit', async e=>{ e.preventDefault(); q('auth-msg').textContent=''; try { const d=await authApi('/api/auth/login',{method:'POST',body:JSON.stringify({email:q('login-email').value,password:q('login-password').value})}); window.__csrfToken=d.csrf_token; hideAuth(d.user); await waitApp(); } catch(err){ q('auth-msg').className='error'; q('auth-msg').textContent=err.message; } });
  q('logout-button').addEventListener('click', async ()=>{ try { await window.fetch('/api/auth/logout',{method:'POST'}); } catch(e){} window.__csrfToken=null; location.reload(); });
  boot();
})();
'''
