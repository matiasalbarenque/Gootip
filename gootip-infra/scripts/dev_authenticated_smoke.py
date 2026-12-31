"""Bounded dev acceptance: Auth login, JWT-protected draft product, and revoke."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import secrets
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import UTC, datetime
from pathlib import Path

from dev_release_smoke import NoRedirect


class SmokeError(ValueError):
    pass


class Client:
    def __init__(self, origin: str, frontend: str):
        for value, schemes in ((origin, {"https"}), (frontend, {"http", "https"})):
            parsed = urllib.parse.urlsplit(value)
            if (
                parsed.scheme not in schemes
                or not parsed.hostname
                or parsed.path
                or parsed.query
                or parsed.fragment
                or parsed.username
                or parsed.password
                or "\n" in value
                or "\r" in value
            ):
                raise SmokeError("smoke origins must be plain trusted origins")
        self.origin = origin
        self.frontend = frontend
        self.opener = urllib.request.build_opener(
            NoRedirect,
            urllib.request.HTTPSHandler(context=ssl.create_default_context()),
        )

    def request(
        self, method, path, expected, body=None, token=None, *, oauth_basic=None
    ):
        headers = {"Accept": "application/json", "Origin": self.frontend}
        if expected == 302:
            headers["Accept"] = "text/html"
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body).encode()
        if token:
            headers["Authorization"] = "Bearer " + token
        if oauth_basic:
            headers["Authorization"] = "Basic " + oauth_basic
            headers["Content-Type"] = "application/x-www-form-urlencoded"
            data = urllib.parse.urlencode(body).encode()
        request = urllib.request.Request(
            self.origin + path,
            method=method,
            headers=headers,
            data=data,
        )
        try:
            with self.opener.open(request, timeout=15) as response:
                status, payload, response_headers = (
                    response.status, response.read(), response.headers
                )
        except urllib.error.HTTPError as error:
            status, payload, response_headers = (
                error.code, error.read(), error.headers
            )
            error.close()
        except OSError as error:
            raise SmokeError(
                f"{method} API request transport failed; not retried"
            ) from error
        if status != expected:
            raise SmokeError(
                f"{method} API request returned HTTP {status}, expected {expected}"
            )
        if status >= 400:
            return {}
        if status == 302:
            return {"url": response_headers.get("Location")}
        try:
            result = json.loads(payload)
        except json.JSONDecodeError as error:
            raise SmokeError("API returned invalid JSON; response withheld") from error
        if path == "/api/auth/sign-in/email" and isinstance(result, dict):
            result["session_token"] = response_headers.get("set-auth-token")
        return result


def save_session(path: Path, session: dict) -> None:
    with open(
        path, "w", opener=lambda name, flags: os.open(name, flags, 0o600)
    ) as destination:
        os.chmod(path, 0o600)
        json.dump(session, destination)


def redirect_query(url: str, expected: str) -> str:
    parsed = urllib.parse.urlsplit(url or "")
    if parsed._replace(query="").geturl() != expected or parsed.fragment:
        raise SmokeError("OAuth redirect did not match the expected endpoint")
    return parsed.query


def authenticate(
    client: Client, email: str, password: str, session_file: Path,
    *, client_id: str, client_secret: str, resource: str,
) -> None:
    if not email or not password:
        raise SmokeError(
            "DEV_SMOKE_EMAIL and DEV_SMOKE_PASSWORD are required before apply"
        )
    if not client_id or not client_secret or resource != "urn:gootip:core:dev":
        raise SmokeError("Dev storefront OAuth credentials and resource are required")
    callback = client.frontend + "/api/auth/callback"
    verifier = secrets.token_urlsafe(32)
    state = secrets.token_urlsafe(32)
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()
    ).decode().rstrip("=")
    query = urllib.parse.urlencode({
        "client_id": client_id,
        "redirect_uri": callback,
        "resource": resource,
        "response_type": "code",
        "scope": "openid",
        "nonce": secrets.token_urlsafe(32),
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    })
    start = client.request("GET", "/api/auth/oauth2/authorize?" + query, 302)
    login_query = redirect_query(start.get("url"), client.frontend + "/login")
    if not login_query:
        raise SmokeError("OAuth login redirect did not carry an authorization request")
    response = client.request(
        "POST", "/api/auth/sign-in/email", 200,
        {"email": email, "password": password, "oauth_query": login_query},
    )
    session_token = response.get("session_token") or response.get("token")
    if not isinstance(session_token, str) or not session_token:
        raise SmokeError("Auth did not issue a session token")
    session = {
        "origin": client.origin,
        "frontend": client.frontend,
        "session_token": session_token,
    }
    save_session(session_file, session)
    session_state = client.request("GET", "/api/auth/get-session", 200, token=session_token)
    if not isinstance(session_state, dict) or not {"editor", "admin"}.intersection(
        str((session_state.get("user") or {}).get("role", "")).split(",")
    ):
        raise SmokeError("the smoke account requires editor or admin role")
    redirect = urllib.parse.parse_qs(redirect_query(response.get("url"), callback))
    codes = redirect.get("code", [])
    if redirect.get("state") != [state] or len(codes) != 1 or "error" in redirect:
        raise SmokeError("OAuth callback state or code was invalid")
    basic = base64.b64encode(
        ":".join(urllib.parse.quote_plus(value) for value in (client_id, client_secret)).encode()
    ).decode()
    response = client.request(
        "POST", "/api/auth/oauth2/token", 200,
        {"grant_type": "authorization_code", "code": codes[0],
         "redirect_uri": callback, "code_verifier": verifier},
        oauth_basic=basic,
    )
    jwt = response.get("access_token")
    if not isinstance(jwt, str) or len(jwt.split(".")) != 3:
        raise SmokeError("Auth did not issue the expected JWT")
    save_session(session_file, {**session, "jwt": jwt})


def revoke(client: Client, session: dict, session_file: Path) -> None:
    client.request("POST", "/api/auth/sign-out", 200, {}, session["session_token"])
    session_file.unlink(missing_ok=True)


def exercise(client: Client, session: dict) -> dict:
    token = session["jwt"]
    categories = client.request("GET", "/api/categories?limit=1", 200).get("data", [])
    if not categories:
        raise SmokeError(
            "smoke needs an existing catalog category; no category was created"
        )
    category = str(uuid.UUID(categories[0]["id"]))
    client.request("POST", "/api/admin/products", 401, {})
    sku = "SPEC11-SMOKE-" + uuid.uuid4().hex[:16].upper()
    product = client.request(
        "POST",
        "/api/admin/products",
        201,
        {
            "sku": sku,
            "name": "SPEC 11 disposable smoke",
            "categoryId": category,
            "priceUsd": "1.00",
            "stock": 0,
        },
        token,
    )
    product_id = str(uuid.UUID(product["id"]))
    try:
        if product.get("status") != "draft":
            raise SmokeError("smoke product was not created as a private draft")
        found = client.request(
            "GET", "/api/admin/products/" + product_id, 200, token=token
        )
        if found.get("sku") != sku or found.get("status") != "draft":
            raise SmokeError("protected Core read did not match the disposable draft")
    finally:
        archived = client.request(
            "PATCH",
            "/api/admin/products/" + product_id,
            200,
            {"status": "archived"},
            token,
        )
        if archived.get("status") != "archived":
            raise SmokeError("disposable product archival was not verified")
    return {
        "origin": client.origin,
        "checked_at_utc": datetime.now(UTC).isoformat(),
        "all_passed": True,
        "auth_database_verified": True,
        "authorized_core_write_verified": True,
        "disposable_product_archived": True,
        "unauthorized_write_denied": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("authenticate", "exercise", "cleanup"))
    parser.add_argument("--session-file", type=Path, required=True)
    parser.add_argument("--origin")
    parser.add_argument("--frontend-origin")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        if args.mode == "authenticate":
            authenticate(
                Client(args.origin, args.frontend_origin),
                os.environ.get("DEV_SMOKE_EMAIL", ""),
                os.environ.get("DEV_SMOKE_PASSWORD", ""),
                args.session_file,
                client_id=os.environ.get("DEV_SMOKE_OAUTH_CLIENT_ID", ""),
                client_secret=os.environ.get("DEV_SMOKE_OAUTH_CLIENT_SECRET", ""),
                resource=os.environ.get("DEV_SMOKE_OAUTH_RESOURCE", ""),
            )
            print(
                "Database-backed Auth login and JWT issuance verified; session kept only in a private runner file."
            )
        elif args.session_file.exists():
            session = json.loads(args.session_file.read_text())
            client = Client(session["origin"], session["frontend"])
            if args.mode == "exercise":
                if args.output is None:
                    raise SmokeError("a sanitized smoke output path is required")
                result = exercise(client, session)
                revoke(client, session, args.session_file)
                args.output.write_text(
                    json.dumps({**result, "session_revoked": True}, indent=2) + "\n"
                )
                print(
                    "Authenticated Core create/read/archive and anonymous-write denial verified; session revoked."
                )
            else:
                revoke(client, session, args.session_file)
                print("Smoke session revoked.")
        elif args.mode != "cleanup":
            raise SmokeError("private smoke session is unavailable")
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(
            f"Authenticated smoke failed: {error}"
            if isinstance(error, SmokeError)
            else "Authenticated smoke failed; private details withheld.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
