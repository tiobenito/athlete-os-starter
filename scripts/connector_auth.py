"""Shared, explicit OAuth consent and private token storage for Athlete OS.

No browser is opened by a scheduled sync. Credentials go only to fixed HTTPS
provider endpoints; provider error bodies, token values, and callback query
strings are not logged. Token files are private, atomically rotated and locked
on macOS/Linux. Use a fresh consent flow for each athlete's own app.
"""
from __future__ import annotations

import base64
import contextlib
import datetime as dt
import fcntl
import hashlib
import hmac
import http.server
import json
import math
import os
import secrets
import stat
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

from common import ConfigError

USER_AGENT = "AthleteOS/0.3 (personal training data)"
MAX_BYTES = 10 * 1024 * 1024


class ConnectorError(RuntimeError):
    """Sanitized connector error; safe to show in logs."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Do not forward authorization headers to another location."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request(req: urllib.request.Request, *, name: str, raw: bool = False):
    if urllib.parse.urlsplit(req.full_url).scheme != "https":
        raise ConnectorError(f"{name}: refusing a non-HTTPS provider request.")
    req.add_header("User-Agent", USER_AGENT)
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=30) as response:
            body = response.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise ConnectorError(f"{name}: provider response exceeds size limit.")
        if raw:
            return body.decode("utf-8").strip()
        return json.loads(body) if body else None
    except urllib.error.HTTPError as error:
        failure = ConnectorError(f"{name}: provider returned HTTP {error.code}; no data accepted.")
        failure.http_status = error.code
        raise failure from None
    except (OSError, ValueError) as error:
        raise ConnectorError(f"{name}: request failed ({type(error).__name__}).") from None


def get_json(url: str, access_token: str, *, name: str):
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {access_token}", "Accept": "application/json"
    })
    return request(req, name=name)


def athlete_today(config) -> dt.date:
    try:
        return dt.datetime.now(ZoneInfo(config.timezone)).date()
    except Exception:
        raise ConfigError("Set athlete.timezone to a valid IANA timezone.") from None


def parse_observation_day(value):
    if not isinstance(value, str):
        return None
    try:
        return dt.date.fromisoformat(value).isoformat()
    except ValueError:
        return None


def validate_redirect(redirect_uri: str):
    parsed = urllib.parse.urlsplit(redirect_uri)
    if (
        parsed.scheme != "http" or parsed.hostname not in {"localhost", "127.0.0.1"}
        or parsed.username is not None or parsed.password is not None
        or parsed.query or parsed.fragment or not parsed.path or parsed.path == "/"
        or parsed.port is None or not 1024 <= parsed.port <= 65535
    ):
        raise ConfigError("OAuth redirect must be an explicit http://localhost:<port>/<callback> loopback URL.")
    return parsed


def callback_result(target, expected_path, expected_state):
    """Validate callback path/state; reject duplicated or ambiguous parameters."""
    parsed = urllib.parse.urlsplit(target)
    if parsed.path != expected_path:
        return None
    params = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
    states = params.get("state", [])
    if len(states) != 1 or not hmac.compare_digest(states[0], expected_state):
        return None
    codes = params.get("code", [])
    errors = params.get("error", [])
    if len(errors) == 1 and not codes:
        return ("error", None)
    if len(codes) == 1 and codes[0] and not errors:
        return ("code", codes[0])
    return None


def consent_code(name, auth_url, client_id, redirect_uri, scopes, *, pkce=False,
                 state_length=None, timeout_seconds=300):
    parsed = validate_redirect(redirect_uri)
    state = secrets.token_urlsafe(32)
    if state_length:
        state = "".join(secrets.choice("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789") for _ in range(state_length))
    verifier = secrets.token_urlsafe(64) if pkce else None
    params = {
        "response_type": "code", "client_id": client_id,
        "redirect_uri": redirect_uri, "scope": scopes, "state": state,
    }
    if verifier:
        params["code_challenge"] = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        params["code_challenge_method"] = "S256"
    result = None

    class Callback(http.server.BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(3)

        def do_GET(self):
            nonlocal result
            parsed_callback = callback_result(self.path, parsed.path, state)
            if parsed_callback is not None:
                result = parsed_callback
                status = 200
                body = b"Authorization received. Return to Athlete OS to finish."
            else:
                status = 400
                body = b"Invalid callback. Continue authorization in the original browser tab."
            self.send_response(status)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, _format, *_args):
            pass

    # Start the loopback server before displaying the URL to the user.
    with http.server.HTTPServer(("127.0.0.1", parsed.port), Callback) as server:
        server.timeout = 1.0
        print(f"Open this {name} authorization URL yourself in your local browser:")
        print(f"{auth_url}?{urllib.parse.urlencode(params)}", flush=True)
        deadline = time.monotonic() + timeout_seconds
        while result is None and time.monotonic() < deadline:
            server.handle_request()
    if not result or result[0] != "code":
        raise ConnectorError(f"{name}: authorization denied or timed out; no tokens changed.")
    return result[1], verifier


def token_payload(response, name):
    if not isinstance(response, dict):
        raise ConnectorError(f"{name}: unexpected token response.")
    access, refresh = response.get("access_token"), response.get("refresh_token")
    expiry = response.get("expires_in")
    if (not isinstance(access, str) or not access.strip()
        or not isinstance(refresh, str) or not refresh.strip()
        or isinstance(expiry, bool) or not isinstance(expiry, (int, float))
        or not math.isfinite(expiry) or expiry <= 0
        or str(response.get("token_type", "bearer")).lower() != "bearer"):
        raise ConnectorError(f"{name}: token response lacks usable access, rotating refresh, or expiry fields.")
    return {"access_token": access, "refresh_token": refresh, "expires_at": time.time() + expiry}


@contextlib.contextmanager
def token_lock(path: Path):
    """Prevent concurrent refreshes of a single-use refresh token."""
    lock_path = path.with_name(path.name + ".lock")
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        check_private_fd(fd)
        # Refuse concurrent use instead of blocking on a consent flow.
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ConnectorError("Another sync/authorization holds this connector's token lock; try again later.") from None
        yield
    finally:
        os.close(fd)


def check_private_fd(fd):
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ConnectorError("Credential file is not private; require a regular owner-only (chmod 600) file.")


def load_token(path: Path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    try:
        check_private_fd(fd)
        with os.fdopen(fd, "r", encoding="utf-8", closefd=False) as source:
            data = json.load(source)
    except (ValueError, OSError):
        raise ConnectorError("Credential file is unreadable. Re-authorize explicitly.") from None
    finally:
        os.close(fd)
    return data if isinstance(data, dict) else None


def save_token(path: Path, token: dict):
    # Existing symlinks are never followed; reject before replacing.
    if path.is_symlink():
        raise ConnectorError("Refusing to write a symlinked token file.")
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as target:
            fd = None
            json.dump(token, target)
            target.flush()
            os.fsync(target.fileno())
        os.replace(tmp, path)
    finally:
        if fd is not None:
            os.close(fd)
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass


class OAuthClient:
    def __init__(self, *, name, client_id, client_secret, auth_url, token_url,
                 redirect_uri, scopes, path, pkce=False, state_length=None, refresh_scope=None):
        if not client_id or not client_secret:
            raise ConfigError(f"{name}: client ID or secret missing; set the configured local .env variables.")
        validate_redirect(redirect_uri)
        self.name, self.client_id, self.client_secret = name, client_id, client_secret
        self.auth_url, self.token_url, self.redirect_uri = auth_url, token_url, redirect_uri
        self.scopes, self.path, self.pkce = scopes, path, pkce
        self.state_length, self.refresh_scope = state_length, refresh_scope
        self.fingerprint = hashlib.sha256(f"{name}\0{client_id}".encode()).hexdigest()

    def _exchange(self, params):
        data = urllib.parse.urlencode({
            **params, "client_id": self.client_id, "client_secret": self.client_secret,
        }).encode()
        req = urllib.request.Request(self.token_url, data=data, method="POST",
                                     headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"})
        result = token_payload(request(req, name=self.name), self.name)
        result["client_fingerprint"] = self.fingerprint
        return result

    def authorize(self):
        with token_lock(self.path):
            code, verifier = consent_code(
                self.name, self.auth_url, self.client_id, self.redirect_uri, self.scopes,
                pkce=self.pkce, state_length=self.state_length,
            )
            data = {"grant_type": "authorization_code", "code": code, "redirect_uri": self.redirect_uri}
            if verifier:
                data["code_verifier"] = verifier
            token = self._exchange(data)
            save_token(self.path, token)
            return token["access_token"]

    def access_token(self):
        with token_lock(self.path):
            token = load_token(self.path)
            if (not token or token.get("client_fingerprint") != self.fingerprint
                or not isinstance(token.get("refresh_token"), str)
                or not isinstance(token.get("expires_at"), (int, float))):
                raise ConnectorError(f"{self.name}: no current OAuth consent for this app. Run --authorize manually.")
            if token["expires_at"] > time.time() + 60 and isinstance(token.get("access_token"), str):
                return token["access_token"]
            params = {"grant_type": "refresh_token", "refresh_token": token["refresh_token"]}
            if self.refresh_scope:
                params["scope"] = self.refresh_scope
            # A failed refresh stops. Never prompt for consent inside a scheduled job.
            token = self._exchange(params)
            save_token(self.path, token)
            return token["access_token"]
