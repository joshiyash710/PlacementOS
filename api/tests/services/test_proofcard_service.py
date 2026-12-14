"""Unit tests for api/services/proofcard_service.py and api/services/qr_service.py
— offline.

Mocks: ``rls_session``, ``consent_service.has_consent``, and the LLM.
No real DB, no network, no real LLM calls.

Coverage
--------
proofcard_service
~~~~~~~~~~~~~~~~~
* ineligible (score < 3.5 or no clip) → ProofCardIneligibleError raised
* no publish_clip consent → ProofCardConsentError raised
* eligible + consent → card row persisted with all FR-F3 fields; public_id set;
  QR data URI is a data URI (not an external URL); score/status come from the
  rules/params (not from the LLM)
* LLM card text is used for skill/claim; score stays from param
* Isolation: wrong user's has_consent returns False → ProofCardConsentError
* html_export is a non-empty HTML string containing the skill label
* clip_ref=None → html_export does not error

qr_service  (segno-backed implementation)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
* make_qr_png returns valid PNG bytes (magic bytes check)
* make_qr_data_uri returns a data: URI (no http:// in the URI prefix)
* scale parameter affects image size (output is larger for bigger scale)
* Long URLs (> 86 bytes) are encoded without error — segno auto-sizes the QR
  version, so the old QRCapacityError hard cap no longer applies
* Decoded base-64 payload of the data URI is a valid PNG
"""

from __future__ import annotations

import base64
import unittest
from contextlib import contextmanager
from unittest.mock import patch

from api.ai.schemas.card import CardText

# ---------------------------------------------------------------------------
# Shared fakes
# ---------------------------------------------------------------------------


class _FakeCursor:
    def __init__(self):
        self.executed: list[tuple] = []

    def execute(self, sql: str, params=None):
        self.executed.append((sql.strip(), params))

    def fetchone(self):
        return None


@contextmanager
def _rls_ctx(cursor):
    yield cursor


class _FakeLLM:
    """Minimal fake LLM that returns a scripted CardText."""

    def __init__(self, skill: str = "Python async await", claim: str = "Used asyncio in a timed live interview."):
        self._card = CardText(skill=skill, claim=claim)
        self.calls: list[dict] = []

    def complete_json(self, task, system, user, schema, **kwargs):
        self.calls.append({"task": task, "schema": schema.__name__})
        return self._card


# ---------------------------------------------------------------------------
# QR service tests
# ---------------------------------------------------------------------------


class TestQRService(unittest.TestCase):
    """qr_service generates a valid PNG data URI with no external URL."""

    def test_make_qr_png_returns_valid_png(self):
        from api.services.qr_service import make_qr_png
        url = "https://example.com/proof/550e8400-e29b-41d4-a716-446655440000"
        png = make_qr_png(url)
        self.assertIsInstance(png, bytes)
        # PNG magic bytes: 89 50 4E 47 0D 0A 1A 0A
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")

    def test_make_qr_data_uri_no_external_url(self):
        from api.services.qr_service import make_qr_data_uri
        url = "https://example.com/proof/abc123"
        uri = make_qr_data_uri(url)
        self.assertTrue(uri.startswith("data:image/png;base64,"),
            "Data URI must start with data:image/png;base64,")
        # Must NOT be an external URL fetch
        self.assertNotIn("://", uri[:30],
            "Data URI prefix must not contain a URL scheme (no external call)")

    def test_make_qr_data_uri_contains_valid_base64(self):
        from api.services.qr_service import make_qr_data_uri
        url = "https://app.placements.os/proof/00000000-0000-0000-0000-000000000001"
        uri = make_qr_data_uri(url)
        b64_part = uri[len("data:image/png;base64,"):]
        # Must decode without error
        raw = base64.b64decode(b64_part)
        self.assertGreater(len(raw), 0)
        # Decoded bytes must be a PNG
        self.assertEqual(raw[:8], b"\x89PNG\r\n\x1a\n")

    def test_make_qr_png_larger_scale_produces_larger_output(self):
        from api.services.qr_service import make_qr_png
        url = "https://example.com/p/x"
        small = make_qr_png(url, scale=5)
        large = make_qr_png(url, scale=15)
        self.assertGreater(len(large), len(small),
            "Larger scale should produce a larger PNG")

    def test_long_url_encodes_without_error(self):
        """segno auto-sizes the QR version — long URLs must succeed (no byte cap).

        The old hand-rolled encoder raised QRCapacityError beyond 86 bytes.
        The segno-backed implementation must handle URLs well over that limit.
        """
        from api.services.qr_service import make_qr_png
        # 150+ bytes — far beyond the old 86-byte hard cap
        long_url = "https://example.com/proof/" + "a" * 120
        png = make_qr_png(long_url)
        self.assertIsInstance(png, bytes)
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n",
            "Long-URL QR must still produce a valid PNG")

    def test_qr_src_is_not_external_url(self):
        """The QR image src used in the HTML export must be a data URI."""
        from api.services.qr_service import make_qr_data_uri
        uri = make_qr_data_uri("https://example.com/proof/abc")
        # Verify no qrcode.io, api.qrserver.com, etc.
        self.assertNotIn("qrcode.io", uri)
        self.assertNotIn("qrserver", uri)
        self.assertNotIn("api.", uri[:30])


