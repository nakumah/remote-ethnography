import hashlib
import hmac
import ipaddress
import os
import secrets
import sqlite3
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from . import database

router = APIRouter()
SESSION_COOKIE = "research_session"
PASSWORD_ITERATIONS = 600_000
LOGIN_FAILURE_LIMIT = 5
LOGIN_WINDOW_SECONDS = 300
LOGIN_BLOCK_SECONDS = 60
_DUMMY_SALT = b"remote-ethnography-dummy-salt"
_DUMMY_HASH = hashlib.pbkdf2_hmac("sha256", b"not-a-real-password", _DUMMY_SALT, PASSWORD_ITERATIONS)


class Credentials(BaseModel):
    """Credentials accepted by account setup and sign-in."""
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=12, max_length=1024)


def _session_limits() -> tuple[int, int]:
    """Read and validate the session idle timeout and maximum age."""
    idle = int(os.environ.get("RESEARCH_ETHNOGRAPHY_IDLE_TIMEOUT_SECONDS", "600"))
    maximum = int(os.environ.get("RESEARCH_ETHNOGRAPHY_MAX_SESSION_AGE_SECONDS", "2592000"))
    if idle <= 0 or maximum <= 0:
        raise HTTPException(status_code=500, detail="Invalid session configuration")
    return idle, maximum


def _loopback_hostname(hostname: str | None) -> bool:
    """Check whether a hostname is one of the accepted loopback names."""
    return hostname is not None and hostname.lower().rstrip(".") in {
        "localhost",
        "127.0.0.1",
        "::1",
        "[::1]",
    }


def _allowed_origins() -> set[str]:
    """Combine default development origins with configured local origins."""
    origins = {
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    }
    configured = os.environ.get("RESEARCH_ETHNOGRAPHY_ALLOWED_ORIGINS", "")
    origins.update(origin.strip().rstrip("/") for origin in configured.split(",") if origin.strip())
    return origins


def validate_local_request(request: Request) -> None:
    """Enforce the local-client, host, and origin policy.

    The Host must identify an accepted loopback host and the client IP must be
    loopback. Writes require an Origin; when supplied, it must be a valid
    loopback HTTP(S) origin matching the request host or configured allowlist.

    :param request: Incoming Starlette request.
    :raises: HTTP 403 if a host, client, or origin check fails.
    """
    parsed_host = urlsplit("//" + request.headers.get("host", ""))
    if not _loopback_hostname(parsed_host.hostname):
        raise HTTPException(status_code=403, detail="Local access only")
    client_host = request.client.host if request.client else ""
    try:
        client_is_loopback = ipaddress.ip_address(client_host).is_loopback
    except ValueError:
        client_is_loopback = False
    if not client_is_loopback:
        raise HTTPException(status_code=403, detail="Local access only")
    origin = request.headers.get("origin")
    if request.method in {"POST", "PUT", "PATCH", "DELETE"} and not origin:
        raise HTTPException(status_code=403, detail="Origin required")
    if origin:
        parsed_origin = urlsplit(origin)
        same_origin = parsed_origin.netloc.lower() == request.headers["host"].lower()
        configured_origin = origin.rstrip("/") in _allowed_origins()
        if (
            parsed_origin.scheme not in {"http", "https"}
            or not _loopback_hostname(parsed_origin.hostname)
            or parsed_origin.username is not None
            or parsed_origin.password is not None
            or parsed_origin.path not in {"", "/"}
            or parsed_origin.query
            or parsed_origin.fragment
            or not (same_origin or configured_origin)
        ):
            raise HTTPException(status_code=403, detail="Origin not allowed")


def _hash_token(token: str) -> bytes:
    """Hash a session token before database lookup or storage."""
    return hashlib.sha256(token.encode("utf-8")).digest()


def _csrf_token(session_token: str) -> str:
    """Derive a session-bound CSRF token from the session secret."""
    return hmac.new(
        session_token.encode("utf-8"),
        b"remote-ethnography-session-csrf-v1",
        hashlib.sha256,
    ).hexdigest()


def _password_hash(password: str, salt: bytes) -> bytes:
    """Derive the stored password verifier using PBKDF2."""
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS)


