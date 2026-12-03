"""Small, read-only public API verification used after dev activation."""

from __future__ import annotations

import argparse
import json
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


def run_smoke(origin: str, opener=None) -> dict:
    parsed = urllib.parse.urlsplit(origin)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.path
        or parsed.query
        or parsed.fragment
        or parsed.username
        or parsed.password
    ):
        raise ValueError("smoke origin must be an HTTPS origin without a path")
    opener = opener or urllib.request.build_opener(
        NoRedirect, urllib.request.HTTPSHandler(context=ssl.create_default_context())
    )
    checks = (
        ("GET /api/health", "/api/health", 200),
        ("GET /.well-known/openid-configuration", "/.well-known/openid-configuration", 200),
        ("GET /api/auth/jwks", "/api/auth/jwks", 200),
        ("GET /api/products", "/api/products", 200),
        ("GET /api/admin/products without credentials", "/api/admin/products", 401),
    )
    results = []
    for label, path, expected in checks:
        request = urllib.request.Request(
            origin + path,
            method="GET",
            headers={"Accept": "application/json"},
        )
        try:
            response = opener.open(request, timeout=15)
            status = response.status
            body = response.read()
        except urllib.error.HTTPError as error:
            status = error.code
            body = error.read()
            error.close()
        except Exception as error:
            raise RuntimeError(f"smoke transport failed for {label}") from error
        if status != expected:
            raise RuntimeError(f"smoke status mismatch for {label}: {status}")
        result = {"check": label, "status": status, "body_bytes": len(body)}
        if path == "/api/health":
            payload = json.loads(body)
            if payload.get("status") != "ok":
                raise RuntimeError("health payload is not healthy")
        elif path == "/.well-known/openid-configuration":
            payload = json.loads(body)
            if (
                payload.get("issuer") != origin
                or payload.get("jwks_uri") != origin + "/api/auth/jwks"
            ):
                raise RuntimeError("OIDC discovery does not match the active API origin")
        elif path == "/api/auth/jwks":
            payload = json.loads(body)
            if not isinstance(payload.get("keys"), list) or not payload["keys"]:
                raise RuntimeError("JWKS has no keys")
            result["jwks_key_count"] = len(payload["keys"])
        elif path == "/api/products":
            json.loads(body)
        else:
            result["outcome"] = "expected_unauthenticated_rejection"
        results.append(result)
    return {
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "origin": origin,
        "requests_sent": len(results),
        "authorization_header_on_protected_probe": False,
        "all_passed": True,
        "results": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--origin", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = run_smoke(args.origin)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as error:
        print(f"release smoke verification failed: {error}", file=sys.stderr)
        return 1
    print("All bounded read-only dev release smoke checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