# ---------------------------------------------------------------------------
# proofcard_service tests
# ---------------------------------------------------------------------------


_ELIGIBLE_ARGS = dict(
    weighted_score=4.0,
    has_clip=True,
    question="Explain Python's GIL.",
    answer="The GIL prevents true multi-threading in CPython.",
    evidence_quote="The GIL prevents true multi-threading",
    status_label="Verified",
    status_key="verified",
    clip_ref="clips/session-1/turn-2.wav",
    how_to_check="See github.com/user/repo commit abc123",
    public_base_url="https://app.example.com",
)


def _make_service_call(llm, cursor, has_consent_val, **overrides):
    """Helper: call create_proof_card with mocked DB + consent."""
    from api.services.proofcard_service import create_proof_card

    kwargs = {
        "llm": llm,
        "user_id": "user-aaa",
        "session_id": "sess-111",
        "turn_id": "turn-222",
        **_ELIGIBLE_ARGS,
        **overrides,
    }

    with patch(
        "api.services.proofcard_service.rls_session",
        side_effect=lambda uid: _rls_ctx(cursor),
    ), patch(
        "api.services.proofcard_service.consent_service.has_consent",
        return_value=has_consent_val,
    ):
        return create_proof_card(**kwargs)


class TestProofCardIneligible(unittest.TestCase):
    """create_proof_card raises ProofCardIneligibleError when score < 3.5."""

    def test_low_score_raises(self):
        from api.services.proofcard_service import ProofCardIneligibleError, create_proof_card
        llm = _FakeLLM()
        cursor = _FakeCursor()
        with self.assertRaises(ProofCardIneligibleError):
            _make_service_call(llm, cursor, True, weighted_score=3.0)
        # DB must NOT have been touched
        self.assertEqual(len(cursor.executed), 0)

    def test_no_clip_raises(self):
        from api.services.proofcard_service import ProofCardIneligibleError
        llm = _FakeLLM()
        cursor = _FakeCursor()
        with self.assertRaises(ProofCardIneligibleError):
            _make_service_call(llm, cursor, True, has_clip=False, weighted_score=4.0)
        self.assertEqual(len(cursor.executed), 0)

    def test_low_score_no_clip_raises(self):
        from api.services.proofcard_service import ProofCardIneligibleError
        llm = _FakeLLM()
        cursor = _FakeCursor()
        with self.assertRaises(ProofCardIneligibleError):
            _make_service_call(llm, cursor, True, weighted_score=2.0, has_clip=False)

    def test_boundary_score_3_5_eligible(self):
        """Exactly 3.5 is eligible (is_eligible uses >=)."""
        llm = _FakeLLM()
        cursor = _FakeCursor()
        result = _make_service_call(llm, cursor, True, weighted_score=3.5)
        self.assertIn("public_id", result)


class TestProofCardConsentRequired(unittest.TestCase):
    """create_proof_card raises ProofCardConsentError when no publish consent."""

    def test_no_consent_raises(self):
        from api.services.proofcard_service import ProofCardConsentError
        llm = _FakeLLM()
        cursor = _FakeCursor()
        with self.assertRaises(ProofCardConsentError):
            _make_service_call(llm, cursor, False)  # has_consent=False
        self.assertEqual(len(cursor.executed), 0)

    def test_wrong_user_zero_rows_raises_consent_error(self):
        """Simulates RLS: wrong user's has_consent returns False."""
        from api.services.proofcard_service import ProofCardConsentError
        llm = _FakeLLM()
        cursor = _FakeCursor()
        with self.assertRaises(ProofCardConsentError):
            _make_service_call(llm, cursor, False)