def _new_session(conn: sqlite3.Connection) -> tuple[str, str]:
    """Insert a new hashed session and return its cookie and CSRF tokens."""
    token = secrets.token_urlsafe(32)
    csrf_token = _csrf_token(token)
    now = database.current_time()
    conn.execute(
        "INSERT INTO sessions (token_hash, created_at, last_activity) VALUES (?, ?, ?)",
        (_hash_token(token), now, now),
    )
    return token, csrf_token


def _set_cookie(response: Response, request: Request, token: str) -> None:
    """Set the session cookie with the configured age and security attributes."""
    _, maximum = _session_limits()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=maximum,
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
        path="/api",
    )


def _client_key(request: Request) -> bytes:
    """Hash the client address for login-attempt tracking."""
    client = request.client.host if request.client else "unknown"
    return hashlib.sha256(client.encode("utf-8")).digest()


def _login_is_blocked(conn: sqlite3.Connection, key: bytes, now: float) -> bool:
    """Check whether the client's login block has yet to expire."""
    row = conn.execute(
        "SELECT blocked_until FROM login_attempts WHERE client_key = ?", (key,)
    ).fetchone()
    return bool(row and row["blocked_until"] > now)


def _record_failure(conn: sqlite3.Connection, key: bytes, now: float) -> None:
    """Update the client's failure window and block time when necessary."""
    row = conn.execute(
        "SELECT failures, window_started FROM login_attempts WHERE client_key = ?", (key,)
    ).fetchone()
    if row is None or now - row["window_started"] >= LOGIN_WINDOW_SECONDS:
        failures, started = 1, now
    else:
        failures, started = row["failures"] + 1, row["window_started"]
    blocked = now + LOGIN_BLOCK_SECONDS if failures >= LOGIN_FAILURE_LIMIT else 0
    conn.execute(
        """INSERT INTO login_attempts (client_key, failures, window_started, blocked_until)
           VALUES (?, ?, ?, ?)
           ON CONFLICT(client_key) DO UPDATE SET failures=excluded.failures,
             window_started=excluded.window_started, blocked_until=excluded.blocked_until""",
        (key, failures, started, blocked),
    )


def _authenticated_user(request: Request) -> dict[str, str]:
    """Validate a local session, expire stale sessions, and update activity."""
    validate_local_request(request)
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    now = database.current_time()
    idle_limit, max_age = _session_limits()
    expired = False
    with database.connection() as conn:
        row = conn.execute(
            """SELECT s.token_hash, s.created_at, s.last_activity, r.username
               FROM sessions s CROSS JOIN researcher r WHERE s.token_hash = ? AND r.id = 1""",
            (_hash_token(token),),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=401, detail="Authentication required")
        if now - row["last_activity"] >= idle_limit or now - row["created_at"] >= max_age:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (row["token_hash"],))
            database.record_audit_event(
                conn, "session_expired", row["username"], "researcher", "1"
            )
            expired = True
        else:
            conn.execute(
                "UPDATE sessions SET last_activity = ? WHERE token_hash = ?",
                (now, row["token_hash"]),
            )
    if expired:
        raise HTTPException(status_code=401, detail="Session expired")
    return {"username": row["username"]}


def require_authenticated_user(request: Request) -> dict[str, str]:
    """Require a valid local researcher session for an API route.

    Validates local access and the session cookie, expires stale sessions, and
    updates the session's last activity. Returns a mapping containing
    ``username``; unauthenticated or expired sessions receive HTTP 401.
    """
    return _authenticated_user(request)


def require_csrf(
    request: Request,
    user: dict[str, str] = Depends(require_authenticated_user),
    csrf_header: str | None = Header(default=None, alias="X-CSRF-Token"),
) -> dict[str, str]:
    """Require a CSRF header matching the authenticated session cookie.

    FastAPI resolves ``user`` through :func:`require_authenticated_user`.
    Write clients must send the session-bound ``X-CSRF-Token`` returned by
    setup, login, or session retrieval. A missing or mismatched token results
    in HTTP 403. This dependency returns the authenticated user mapping.
    """
    token = request.cookies.get(SESSION_COOKIE)
    if not token or not csrf_header:
        raise HTTPException(status_code=403, detail="CSRF validation failed")
    if not hmac.compare_digest(_csrf_token(token), csrf_header):
        raise HTTPException(status_code=403, detail="CSRF validation failed")
    return user


