"""Multi-user authentication (Web sessions + Subsonic/DSub token & password auth).

Zero external dependencies: uses Python stdlib PBKDF2-HMAC-SHA256 for web logins
and Encrypt-then-MAC (HMAC-SHA256 CTR + HMAC-SHA256 tag) with a local 0600 key
file for Subsonic MD5(password + salt) verification.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

PBKDF2_ITERATIONS = 200_000
SESSION_TTL_DAYS = 30
SESSION_COOKIE_NAME = "smartpl_session"
_USERNAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,31}$")


@dataclass
class User:
    id: int
    username: str
    display_name: str
    role: str
    is_active: bool
    created_at: float
    last_login_at: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "username": self.username,
            "display_name": self.display_name or self.username,
            "role": self.role,
            "is_admin": self.role == "admin",
            "is_active": self.is_active,
            "created_at": self.created_at,
            "last_login_at": self.last_login_at,
        }


def _row_to_user(row: sqlite3.Row) -> User:
    return User(
        id=int(row["id"]),
        username=row["username"],
        display_name=row["display_name"] or "",
        role=row["role"] or "user",
        is_active=bool(row["is_active"]),
        created_at=float(row["created_at"]),
        last_login_at=float(row["last_login_at"]) if row["last_login_at"] is not None else None,
    )


def _secret_key_path(db_path: str) -> str:
    env_override = os.environ.get("SMARTPL_SECRET_KEY_FILE")
    if env_override:
        return os.path.abspath(os.path.expanduser(env_override))
    return os.path.join(os.path.dirname(os.path.abspath(db_path)), ".secret_key")


def load_or_create_secret_key(db_path: str) -> bytes:
    """Load the 32-byte server secret key (or create it with chmod 600)."""
    key_path = _secret_key_path(db_path)
    if os.path.isfile(key_path):
        raw = open(key_path, "r", encoding="utf-8").read().strip()
        try:
            key = bytes.fromhex(raw)
            if len(key) == 32:
                return key
        except ValueError:
            pass

    os.makedirs(os.path.dirname(key_path), exist_ok=True)
    key = secrets.token_bytes(32)
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    fd = os.open(key_path, flags, 0o600)
    try:
        os.write(fd, (key.hex() + "\n").encode("ascii"))
    finally:
        os.close(fd)
    try:
        os.chmod(key_path, 0o600)
    except OSError:
        pass
    return key


def hash_password(password: str) -> str:
    """Hash a password with PBKDF2-HMAC-SHA256."""
    if not password:
        raise ValueError("Le mot de passe ne peut pas être vide.")
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash."""
    if not password or not stored_hash:
        return False
    parts = stored_hash.split("$")
    if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
        return False
    try:
        iters = int(parts[1])
        salt = bytes.fromhex(parts[2])
        expected = bytes.fromhex(parts[3])
    except ValueError:
        return False
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iters)
    return hmac.compare_digest(dk, expected)


def _derive_stream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        block = hmac.new(enc_key, nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:length])


def encrypt_subsonic_secret(plaintext: str, master_key: bytes) -> str:
    """Encrypt password with Encrypt-then-MAC (HMAC-SHA256 stream + HMAC-SHA256 tag)."""
    enc_key = hmac.new(master_key, b"smartpl-subsonic-enc-v1", hashlib.sha256).digest()
    mac_key = hmac.new(master_key, b"smartpl-subsonic-mac-v1", hashlib.sha256).digest()
    nonce = secrets.token_bytes(16)
    pt = plaintext.encode("utf-8")
    stream = _derive_stream(enc_key, nonce, len(pt))
    ct = bytes(a ^ b for a, b in zip(pt, stream))
    tag = hmac.new(mac_key, b"v1" + nonce + ct, hashlib.sha256).digest()
    return "v1:" + base64.urlsafe_b64encode(nonce + tag + ct).decode("ascii")


def decrypt_subsonic_secret(token: str, master_key: bytes) -> Optional[str]:
    """Verify MAC and decrypt a Subsonic password secret."""
    if not token or not token.startswith("v1:"):
        return None
    try:
        blob = base64.urlsafe_b64decode(token[3:].encode("ascii"))
    except Exception:
        return None
    if len(blob) < 48:
        return None
    nonce = blob[:16]
    tag = blob[16:48]
    ct = blob[48:]
    mac_key = hmac.new(master_key, b"smartpl-subsonic-mac-v1", hashlib.sha256).digest()
    expected_tag = hmac.new(mac_key, b"v1" + nonce + ct, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected_tag):
        return None
    enc_key = hmac.new(master_key, b"smartpl-subsonic-enc-v1", hashlib.sha256).digest()
    stream = _derive_stream(enc_key, nonce, len(ct))
    pt = bytes(a ^ b for a, b in zip(ct, stream))
    try:
        return pt.decode("utf-8")
    except UnicodeDecodeError:
        return None


