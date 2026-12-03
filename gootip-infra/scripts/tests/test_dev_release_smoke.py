from __future__ import annotations

import io
import sys
import unittest
import urllib.error

SCRIPTS = __import__("pathlib").Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import dev_release_smoke as smoke

ORIGIN = "https://example.execute-api.us-east-2.amazonaws.com"


class FakeResponse(io.BytesIO):
    def __init__(self, status, body):
        super().__init__(body)
        self.status = status


class FakeOpener:
    def __init__(self, *, unauthorized_status=401, bad_health=False):
        self.unauthorized_status = unauthorized_status
        self.bad_health = bad_health
        self.requests = []

    def open(self, request, timeout):
        self.requests.append(request)
        path = request.full_url.removeprefix(ORIGIN)
        if path == "/api/admin/products":
            raise urllib.error.HTTPError(
                request.full_url, self.unauthorized_status, "unauthorized", {}, None
            )
        bodies = {
            "/api/health": b'{"status":"down"}' if self.bad_health else b'{"status":"ok"}',
            "/.well-known/openid-configuration": (
                f'{{"issuer":"{ORIGIN}","jwks_uri":"{ORIGIN}/api/auth/jwks"}}'.encode()
            ),
            "/api/auth/jwks": b'{"keys":[{"kty":"EC"}]}',
            "/api/products": b"[]",
        }
        return FakeResponse(200, bodies[path])


class DevReleaseSmokeTests(unittest.TestCase):
    def test_runs_five_read_only_requests_and_sends_no_credentials(self):
        opener = FakeOpener()
        result = smoke.run_smoke(ORIGIN, opener)

        self.assertTrue(result["all_passed"])
        self.assertEqual(result["requests_sent"], 5)
        self.assertFalse(result["authorization_header_on_protected_probe"])
        self.assertTrue(
            all(request.get_header("Authorization") is None for request in opener.requests)
        )

    def test_unhealthy_endpoint_or_wrong_protected_status_fails(self):
        with self.assertRaisesRegex(RuntimeError, "health payload"):
            smoke.run_smoke(ORIGIN, FakeOpener(bad_health=True))
        with self.assertRaisesRegex(RuntimeError, "status mismatch"):
            smoke.run_smoke(ORIGIN, FakeOpener(unauthorized_status=200))

    def test_rejects_non_origin_url(self):
        with self.assertRaisesRegex(ValueError, "HTTPS origin"):
            smoke.run_smoke(ORIGIN + "/api")


if __name__ == "__main__":
    unittest.main()
