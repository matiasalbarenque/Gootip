from __future__ import annotations

import json
import base64
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import dev_authenticated_smoke as smoke


class AuthenticatedSmokeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.session = Path(self.temp.name) / "session.json"
        self.client = Mock(origin="https://api.example", frontend="https://app.example")
        self.oauth = {
            "client_id": "fixture-client",
            "client_secret": "fixture:secret",
            "resource": "urn:gootip:core:dev",
        }

    def test_auth_uses_private_session_and_revokes_it(self):
        def respond(method, path, expected, body=None, token=None, **kwargs):
            if path.startswith("/api/auth/oauth2/authorize?"):
                self.query = parse_qs(urlsplit(path).query)
                self.assertEqual(self.query["resource"], [self.oauth["resource"]])
                self.assertEqual(self.query["code_challenge_method"], ["S256"])
                return {"url": "https://app.example/login?signed=query"}
            if path == "/api/auth/sign-in/email":
                self.assertEqual(body["oauth_query"], "signed=query")
                return {
                    "session_token": "private-session",
                    "url": "https://app.example/api/auth/callback?code=fixture&state="
                    + self.query["state"][0],
                }
            if path == "/api/auth/get-session":
                self.assertEqual(token, "private-session")
                return {"user": {"role": "editor"}}
            if path == "/api/auth/oauth2/token":
                self.assertEqual(body["code"], "fixture")
                digest = hashlib.sha256(body["code_verifier"].encode()).digest()
                self.assertEqual(
                    self.query["code_challenge"],
                    [base64.urlsafe_b64encode(digest).decode().rstrip("=")],
                )
                self.assertEqual(
                    base64.b64decode(kwargs["oauth_basic"]).decode(),
                    "fixture-client:fixture%3Asecret",
                )
                return {"access_token": "private.jwt.token"}
            self.assertEqual((path, token), ("/api/auth/sign-out", "private-session"))
            return {"success": True}

        self.client.request.side_effect = respond
        smoke.authenticate(
            self.client, "private-email", "private-password", self.session, **self.oauth
        )
        self.assertEqual(self.session.stat().st_mode & 0o777, 0o600)
        session = json.loads(self.session.read_text())
        self.assertEqual(session["jwt"], "private.jwt.token")
        smoke.revoke(self.client, session, self.session)
        self.assertFalse(self.session.exists())
        self.assertEqual(self.client.request.call_count, 5)

    def test_missing_credentials_make_no_requests(self):
        with self.assertRaisesRegex(smoke.SmokeError, "required before apply"):
            smoke.authenticate(self.client, "", "", self.session, **self.oauth)
        self.client.request.assert_not_called()

    def test_non_editor_stops_before_jwt_but_preserves_session_for_cleanup(self):
        self.client.request.side_effect = [
            {"url": "https://app.example/login?signed=query"},
            {"session_token": "private"},
            {"user": {"role": "user"}},
        ]
        with self.assertRaisesRegex(smoke.SmokeError, "editor or admin"):
            smoke.authenticate(self.client, "email", "password", self.session, **self.oauth)
        self.assertTrue(self.session.exists())
        self.assertEqual(self.client.request.call_count, 3)

    def test_wrong_callback_state_keeps_session_for_cleanup_without_exchanging_code(self):
        self.client.request.side_effect = [
            {"url": "https://app.example/login?signed=query"},
            {
                "session_token": "private",
                "url": "https://app.example/api/auth/callback?code=fixture&state=wrong",
            },
            {"user": {"role": "editor"}},
        ]
        with self.assertRaisesRegex(smoke.SmokeError, "callback state"):
            smoke.authenticate(self.client, "email", "password", self.session, **self.oauth)
        self.assertTrue(self.session.exists())
        self.assertEqual(self.client.request.call_count, 3)

    def exercise(self, *, fail_read=False):
        self.product_id = "10000000-0000-4000-8000-000000000001"
        self.calls = []

        def respond(method, path, expected, body=None, token=None):
            self.calls.append((method, path, body, token))
            if path.startswith("/api/categories"):
                return {"data": [{"id": "20000000-0000-4000-8000-000000000001"}]}
            if token is None:
                self.assertEqual(expected, 401)
                return {}
            if method == "POST":
                self.created = {**body, "id": self.product_id, "status": "draft"}
                return self.created
            if method == "GET":
                if fail_read:
                    raise smoke.SmokeError("read failed")
                return self.created
            if method == "PATCH":
                return {"id": self.product_id, "status": "archived"}
            raise AssertionError("unexpected request")

        self.client.request.side_effect = respond
        return smoke.exercise(self.client, {"jwt": "private-jwt"})

    def test_bounded_product_smoke_archives_only_its_draft_and_reports_no_private_data(
        self,
    ):
        report = self.exercise()
        self.assertTrue(report["unauthorized_write_denied"])
        self.assertTrue(report["disposable_product_archived"])
        self.assertEqual(len(self.calls), 5)
        self.assertEqual(
            self.calls[-1],
            (
                "PATCH",
                "/api/admin/products/" + self.product_id,
                {"status": "archived"},
                "private-jwt",
            ),
        )
        self.assertNotIn("private-jwt", json.dumps(report))
        self.assertNotIn(self.product_id, json.dumps(report))
        self.assertEqual(self.created["stock"], 0)

    def test_failed_read_archives_draft_and_is_not_retried(self):
        with self.assertRaisesRegex(smoke.SmokeError, "read failed"):
            self.exercise(fail_read=True)
        self.assertEqual(self.calls[-1][0], "PATCH")
        self.assertEqual(len(self.calls), 5)

    def test_rejects_untrusted_origins_before_sending_credentials(self):
        for origin in (
            "http://api.example",
            "https://api.example/path",
            "https://user:pass@api.example",
            "https://api.example\n",
        ):
            with self.subTest(origin=origin), self.assertRaises(smoke.SmokeError):
                smoke.Client(origin, "https://app.example")


if __name__ == "__main__":
    unittest.main()