@router.get("/status")
def auth_status(request: Request) -> dict[str, bool]:
    """Report whether the local researcher account still needs setup."""
    validate_local_request(request)
    with database.connection() as conn:
        required = conn.execute("SELECT 1 FROM researcher WHERE id = 1").fetchone() is None
    return {"setup_required": required}


@router.post("/setup", status_code=201)
def setup(credentials: Credentials, request: Request, response: Response) -> dict[str, object]:
    """Create the sole researcher account and start its initial session.

    The username is trimmed and the password must meet the model's length
    constraints. Returns the user and CSRF token and sets the session cookie.
    Repeated setup returns HTTP 409; this is not a password reset.
    """
    validate_local_request(request)
    username = credentials.username.strip()
    if not username:
        raise HTTPException(status_code=422, detail="Invalid credentials")
    salt = secrets.token_bytes(16)
    password_hash = _password_hash(credentials.password, salt)
    token = csrf_token = ""
    try:
        with database.connection() as conn:
            if conn.execute("SELECT 1 FROM researcher WHERE id = 1").fetchone():
                raise HTTPException(status_code=409, detail="Setup already completed")
            conn.execute(
                "INSERT INTO researcher (id, username, password_salt, password_hash, created_at) VALUES (1, ?, ?, ?, ?)",
                (username, salt, password_hash, database.current_timestamp()),
            )
            database.record_audit_event(
                conn, "account_setup", username, "researcher", "1"
            )
            token, csrf_token = _new_session(conn)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Setup already completed") from exc
    _set_cookie(response, request, token)
    return {"authenticated": True, "user": {"username": username}, "csrf_token": csrf_token}


@router.post("/login")
def login(credentials: Credentials, request: Request, response: Response) -> dict[str, object]:
    """Verify credentials with rate limiting and replace existing sessions.

    A successful login invalidates existing sessions and returns a fresh
    session cookie and CSRF token. Invalid credentials receive HTTP 401;
    temporarily blocked clients receive HTTP 429.
    """
    validate_local_request(request)
    key = _client_key(request)
    now = database.current_time()
    username = credentials.username.strip()
    login_error: int | None = None
    token = csrf_token = ""
    with database.connection() as conn:
        if _login_is_blocked(conn, key, now):
            login_error = 429
            database.record_audit_event(conn, "login_rate_limited")
            row = None
        else:
            row = conn.execute(
                "SELECT username, password_salt, password_hash FROM researcher WHERE id = 1"
            ).fetchone()
            candidate = _password_hash(credentials.password, row["password_salt"] if row else _DUMMY_SALT)
            password_matches = hmac.compare_digest(
                candidate, row["password_hash"] if row else _DUMMY_HASH
            )
            valid = row is not None and row["username"] == username and password_matches
            if not valid:
                _record_failure(conn, key, now)
                database.record_audit_event(conn, "login_failed")
                login_error = 401
            else:
                conn.execute("DELETE FROM sessions")
                conn.execute("DELETE FROM login_attempts WHERE client_key = ?", (key,))
                database.record_audit_event(
                    conn, "login_succeeded", row["username"], "researcher", "1"
                )
                token, csrf_token = _new_session(conn)
    if login_error == 429:
        raise HTTPException(status_code=429, detail="Too many login attempts")
    if login_error:
        raise HTTPException(status_code=login_error, detail="Invalid username or password")
    _set_cookie(response, request, token)
    return {"authenticated": True, "user": {"username": row["username"]}, "csrf_token": csrf_token}


@router.get("/session")
def session(request: Request, user: dict[str, str] = Depends(require_authenticated_user)) -> dict[str, object]:
    """Return the authenticated user and the current session's CSRF token."""
    token = request.cookies[SESSION_COOKIE]
    return {"authenticated": True, "user": user, "csrf_token": _csrf_token(token)}


@router.post("/logout", status_code=204)
def logout(
    request: Request,
    response: Response,
    user: dict[str, str] = Depends(require_csrf),
) -> None:
    """Delete the current session and expire its cookie."""
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        with database.connection() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_hash_token(token),))
            database.record_audit_event(
                conn, "logout", user["username"], "researcher", "1"
            )
    response.delete_cookie(
        SESSION_COOKIE,
        path="/api",
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
    )
