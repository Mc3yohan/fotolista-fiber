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
                "product_title": "Kebaya Linen Dress",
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
        self.assertIn("Kebaya Linen Dress", csv_resp.text)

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
        demo_health = self.client.get("/api/health").json()
        self.assertTrue(demo_health["fiber"]["server_buyer_demo_enabled"])
        live_health = live_client.get("/api/health").json()
        self.assertFalse(live_health["fiber"]["server_buyer_demo_enabled"])
        j2 = live_client.post("/api/jobs", data={"sample_id": "sneaker_ccs"}).json()
        blocked = live_client.post(
            "/api/fiber/demo-pay",
            json={"job_id": j2["job_id"], "invoice": "fibt1fakeinvoice123456", "payment_hash": "a" * 64},
        )
        self.assertEqual(blocked.status_code, 403)

    def test_live_fiber_async_send_payment_polls_get_payment_until_success(self) -> None:
        import asyncio
        from app.fiber_client import FiberPaymentClient
        from app.l402 import sha256_preimage_hex

        preimage = secrets.token_hex(32)
        payment_hash = sha256_preimage_hex(preimage)
        calls: list[str] = []

        class MockLiveFiberClient(FiberPaymentClient):
            async def _rpc_call(self, rpc_url, method, params):  # type: ignore[override]
                calls.append(method)
                if method == "new_invoice":
                    return {
                        "invoice_address": "fibt34800000001p_mock_real_pudge",
                        "invoice": {"data": {"payment_hash": f"0x{payment_hash}"}},
                    }
                if method == "send_payment":
                    return {
                        "payment_hash": f"0x{payment_hash}",
                        "payment_preimage": None,
                        "status": "Created",
                        "created_at": "0x1000",
                        "last_updated_at": "0x1000",
                        "fee": "0x0",
                    }
                if method == "get_payment":
                    return {
                        "payment_hash": f"0x{payment_hash}",
                        "payment_preimage": f"0x{preimage}",
                        "status": "Success",
                        "created_at": "0x1000",
                        "last_updated_at": "0x1014",  # 20ms settlement
                        "fee": "0x0",
                    }
                if method == "list_channels":
                    return {
                        "channels": [
                            {
                                "channel_id": "0xaabc1234",
                                "state": {"state_name": "ChannelReady"},
                                "local_balance": hex(36172000000),
                            }
                        ]
                    }
                raise AssertionError(f"Unexpected RPC method {method}")

        async def _run() -> None:
            client = MockLiveFiberClient(
                merchant_rpc_url="http://127.0.0.1:18227",
                buyer_rpc_url="http://127.0.0.1:18229",
            )
            inv = await client.create_invoice(
                amount_shannons=3_480_000_000,
                description="Live Pudge Test",
                expiry_seconds=600,
            )
            res = await client.pay_invoice_from_buyer(
                invoice_address=inv.invoice_address,
                payment_hash=inv.payment_hash,
            )
            self.assertEqual(res["status"], "Paid")
            self.assertEqual(res["fiber_mode"], "live_fiber_rpc")
            self.assertEqual(res["preimage"], preimage)
            self.assertEqual(res["latency_ms"], 20)
            self.assertEqual(res["channel_id"], "0xaabc1234")
            self.assertEqual(res["channel_balance_ckb"], "361.72")
            self.assertEqual(calls, ["new_invoice", "send_payment", "get_payment", "list_channels"])

        asyncio.run(_run())

    def test_healthz_status_9x16_parity_and_underpayment_rejection(self) -> None:
        import asyncio
        import base64
        import io
        from PIL import Image
        from app.fiber_client import FiberPaymentClient

        # 1. Fast liveness probe returns 200 immediately
        hz = self.client.get("/healthz")
        self.assertEqual(hz.status_code, 200)
        self.assertEqual(hz.json()["status"], "ok")

        # 2. 9:16 Status format keeps exact before/after aspect parity (540x960)
        job_resp = self.client.post(
            "/api/jobs",
            data={
                "sample_id": "bag_bogota",
                "product_title": "Bolso Cuero Artesanal",
                "price_label": "$38 USD",
                "store_handle": "@cuero.latam",
                "theme": "white_studio",
                "export_format": "status_9x16",
            },
        )
        self.assertEqual(job_resp.status_code, 200)
        job = job_resp.json()
        orig_raw = base64.b64decode(job["original_preview_b64"].split(",", 1)[1])
        studio_raw = base64.b64decode(job["studio_preview_b64"].split(",", 1)[1])
        with Image.open(io.BytesIO(orig_raw)) as im_o, Image.open(io.BytesIO(studio_raw)) as im_s:
            self.assertEqual(im_o.size, (540, 960))
            self.assertEqual(im_s.size, (540, 960))

        # 3. Live verify_invoice_settled fails closed on underpayment, missing amount, and currency mismatch
        class MockVerifyFiberClient(FiberPaymentClient):
            def __init__(self, payload: dict) -> None:
                super().__init__(merchant_rpc_url="http://127.0.0.1:18227", currency="Fibt")
                self._payload = payload

            async def _rpc_call(self, rpc_url, method, params):  # type: ignore[override]
                if method == "get_invoice":
                    return self._payload
                raise AssertionError(method)

        async def _check_verify_fail_closed() -> None:
            fc_ok = MockVerifyFiberClient({"status": "Paid", "invoice": {"currency": "Fibt", "amount": hex(1_000_000_000)}})
            ok_exact, _ = await fc_ok.verify_invoice_settled("a" * 64, expected_shannons=1_000_000_000)
            ok_under, _ = await fc_ok.verify_invoice_settled("a" * 64, expected_shannons=2_500_000_000)
            self.assertTrue(ok_exact)
            self.assertFalse(ok_under)

            fc_open = MockVerifyFiberClient({"status": "Paid", "invoice": {"currency": "Fibt", "amount": None}})
            ok_open, _ = await fc_open.verify_invoice_settled("a" * 64, expected_shannons=1_000_000_000)
            self.assertFalse(ok_open)

            fc_curr = MockVerifyFiberClient({"status": "Paid", "invoice": {"currency": "Fibb", "amount": hex(5_000_000_000)}})
            ok_curr, _ = await fc_curr.verify_invoice_settled("a" * 64, expected_shannons=1_000_000_000)
            self.assertFalse(ok_curr)

        asyncio.run(_check_verify_fail_closed())

    def test_cross_tier_macaroon_replay_rejected_and_concurrent_retries_single_receipt(self) -> None:
        import asyncio
        import httpx

        job = self.client.post("/api/jobs", data={"sample_id": "sneaker_ccs"}).json()
        ch_micro = self.client.get(f"/api/jobs/{job['job_id']}/export?tier=subcent_thumb").json()
        pay_micro = self.client.post(
            "/api/fiber/demo-pay",
            json={"job_id": job["job_id"], "invoice": ch_micro["invoice"], "payment_hash": ch_micro["payment_hash"]},
        ).json()
        auth_micro = f"L402 {ch_micro['macaroon']}:{pay_micro['preimage']}"

        # Cross-tier replay: subcent_thumb macaroon MUST NOT unlock hd_export!
        replay = self.client.get(
            f"/api/jobs/{job['job_id']}/export?tier=hd_export",
            headers={"Authorization": auth_micro},
        )
        self.assertEqual(replay.status_code, 401)

        # Real async concurrent retries with valid auth MUST settle to exactly ONE ledger receipt!
        async def _concurrent_unlocks() -> list[tuple[int, str]]:
            transport = httpx.ASGITransport(app=self.app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
                resps = await asyncio.gather(
                    *[
                        ac.get(
                            f"/api/jobs/{job['job_id']}/export?tier=subcent_thumb",
                            headers={"Authorization": auth_micro},
                        )
                        for _ in range(4)
                    ]
                )
            return [(r.status_code, r.json()["receipt_id"]) for r in resps]

        results = asyncio.run(_concurrent_unlocks())
        self.assertTrue(all(code == 200 for code, _ in results))
        self.assertEqual(len({rid for _, rid in results}), 1)
        ledger = self.client.get("/api/ledger").json()
        self.assertEqual(ledger["exports_unlocked"], 1)

    def test_placeholder_l402_secret_rejected_and_regenerated(self) -> None:
        import os
        from unittest.mock import patch
        from app.config import load_settings

        with patch.dict(os.environ, {"FOTOLISTA_L402_SECRET": "replace-with-a-random-32-byte-secret"}):
            loaded = load_settings()
            self.assertNotEqual(loaded.l402_root_secret, "replace-with-a-random-32-byte-secret")
            self.assertGreaterEqual(len(loaded.l402_root_secret), 32)

    def test_sample_webp_thumbs_favicon_and_advanced_studio_controls(self) -> None:
        fav = self.client.get("/favicon.ico")
        self.assertEqual(fav.status_code, 200)
        self.assertIn("svg", fav.headers["content-type"])

        th = self.client.get("/api/samples/dress_bandung/thumb")
        self.assertEqual(th.status_code, 200)
        self.assertEqual(th.headers["content-type"], "image/webp")
        self.assertGreater(len(th.content), 500)

        # Photo-only + Fit crop mode with blank seller labels renders cleanly without invented text
        job_resp = self.client.post(
            "/api/jobs",
            data={
                "sample_id": "bag_bogota",
                "product_title": "",
                "price_label": "",
                "store_handle": "",
                "theme": "white_studio",
                "export_format": "catalog_1x1",
                "crop_mode": "fit",
                "layout_mode": "photo_only",
                "enhance_strength": "90",
                "bokeh_strength": "20",
            },
        )
        self.assertEqual(job_resp.status_code, 200)
        body = job_resp.json()
        self.assertEqual(body["crop_mode"], "fit")
        self.assertEqual(body["layout_mode"], "photo_only")
        self.assertEqual(body["enhance_strength"], 90)
        self.assertEqual(body["bokeh_strength"], 20)
        self.assertEqual(body["product_title"], "")


if __name__ == "__main__":
    unittest.main()
