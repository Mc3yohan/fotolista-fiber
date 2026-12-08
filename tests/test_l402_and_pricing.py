from __future__ import annotations

import secrets
import unittest
from datetime import datetime, timezone
from decimal import Decimal

from app.ckb_pricing import sanitize_url, usd_to_ckb_and_shannons
from app.l402 import L402MacaroonService, MacaroonClaims, sha256_preimage_hex


class TestL402AndPricing(unittest.TestCase):
    def setUp(self) -> None:
        self.svc = L402MacaroonService("super-strong-test-secret-32-chars-min")

    def test_decimal_usd_to_ckb_and_shannons(self) -> None:
        # $0.05 at $0.002/CKB = 25.00 CKB = 2,500,000,000 Shannons
        ckb, shannons = usd_to_ckb_and_shannons(Decimal("0.05"), Decimal("0.002"))
        self.assertEqual(ckb, Decimal("25.00"))
        self.assertEqual(shannons, 2_500_000_000)

        # Sub-cent $0.005 at $0.002/CKB = 2.50 CKB = 250,000,000 Shannons
        m_ckb, m_shannons = usd_to_ckb_and_shannons(Decimal("0.005"), Decimal("0.002"))
        self.assertEqual(m_ckb, Decimal("2.50"))
        self.assertEqual(m_shannons, 250_000_000)

    def test_l402_macaroon_and_preimage_verification(self) -> None:
        preimage = secrets.token_hex(32)
        phash = sha256_preimage_hex(preimage)
        now = int(datetime.now(timezone.utc).timestamp())
        mac = self.svc.mint(
            MacaroonClaims(
                job_id="job_abc123",
                tier="hd_export",
                payment_hash=phash,
                amount_shannons=3_500_000_000,
                expires_at_epoch=now + 600,
            )
        )

        ok, claims, err = self.svc.verify_l402_authorization(
            authorization_header=f"L402 {mac}:{preimage}",
            expected_job_id="job_abc123",
            now_epoch=now + 10,
        )
        self.assertTrue(ok)
        self.assertIsNone(err)
        self.assertIsNotNone(claims)
        assert claims is not None
        self.assertEqual(claims.payment_hash, phash)

        # Wrong preimage must fail closed
        bad_preimage = secrets.token_hex(32)
        ok_bad, _, err_bad = self.svc.verify_l402_authorization(
            authorization_header=f"L402 {mac}:{bad_preimage}",
            expected_job_id="job_abc123",
            now_epoch=now + 10,
        )
        self.assertFalse(ok_bad)
        self.assertIn("preimage", (err_bad or "").lower())

        # Cross-job replay must fail closed
        ok_replay, _, err_replay = self.svc.verify_l402_authorization(
            authorization_header=f"L402 {mac}:{preimage}",
            expected_job_id="job_OTHER",
            now_epoch=now + 10,
        )
        self.assertFalse(ok_replay)
        self.assertIn("different", (err_replay or "").lower())

        # Expired macaroon must fail closed
        ok_exp, _, err_exp = self.svc.verify_l402_authorization(
            authorization_header=f"L402 {mac}:{preimage}",
            expected_job_id="job_abc123",
            now_epoch=now + 900,
        )
        self.assertFalse(ok_exp)
        self.assertIn("expired", (err_exp or "").lower())

    def test_sanitize_url_hides_credentials(self) -> None:
        self.assertEqual(
            sanitize_url("https://rpc.example.com/v1?api-key=SECRET123"),
            "https://rpc.example.com/[redacted]",
        )
        self.assertEqual(
            sanitize_url("https://testnet.ckb.dev/rpc"),
            "https://testnet.ckb.dev/rpc",
        )


if __name__ == "__main__":
    unittest.main()