def validate_username(username: str) -> str:
    clean = (username or "").strip()
    if not _USERNAME_RE.match(clean):
        raise ValueError(
            "Nom d'utilisateur invalide (2 à 32 caractères : lettres, chiffres, '.', '_' ou '-', commençant par une lettre ou un chiffre)."
        )
    return clean


def count_users(conn: sqlite3.Connection) -> int:
    return int(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0])


def has_users(conn: sqlite3.Connection) -> bool:
    return count_users(conn) > 0


def list_users(conn: sqlite3.Connection) -> List[User]:
    rows = conn.execute("SELECT * FROM users ORDER BY CASE WHEN role = 'admin' THEN 0 ELSE 1 END, username COLLATE NOCASE ASC").fetchall()
    return [_row_to_user(r) for r in rows]


def get_user_by_id(conn: sqlite3.Connection, user_id: int) -> Optional[User]:
    row = conn.execute("SELECT * FROM users WHERE id = ?", (int(user_id),)).fetchone()
    return _row_to_user(row) if row else None


def get_user_by_username(conn: sqlite3.Connection, username: str) -> Optional[User]:
    row = conn.execute("SELECT * FROM users WHERE username = ? COLLATE NOCASE", ((username or "").strip(),)).fetchone()
    return _row_to_user(row) if row else None


def _resolve_user_row(conn: sqlite3.Connection, username_or_id: str | int) -> Optional[sqlite3.Row]:
    if isinstance(username_or_id, int):
        return conn.execute("SELECT * FROM users WHERE id = ?", (username_or_id,)).fetchone()
    return conn.execute("SELECT * FROM users WHERE username = ? COLLATE NOCASE", (username_or_id.strip(),)).fetchone()


def create_user(
    conn: sqlite3.Connection,
    db_path: str,
    username: str,
    password: str,
    role: str = "user",
    display_name: str = "",
    allow_short_password: bool = False,
) -> User:
    clean_u = validate_username(username)
    min_len = 1 if allow_short_password else 4
    if len(password or "") < min_len:
        raise ValueError(f"Le mot de passe doit contenir au moins {min_len} caractères.")
    clean_role = (role or "user").strip().lower()
    if clean_role not in ("admin", "user"):
        raise ValueError("Rôle invalide (valeurs acceptées : admin, user).")

    master_key = load_or_create_secret_key(db_path)
    pw_hash = hash_password(password)
    sub_enc = encrypt_subsonic_secret(password, master_key)
    now = time.time()

    try:
        cur = conn.execute(
            """
            INSERT INTO users (username, display_name, role, password_hash, subsonic_enc, is_active, created_at)
            VALUES (?, ?, ?, ?, ?, 1, ?)
            """,
            (clean_u, (display_name or "").strip(), clean_role, pw_hash, sub_enc, now),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        raise ValueError(f"L'utilisateur « {clean_u} » existe déjà.")

    user = get_user_by_id(conn, int(cur.lastrowid))
    assert user is not None
    return user


def set_user_password(
    conn: sqlite3.Connection,
    db_path: str,
    username_or_id: str | int,
    new_password: str,
    invalidate_sessions: bool = True,
) -> User:
    if len(new_password or "") < 4:
        raise ValueError("Le mot de passe doit contenir au moins 4 caractères.")
    row = _resolve_user_row(conn, username_or_id)
    if not row:
        raise ValueError(f"Utilisateur introuvable : {username_or_id}")

    master_key = load_or_create_secret_key(db_path)
    pw_hash = hash_password(new_password)
    sub_enc = encrypt_subsonic_secret(new_password, master_key)
    conn.execute(
        "UPDATE users SET password_hash = ?, subsonic_enc = ? WHERE id = ?",
        (pw_hash, sub_enc, row["id"]),
    )
    if invalidate_sessions:
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (row["id"],))
    conn.commit()
    user = get_user_by_id(conn, int(row["id"]))
    assert user is not None
    return user


def set_user_role(conn: sqlite3.Connection, username_or_id: str | int, role: str) -> User:
    clean_role = (role or "").strip().lower()
    if clean_role not in ("admin", "user"):
        raise ValueError("Rôle invalide (valeurs acceptées : admin, user).")
    row = _resolve_user_row(conn, username_or_id)
    if not row:
        raise ValueError(f"Utilisateur introuvable : {username_or_id}")
    conn.execute("UPDATE users SET role = ? WHERE id = ?", (clean_role, row["id"]))
    conn.commit()
    user = get_user_by_id(conn, int(row["id"]))
    assert user is not None
    return user


def set_user_active(conn: sqlite3.Connection, username_or_id: str | int, is_active: bool) -> User:
    row = _resolve_user_row(conn, username_or_id)
    if not row:
        raise ValueError(f"Utilisateur introuvable : {username_or_id}")
    conn.execute("UPDATE users SET is_active = ? WHERE id = ?", (1 if is_active else 0, row["id"]))
    if not is_active:
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (row["id"],))
    conn.commit()
    user = get_user_by_id(conn, int(row["id"]))
    assert user is not None
    return user