class TestProofCardHappyPath(unittest.TestCase):
    """Eligible + consent → card persisted with all FR-F3 fields."""

    def setUp(self):
        self.llm = _FakeLLM(skill="Python async", claim="Used asyncio in live interview.")
        self.cursor = _FakeCursor()
        self.result = _make_service_call(self.llm, self.cursor, True)

    def test_one_insert_emitted(self):
        self.assertEqual(len(self.cursor.executed), 1)
        sql, _ = self.cursor.executed[0]
        self.assertIn("INSERT INTO proof_card", sql)

    def test_public_id_is_uuid_string(self):
        import re
        public_id = self.result["public_id"]
        self.assertIsInstance(public_id, str)
        # UUID format check
        self.assertRegex(
            public_id,
            r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
        )

    def test_fr_f3_fields_present(self):
        """All FR-F3 fields must be in the result dict."""
        required = {
            "public_id", "skill", "claim", "question", "answer",
            "evidence_quote", "score", "status", "status_key",
            "clip_ref", "how_to_check", "provenance_line", "footer",
        }
        for field in required:
            with self.subTest(field=field):
                self.assertIn(field, self.result)

    def test_score_comes_from_param_not_llm(self):
        """Score must equal the passed weighted_score, not anything the LLM returned."""
        self.assertEqual(self.result["score"], 4.0)

    def test_status_comes_from_param_not_llm(self):
        self.assertEqual(self.result["status"], "Verified")
        self.assertEqual(self.result["status_key"], "verified")

    def test_skill_from_llm(self):
        """The skill label is the LLM card text, not the status or score."""
        self.assertEqual(self.result["skill"], "Python async")

    def test_claim_from_llm(self):
        self.assertEqual(self.result["claim"], "Used asyncio in live interview.")

    def test_qr_data_uri_is_data_uri(self):
        uri = self.result["qr_data_uri"]
        self.assertTrue(uri.startswith("data:image/png;base64,"),
            f"qr_data_uri must be a data URI, got: {uri[:40]}")

    def test_qr_src_not_external_url(self):
        """The QR image src must NOT be an external service URL (AC-15)."""
        uri = self.result["qr_data_uri"]
        self.assertFalse(uri.startswith("http"),
            "QR URI must not be an external HTTP URL")

    def test_html_export_is_non_empty_string(self):
        html = self.result["html_export"]
        self.assertIsInstance(html, str)
        self.assertGreater(len(html), 100)

    def test_html_export_contains_skill(self):
        html = self.result["html_export"]
        self.assertIn("Python async", html)

    def test_html_export_contains_qr_data_uri(self):
        html = self.result["html_export"]
        self.assertIn("data:image/png;base64,", html)

    def test_html_export_does_not_contain_external_qr_url(self):
        html = self.result["html_export"]
        self.assertNotIn("qrcode.io", html)
        self.assertNotIn("qrserver", html)

    def test_public_url_in_html_export(self):
        public_id = self.result["public_id"]
        html = self.result["html_export"]
        # public_id must appear in the export (provenance / card ID footer)
        self.assertIn(public_id, html)

    def test_params_include_user_id_in_insert(self):
        _, params = self.cursor.executed[0]
        self.assertIn("user-aaa", params)

    def test_params_include_score_in_insert(self):
        _, params = self.cursor.executed[0]
        self.assertIn(4.0, params)

    def test_params_include_status_key_in_insert(self):
        _, params = self.cursor.executed[0]
        self.assertIn("verified", params)


class TestProofCardNoClipRef(unittest.TestCase):
    """clip_ref=None → no error; html_export must not raise."""

    def test_none_clip_ref_accepted(self):
        llm = _FakeLLM()
        cursor = _FakeCursor()
        result = _make_service_call(llm, cursor, True, clip_ref=None)
        self.assertIsNone(result["clip_ref"])
        self.assertIsInstance(result["html_export"], str)
        self.assertGreater(len(result["html_export"]), 100)


class TestProofCardScoreFromRulesNotLLM(unittest.TestCase):
    """Score and status must come from params (rules), not from the LLM output."""

    def test_score_unchanged_regardless_of_llm_output(self):
        """Even if LLM returned weird data, score stays from param."""
        llm = _FakeLLM(skill="Some skill", claim="Some claim.")
        cursor = _FakeCursor()
        result = _make_service_call(llm, cursor, True, weighted_score=3.9)
        self.assertAlmostEqual(result["score"], 3.9)

    def test_status_key_unchanged_regardless_of_llm_output(self):
        llm = _FakeLLM()
        cursor = _FakeCursor()
        result = _make_service_call(
            llm, cursor, True,
            status_label="Needs improvement",
            status_key="needs_improvement",
            weighted_score=3.5,
        )
        self.assertEqual(result["status_key"], "needs_improvement")


if __name__ == "__main__":
    unittest.main()
