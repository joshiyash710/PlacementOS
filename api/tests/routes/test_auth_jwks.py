"""Auth verification for Supabase's new ASYMMETRIC JWT signing keys (ES256).

Projects on the new API-key system (``sb_publishable_…`` / ``sb_secret_…``) sign
user access tokens with a P-256 ECC key (ES256), NOT the legacy HS256 shared
secret.  ``get_current_user`` must verify those via the project's JWKS public
keys — the legacy ``SUPABASE_JWT_SECRET`` cannot.

These tests generate a throwaway EC P-256 keypair, sign ES256 tokens, and stub
the JWKS resolver so no network is touched (mirrors how the HS256 tests inject a
secret).  Verified: a good token resolves ``sub``; a token signed by a different
key is rejected; ES256 is used even when a (legacy) HS256 secret is also set.
"""

from __future__ import annotations

import os
import unittest
from unittest import mock

import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from api.deps import get_current_user
from api.main import create_app


def _app_with_protected_route() -> FastAPI:
    app = create_app()

    @app.get("/_test/me")
    def _me(user_id: str = Depends(get_current_user)) -> dict:
        return {"user_id": user_id}

    return app


def _es256_keypair() -> tuple[ec.EllipticCurvePrivateKey, ec.EllipticCurvePublicKey]:
    priv = ec.generate_private_key(ec.SECP256R1())
    return priv, priv.public_key()


def _sign_es256(private_key: ec.EllipticCurvePrivateKey, **claims: object) -> str:
    payload = {"aud": "authenticated", **claims}
    return jwt.encode(payload, private_key, algorithm="ES256")


class _FakeSigningKey:
    def __init__(self, key: object) -> None:
        self.key = key


class TestEs256JwksVerification(unittest.TestCase):
    def setUp(self) -> None:
        self._orig_env = os.environ.copy()
        os.environ["SUPABASE_URL"] = "https://proj.supabase.co"

    def tearDown(self) -> None:
        os.environ.clear()
        os.environ.update(self._orig_env)

    def test_valid_es256_token_resolves_sub(self) -> None:
        priv, pub = _es256_keypair()
        token = _sign_es256(priv, sub="es256-user")

        with mock.patch(
            "api.deps._jwks_client",
            return_value=mock.Mock(get_signing_key_from_jwt=lambda _t: _FakeSigningKey(pub)),
        ):
            app = _app_with_protected_route()
            resp = TestClient(app).get("/_test/me", headers={"Authorization": f"Bearer {token}"})

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["user_id"], "es256-user")

    def test_es256_used_even_when_hs256_secret_is_set(self) -> None:
        # The routing must key off the token's alg header, not the presence of a
        # legacy secret — otherwise an ES256 project 401s on every request.
        os.environ["SUPABASE_JWT_SECRET"] = "a-legacy-hs256-secret"
        priv, pub = _es256_keypair()
        token = _sign_es256(priv, sub="es256-user-2")

        with mock.patch(
            "api.deps._jwks_client",
            return_value=mock.Mock(get_signing_key_from_jwt=lambda _t: _FakeSigningKey(pub)),
        ):
            app = _app_with_protected_route()
            resp = TestClient(app).get("/_test/me", headers={"Authorization": f"Bearer {token}"})

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["user_id"], "es256-user-2")

    def test_es256_token_signed_by_other_key_is_rejected(self) -> None:
        signer_priv, _ = _es256_keypair()
        _, other_pub = _es256_keypair()  # JWKS returns the WRONG public key
        token = _sign_es256(signer_priv, sub="es256-user")

        with mock.patch(
            "api.deps._jwks_client",
            return_value=mock.Mock(get_signing_key_from_jwt=lambda _t: _FakeSigningKey(other_pub)),
        ):
            app = _app_with_protected_route()
            resp = TestClient(app, raise_server_exceptions=False).get(
                "/_test/me", headers={"Authorization": f"Bearer {token}"}
            )

        self.assertEqual(resp.status_code, 401)

    def test_es256_without_supabase_url_is_rejected(self) -> None:
        del os.environ["SUPABASE_URL"]
        priv, _ = _es256_keypair()
        token = _sign_es256(priv, sub="es256-user")

        app = _app_with_protected_route()
        resp = TestClient(app, raise_server_exceptions=False).get(
            "/_test/me", headers={"Authorization": f"Bearer {token}"}
        )
        self.assertEqual(resp.status_code, 401)


if __name__ == "__main__":
    unittest.main()