def delete_user(conn: sqlite3.Connection, username_or_id: str | int) -> bool:
    row = _resolve_user_row(conn, username_or_id)
    if not row:
        return False
    conn.execute("DELETE FROM users WHERE id = ?", (row["id"],))
    conn.commit()
    return True


def authenticate_web(conn: sqlite3.Connection, username: str, password: str) -> Optional[User]:
    """Authenticate a web login using PBKDF2-HMAC-SHA256."""
    row = conn.execute(
        "SELECT * FROM users WHERE username = ? COLLATE NOCASE",
        ((username or "").strip(),),
    ).fetchone()
    if not row or not row["is_active"]:
        return None
    if not verify_password(password, row["password_hash"]):
        return None
    now = time.time()
    conn.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (now, row["id"]))
    conn.commit()
    user = _row_to_user(row)
    user.last_login_at = now
    return user


def _hash_session_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_session(
    conn: sqlite3.Connection,
    user_id: int,
    user_agent: str = "",
    ttl_days: int = SESSION_TTL_DAYS,
) -> str:
    now = time.time()
    # Opportunistic cleanup of expired sessions
    conn.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
    raw_token = secrets.token_urlsafe(32)
    token_hash = _hash_session_token(raw_token)
    expires_at = now + max(1, ttl_days) * 86400.0
    conn.execute(
        "INSERT INTO sessions (token_hash, user_id, created_at, expires_at, user_agent) VALUES (?, ?, ?, ?, ?)",
        (token_hash, int(user_id), now, expires_at, (user_agent or "")[:200]),
    )
    conn.commit()
    return raw_token


def get_session_user(conn: sqlite3.Connection, raw_token: str) -> Optional[User]:
    if not raw_token:
        return None
    token_hash = _hash_session_token(raw_token)
    now = time.time()
    row = conn.execute(
        """
        SELECT u.*
        FROM sessions s
        JOIN users u ON u.id = s.user_id
        WHERE s.token_hash = ? AND s.expires_at > ? AND u.is_active = 1
        """,
        (token_hash, now),
    ).fetchone()
    return _row_to_user(row) if row else None


def delete_session(conn: sqlite3.Connection, raw_token: str) -> None:
    if not raw_token:
        return
    conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_hash_session_token(raw_token),))
    conn.commit()


def authenticate_subsonic(
    conn: sqlite3.Connection,
    db_path: str,
    params: Dict[str, List[str]],
) -> Tuple[Optional[User], int, str]:
    """Authenticate a Subsonic/OpenSubsonic API request (DSub compatible).

    Supports:
      - API >= 1.13 token auth: u=<user>&t=<md5(password + salt)>&s=<salt>
      - Legacy password auth:   u=<user>&p=enc:<hex> or u=<user>&p=<plain>

    Returns (User, 0, "") on success, or (None, subsonic_error_code, message).
    """
    username = (params.get("u", [""])[0] or "").strip()
    token = (params.get("t", [""])[0] or "").strip().lower()
    salt = params.get("s", [""])[0] or ""
    pw_param = params.get("p", [""])[0] or ""

    if not username or (not (token and salt) and not pw_param):
        return None, 10, "Paramètres d'authentification requis manquants (u et t/s ou p)."

    row = conn.execute("SELECT * FROM users WHERE username = ? COLLATE NOCASE", (username,)).fetchone()
    if not row or not row["is_active"]:
        return None, 40, "Nom d'utilisateur ou mot de passe incorrect."

    if token and salt:
        master_key = load_or_create_secret_key(db_path)
        plain = decrypt_subsonic_secret(row["subsonic_enc"] or "", master_key)
        if plain is None:
            return None, 40, "Nom d'utilisateur ou mot de passe incorrect."
        expected = hashlib.md5((plain + salt).encode("utf-8")).hexdigest().lower()
        if not hmac.compare_digest(token, expected):
            return None, 40, "Nom d'utilisateur ou mot de passe incorrect."
    else:
        candidate = pw_param
        if candidate.startswith("enc:"):
            try:
                candidate = bytes.fromhex(candidate[4:]).decode("utf-8")
            except Exception:
                return None, 40, "Nom d'utilisateur ou mot de passe incorrect."
        if not verify_password(candidate, row["password_hash"]):
            return None, 40, "Nom d'utilisateur ou mot de passe incorrect."

    now = time.time()
    # Update last_login_at at most once per minute to avoid write contention on heavy streaming
    prev_login = row["last_login_at"]
    if prev_login is None or (now - float(prev_login)) > 60.0:
        conn.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (now, row["id"]))
        conn.commit()
    user = _row_to_user(row)
    user.last_login_at = now
    return user, 0, ""
