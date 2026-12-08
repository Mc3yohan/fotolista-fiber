from __future__ import annotations

import secrets
import unittest
from decimal import Decimal

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.schemas import CkbNetworkQuote


class FakeCkbClient:
    async def get_live_quote(self) -> CkbNetworkQuote:
        return CkbNetworkQuote(
            ckb_usd_price="0.002000",
            price_source="Mock CKB Spot",
            ckb_testnet_tip_block=23321073,
            ckb_testnet_tip_hex="0x163d9f1",
            rpc_endpoint="https://testnet.ckb.dev/rpc",
            fetched_at_utc="2026-12-08T15:30:00Z",
        )


class TestFotoListaL402EndToEnd(unittest.TestCase):
    def setUp(self) -> None:
        cfg = Settings(
            l402_root_secret="test-secret-fotolista-fiber-l402-key",
            fiber_merchant_rpc_url="",
            fiber_buyer_rpc_url="",
            fiber_currency="Fibt",
            ckb_testnet_rpc_url="https://testnet.ckb.dev/rpc",
            standard_export_usd=Decimal("0.05"),
            micro_export_usd=Decimal("0.005"),
            invoice_expiry_seconds=600,
            http_timeout_seconds=5.0,
            demo_channel_initial_ckb=Decimal("500.00"),
        )
        self.app = create_app(settings=cfg, ckb_client=FakeCkbClient())  # type: ignore[arg-type]
        self.client = TestClient(self.app)

    def test_full_l402_flow_with_reused_channel_and_reconnect_recovery(self) -> None:
        # 1. Create free preview job
        job_resp = self.client.post(
            "/api/jobs",
            data={
                "sample_id": "dress_bandung",
                "product_title": "Kebayak Linen Dress",
                "price_label": "Rp 285.000",
                "store_handle": "@bandung.umkm",
                "theme": "warm_boutique",
                "export_format": "catalog_1x1",
            },
        )
        self.assertEqual(job_resp.status_code, 200)
        job = job_resp.json()
        self.assertTrue(job["studio_preview_b64"].startswith("data:image/jpeg;base64,"))
        self.assertEqual(job["standard_ckb"], "25.00")
        self.assertEqual(job["micro_ckb"], "2.50")

        # 2. Request HD export without L402 -> MUST return HTTP 402 + WWW-Authenticate: L402
        ch_resp = self.client.get(f"/api/jobs/{job['job_id']}/export?tier=hd_export")
        self.assertEqual(ch_resp.status_code, 402)
        self.assertIn("L402 macaroon=", ch_resp.headers["www-authenticate"])
        challenge = ch_resp.json()
        self.assertEqual(challenge["amount_usd"], "0.05")
        self.assertEqual(challenge["amount_shannons"], 2_500_000_000)

        # 3. Forged preimage MUST fail closed with 401
        bad_resp = self.client.get(
            f"/api/jobs/{job['job_id']}/export?tier=hd_export",
            headers={"Authorization": f"L402 {challenge['macaroon']}:{secrets.token_hex(32)}"},
        )
        self.assertEqual(bad_resp.status_code, 401)

        # 4. Pay via reusable Fiber channel -> obtain valid preimage
        pay_resp = self.client.post(
            "/api/fiber/demo-pay",
            json={
                "job_id": job["job_id"],
                "invoice": challenge["invoice"],
                "payment_hash": challenge["payment_hash"],
            },
        )
        self.assertEqual(pay_resp.status_code, 200)
        pay = pay_resp.json()
        self.assertEqual(pay["status"], "Paid")
        self.assertEqual(pay["payments_on_channel"], 1)

        # 5. Retry export with authentic L402 header -> HTTP 200 + clean HD JPEG + SHA-256 receipt
        auth_hdr = f"L402 {challenge['macaroon']}:{pay['preimage']}"
        ok_resp = self.client.get(
            f"/api/jobs/{job['job_id']}/export?tier=hd_export",
            headers={"Authorization": auth_hdr},
        )
        self.assertEqual(ok_resp.status_code, 200)
        rcpt = ok_resp.json()
        self.assertTrue(rcpt["preimage_verified"])
        self.assertTrue(rcpt["macaroon_verified"])
        self.assertFalse(rcpt["recovered_without_double_charge"])
        self.assertTrue(rcpt["hd_image_b64"].startswith("data:image/jpeg;base64,"))

        # 6. Simulate mobile disconnect retry -> recovers receipt with ZERO double charge!
        rec_resp = self.client.get(
            f"/api/jobs/{job['job_id']}/export?tier=hd_export",
            headers={"Authorization": auth_hdr},
        )
        self.assertEqual(rec_resp.status_code, 200)
        self.assertTrue(rec_resp.json()["recovered_without_double_charge"])
        self.assertEqual(rec_resp.json()["receipt_id"], rcpt["receipt_id"])

        # 7. Second sub-cent ($0.005) payment over the SAME channel -> payments_on_channel == 2!
        ch2 = self.client.get(f"/api/jobs/{job['job_id']}/export?tier=subcent_thumb").json()
        pay2 = self.client.post(
            "/api/fiber/demo-pay",
            json={
                "job_id": job["job_id"],
                "invoice": ch2["invoice"],
                "payment_hash": ch2["payment_hash"],
            },
        ).json()
        self.assertEqual(pay2["payments_on_channel"], 2)
        ok2 = self.client.get(
            f"/api/jobs/{job['job_id']}/export?tier=subcent_thumb",
            headers={"Authorization": f"L402 {ch2['macaroon']}:{pay2['preimage']}"},
        )
        self.assertEqual(ok2.status_code, 200)

        # 8. Ledger & CSV reflect both settled exports
        ledger = self.client.get("/api/ledger").json()
        self.assertEqual(ledger["exports_unlocked"], 2)
        csv_resp = self.client.get("/api/ledger.csv")
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn("Kebayak Linen Dress", csv_resp.text)

    def test_invalid_file_upload_rejected_cleanly(self) -> None:
        resp = self.client.post(
            "/api/jobs",
            data={"product_title": "Corrupt"},
            files={"file": ("bad.jpg", b"not-a-real-image", "image/jpeg")},
        )
        self.assertEqual(resp.status_code, 400)

    def test_live_mode_blocks_unauthenticated_demo_pay_and_csv_neutralizes_formulas(self) -> None:
        # 1. CSV formula injection check
        job = self.client.post(
            "/api/jobs",
            data={"sample_id": "sneaker_ccs", "product_title": "=HYPERLINK(\"http://evil\")"},
        ).json()
        ch = self.client.get(f"/api/jobs/{job['job_id']}/export?tier=hd_export").json()
        pay = self.client.post(
            "/api/fiber/demo-pay",
            json={"job_id": job["job_id"], "invoice": ch["invoice"], "payment_hash": ch["payment_hash"]},
        ).json()
        ok = self.client.get(
            f"/api/jobs/{job['job_id']}/export?tier=hd_export",
            headers={"Authorization": f"L402 {ch['macaroon']}:{pay['preimage']}"},
        )
        self.assertEqual(ok.status_code, 200)
        csv_text = self.client.get("/api/ledger.csv").text
        self.assertIn("'=HYPERLINK", csv_text)

        # 2. Live RPC mode MUST block /api/fiber/demo-pay with 403 by default (prevents free spending!)
        live_cfg = Settings(
            l402_root_secret="test-secret-fotolista-fiber-l402-key",
            fiber_merchant_rpc_url="http://127.0.0.1:8227",
            fiber_buyer_rpc_url="http://127.0.0.1:8228",
            fiber_currency="Fibt",
            ckb_testnet_rpc_url="https://testnet.ckb.dev/rpc",
            standard_export_usd=Decimal("0.05"),
            micro_export_usd=Decimal("0.005"),
            invoice_expiry_seconds=600,
            http_timeout_seconds=5.0,
            demo_channel_initial_ckb=Decimal("500.00"),
            enable_server_buyer_demo=False,
        )
        live_client = TestClient(create_app(settings=live_cfg, ckb_client=FakeCkbClient()))  # type: ignore[arg-type]
        j2 = live_client.post("/api/jobs", data={"sample_id": "sneaker_ccs"}).json()
        blocked = live_client.post(
            "/api/fiber/demo-pay",
            json={"job_id": j2["job_id"], "invoice": "fibt1fakeinvoice123456", "payment_hash": "a" * 64},
        )
        self.assertEqual(blocked.status_code, 403)


if __name__ == "__main__":
    unittest.main()
