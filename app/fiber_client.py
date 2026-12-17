from __future__ import annotations

import asyncio
import hashlib
import logging
import secrets
import time
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Literal

import httpx

from app.ckb_pricing import SHANNONS_PER_CKB, sanitize_url
from app.l402 import sha256_preimage_hex, strip_0x

MAX_INVOICES = 1000
logger = logging.getLogger(__name__)


@dataclass
class InvoiceRecord:
    payment_hash: str
    preimage: str | None  # Present in local simulator; absent on merchant side in live mode until settled
    invoice_address: str
    amount_shannons: int
    description: str
    status: Literal["Open", "Paid", "Expired"]
    fiber_mode: Literal["live_fiber_rpc", "demo_channel_simulator"]
    created_at_epoch: int
    expires_at_epoch: int
    fee_shannons: int = 0
    latency_ms: int = 0


class FiberPaymentClient:
    """Dual-mode Nervos Fiber Network JSON-RPC v0.10.1 client.

    - Live mode (when FIBER_MERCHANT_RPC_URL is configured): calls official Fiber JSON-RPC
      methods (`node_info`, `new_invoice`, `get_invoice`, `send_payment`).
    - Hosted demo channel mode (default when no private fnn node is attached): simulates
      reusable Fiber payment-channel state while keeping real L402 HMAC macaroons, real
      SHA-256 preimage verification, and live CKB Pudge Testnet tip anchoring.
    """

    def __init__(
        self,
        *,
        merchant_rpc_url: str = "",
        buyer_rpc_url: str = "",
        currency: str = "Fibt",
        timeout_seconds: float = 10.0,
        demo_initial_ckb: Decimal = Decimal("500.00"),
    ) -> None:
        self.merchant_rpc_url = merchant_rpc_url.strip()
        self.buyer_rpc_url = buyer_rpc_url.strip()
        self.currency = currency
        self.timeout_seconds = timeout_seconds
        self._invoices: OrderedDict[str, InvoiceRecord] = OrderedDict()
        self._merchant_pubkey: str = ""
        self._live_payments_count: int = 0
        self._pay_locks: OrderedDict[str, asyncio.Lock] = OrderedDict()
        self._http_client: tuple[int, httpx.AsyncClient] | None = None

        # Hosted Demo Channel state (transparently badged in UI & receipts)
        self.demo_channel_id = "0x" + hashlib.sha256(b"fotolista-pudge-demo-channel-v1").hexdigest()
        self.demo_initial_shannons = int(demo_initial_ckb * SHANNONS_PER_CKB)
        self.demo_balance_shannons = self.demo_initial_shannons
        self.demo_payments_count = 0
        self.demo_total_fees_shannons = 0

    @property
    def is_live_rpc(self) -> bool:
        return bool(self.merchant_rpc_url)

    @property
    def mode(self) -> Literal["live_fiber_rpc", "demo_channel_simulator"]:
        return "live_fiber_rpc" if self.is_live_rpc else "demo_channel_simulator"

    @property
    def public_merchant_rpc(self) -> str:
        if not self.merchant_rpc_url:
            return "Hosted Demo Channel (local fnn RPC optional)"
        return sanitize_url(self.merchant_rpc_url)

    def _store_invoice(self, rec: InvoiceRecord) -> None:
        self._invoices[rec.payment_hash] = rec
        self._invoices.move_to_end(rec.payment_hash)
        while len(self._invoices) > MAX_INVOICES:
            self._invoices.popitem(last=False)

    def _get_pay_lock(self, payment_hash: str) -> asyncio.Lock:
        lock = self._pay_locks.get(payment_hash)
        if lock is None:
            lock = asyncio.Lock()
            self._pay_locks[payment_hash] = lock
            while len(self._pay_locks) > MAX_INVOICES:
                self._pay_locks.popitem(last=False)
        else:
            self._pay_locks.move_to_end(payment_hash)
        return lock

    async def _rpc_call(self, rpc_url: str, method: str, params: list[Any]) -> dict[str, Any]:
        payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        loop_id = id(asyncio.get_running_loop())
        if self._http_client is None or self._http_client[0] != loop_id or self._http_client[1].is_closed:
            self._http_client = (loop_id, httpx.AsyncClient(timeout=self.timeout_seconds))
        client = self._http_client[1]
        resp = await client.post(rpc_url, json=payload)
        resp.raise_for_status()
        body = resp.json()
        if not isinstance(body, dict):
            raise RuntimeError(f"Fiber RPC {method} returned non-object JSON")
        if body.get("error") is not None:
            raise RuntimeError(f"Fiber RPC {method} error: {body['error']}")
        result = body.get("result")
        if not isinstance(result, dict):
            raise RuntimeError(f"Fiber RPC {method} missing result object")
        return result

    async def get_node_status(self) -> dict[str, Any]:
        if self.is_live_rpc:
            try:
                info = await self._rpc_call(self.merchant_rpc_url, "node_info", [])
                if info.get("pubkey"):
                    self._merchant_pubkey = str(info.get("pubkey"))
                return {
                    "fiber_mode": self.mode,
                    "merchant_rpc": self.public_merchant_rpc,
                    "connected": True,
                    "node_version": info.get("version"),
                    "channel_count": int(str(info.get("channel_count", "0x0")), 16)
                    if isinstance(info.get("channel_count"), str)
                    else info.get("channel_count"),
                }
            except Exception as exc:
                return {
                    "fiber_mode": self.mode,
                    "merchant_rpc": self.public_merchant_rpc,
                    "connected": False,
                    "error": type(exc).__name__,
                }

        bal_ckb = (Decimal(self.demo_balance_shannons) / SHANNONS_PER_CKB).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        return {
            "fiber_mode": self.mode,
            "merchant_rpc": self.public_merchant_rpc,
            "connected": True,
            "demo_channel_id": self.demo_channel_id,
            "demo_channel_balance_ckb": str(bal_ckb),
            "demo_payments_count": self.demo_payments_count,
            "demo_total_fees_shannons": self.demo_total_fees_shannons,
        }

    async def create_invoice(
        self,
        *,
        amount_shannons: int,
        description: str,
        expiry_seconds: int,
    ) -> InvoiceRecord:
        now_epoch = int(datetime.now(timezone.utc).timestamp())
        expires_epoch = now_epoch + expiry_seconds

        if self.is_live_rpc:
            preimage_hex = secrets.token_hex(32)
            result = await self._rpc_call(
                self.merchant_rpc_url,
                "new_invoice",
                [
                    {
                        "amount": hex(amount_shannons),
                        "description": description,
                        "currency": self.currency,
                        "payment_preimage": f"0x{preimage_hex}",
                        "expiry": hex(expiry_seconds),
                        "hash_algorithm": "sha256",
                    }
                ],
            )
            invoice_address = str(result.get("invoice_address") or "").strip()
            if not invoice_address:
                raise RuntimeError("Live Fiber new_invoice returned empty invoice_address")
            inv_obj = result.get("invoice") if isinstance(result.get("invoice"), dict) else {}
            inv_data = inv_obj.get("data") if isinstance(inv_obj.get("data"), dict) else {}
            payment_hash = strip_0x(
                str(inv_data.get("payment_hash") or sha256_preimage_hex(preimage_hex))
            )
            rec = InvoiceRecord(
                payment_hash=payment_hash,
                preimage=None,  # Released only by Fiber network upon payment settlement
                invoice_address=invoice_address,
                amount_shannons=amount_shannons,
                description=description,
                status="Open",
                fiber_mode="live_fiber_rpc",
                created_at_epoch=now_epoch,
                expires_at_epoch=expires_epoch,
            )
            self._store_invoice(rec)
            return rec

        # Hosted Demo Channel Simulator: genuine 32-byte secret preimage + SHA-256 payment_hash
        preimage_hex = secrets.token_hex(32)
        payment_hash = sha256_preimage_hex(preimage_hex)
        # Clearly prefixed demo invoice string modeled on Fiber testnet bech32m prefix
        invoice_address = f"{self.currency.lower()}1demo{amount_shannons}p{payment_hash[:48]}"
        rec = InvoiceRecord(
            payment_hash=payment_hash,
            preimage=preimage_hex,
            invoice_address=invoice_address,
            amount_shannons=amount_shannons,
            description=description,
            status="Open",
            fiber_mode="demo_channel_simulator",
            created_at_epoch=now_epoch,
            expires_at_epoch=expires_epoch,
        )
        self._store_invoice(rec)
        return rec

    async def pay_invoice_from_buyer(self, *, invoice_address: str, payment_hash: str) -> dict[str, Any]:
        """Settles an invoice via buyer Fiber node RPC (live mode) or demo reusable channel."""
        clean_hash = strip_0x(payment_hash)
        rec = self._invoices.get(clean_hash)
        if not rec or rec.invoice_address != invoice_address:
            raise ValueError("Invoice not found or payment_hash mismatch")

        now_epoch = int(datetime.now(timezone.utc).timestamp())
        if now_epoch > rec.expires_at_epoch:
            rec.status = "Expired"
            raise ValueError("Invoice has expired")

        async with self._get_pay_lock(clean_hash):
            t0 = time.perf_counter()

            if self.is_live_rpc:
                if rec.status == "Paid" and rec.preimage:
                    return {
                        "status": "Paid",
                        "fiber_mode": "live_fiber_rpc",
                        "payment_hash": clean_hash,
                        "preimage": rec.preimage,
                        "amount_shannons": rec.amount_shannons,
                        "fee_shannons": rec.fee_shannons,
                        "latency_ms": rec.latency_ms,
                        "channel_id": "live-pudge-channel",
                        "channel_balance_ckb": "live-node",
                        "payments_on_channel": self._live_payments_count,
                    }
                if not self.buyer_rpc_url:
                    raise RuntimeError(
                        "Live mode requires paying the Fiber invoice externally or configuring FIBER_BUYER_RPC_URL"
                    )
                pay_res = await self._rpc_call(
                    self.buyer_rpc_url,
                    "send_payment",
                    [{"invoice": invoice_address}],
                )
                # fnn v0.10.1 send_payment is asynchronous: initial status is "Created"/"Inflight"
                # with payment_preimage=null until off-chain TLC settlement transitions it to "Success".
                deadline = time.perf_counter() + min(self.timeout_seconds, 15.0)
                while pay_res.get("status") in ("Created", "Inflight") and time.perf_counter() < deadline:
                    await asyncio.sleep(0.05)
                    pay_res = await self._rpc_call(
                        self.buyer_rpc_url,
                        "get_payment",
                        [{"payment_hash": f"0x{clean_hash}"}],
                    )
                if pay_res.get("status") == "Failed":
                    raise RuntimeError(
                        f"Live Fiber payment failed: {pay_res.get('failed_error') or 'unknown error'}"
                    )
                if pay_res.get("status") != "Success":
                    raise RuntimeError(
                        f"Live Fiber payment did not settle in time (status={pay_res.get('status')})"
                    )
                latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
                created_hex = pay_res.get("created_at")
                updated_hex = pay_res.get("last_updated_at")
                if isinstance(created_hex, str) and isinstance(updated_hex, str):
                    try:
                        node_ms = int(updated_hex, 16) - int(created_hex, 16)
                        if node_ms >= 0:
                            latency_ms = max(1, node_ms)
                    except ValueError:
                        pass
                preimage_raw = str(pay_res.get("payment_preimage") or "")
                if not preimage_raw:
                    raise RuntimeError("Live Fiber get_payment returned Success without payment_preimage")
                clean_preimage = strip_0x(preimage_raw)
                fee_raw = pay_res.get("fee", "0x0")
                fee_shannons = int(fee_raw, 16) if isinstance(fee_raw, str) else int(fee_raw or 0)
                channel_id = "live-pudge-channel"
                channel_balance_ckb = "live-node"
                try:
                    chans = await self._rpc_call(self.buyer_rpc_url, "list_channels", [{}])
                    ready = [
                        c
                        for c in chans.get("channels", [])
                        if isinstance(c, dict)
                        and c.get("state", {}).get("state_name") in ("ChannelReady", "CHANNEL_READY")
                    ]
                    if ready:
                        matched = [
                            c for c in ready if self._merchant_pubkey and c.get("pubkey") == self._merchant_pubkey
                        ]
                        target_ch = matched[0] if matched else ready[0]
                        channel_id = str(target_ch.get("channel_id") or channel_id)
                        loc_hex = target_ch.get("local_balance")
                        if isinstance(loc_hex, str):
                            loc_ckb = (Decimal(int(loc_hex, 16)) / SHANNONS_PER_CKB).quantize(
                                Decimal("0.01"), rounding=ROUND_HALF_UP
                            )
                            channel_balance_ckb = str(loc_ckb)
                except Exception as exc:
                    logger.debug("Optional list_channels enrichment failed: %s", exc)
                rec.status = "Paid"
                rec.preimage = clean_preimage
                rec.fee_shannons = fee_shannons
                rec.latency_ms = latency_ms
                self._live_payments_count += 1
                return {
                    "status": "Paid",
                    "fiber_mode": "live_fiber_rpc",
                    "payment_hash": clean_hash,
                    "preimage": clean_preimage,
                    "amount_shannons": rec.amount_shannons,
                    "fee_shannons": fee_shannons,
                    "latency_ms": latency_ms,
                    "channel_id": channel_id,
                    "channel_balance_ckb": channel_balance_ckb,
                    "payments_on_channel": self._live_payments_count,
                }

            # Hosted Demo Channel Settlement (deducts from reusable 500 CKB demo channel; sub-cent 0.1% routing fee)
            if rec.status == "Open":
                fee_shannons = max(1000, rec.amount_shannons // 1000)  # 0.00001+ CKB routing fee
                total_debit = rec.amount_shannons + fee_shannons
                if self.demo_balance_shannons < total_debit:
                    # Auto-refill testnet demo channel if judge clicks 20+ times in a row
                    self.demo_balance_shannons = self.demo_initial_shannons
                self.demo_balance_shannons -= total_debit
                self.demo_payments_count += 1
                self.demo_total_fees_shannons += fee_shannons
                rec.status = "Paid"
                rec.fee_shannons = fee_shannons
                rec.latency_ms = max(1, int((time.perf_counter() - t0) * 1000))

            bal_ckb = (Decimal(self.demo_balance_shannons) / SHANNONS_PER_CKB).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            assert rec.preimage is not None
            return {
                "status": "Paid",
                "fiber_mode": "demo_channel_simulator",
                "payment_hash": clean_hash,
                "preimage": rec.preimage,
                "amount_shannons": rec.amount_shannons,
                "fee_shannons": rec.fee_shannons,
                "latency_ms": rec.latency_ms,
                "channel_id": self.demo_channel_id,
                "channel_balance_ckb": str(bal_ckb),
                "payments_on_channel": self.demo_payments_count,
            }

    async def verify_invoice_settled(
        self,
        payment_hash: str,
        expected_shannons: int | None = None,
    ) -> tuple[bool, InvoiceRecord | None]:
        clean_hash = strip_0x(payment_hash)
        rec = self._invoices.get(clean_hash)
        if self.is_live_rpc:
            try:
                res = await self._rpc_call(
                    self.merchant_rpc_url,
                    "get_invoice",
                    [{"payment_hash": f"0x{clean_hash}"}],
                )
                is_paid = str(res.get("status")) == "Paid"
                if is_paid:
                    inv_obj = res.get("invoice") if isinstance(res.get("invoice"), dict) else {}
                    inv_currency = inv_obj.get("currency")
                    if inv_currency is not None and str(inv_currency).lower() != self.currency.lower():
                        return False, rec
                    if expected_shannons is not None:
                        raw_amt = inv_obj.get("amount")
                        if raw_amt is None:
                            return False, rec
                        settled_amt = int(raw_amt, 16) if isinstance(raw_amt, str) else int(raw_amt)
                        if settled_amt < expected_shannons:
                            return False, rec
                if is_paid and rec:
                    rec.status = "Paid"
                return is_paid, rec
            except Exception as exc:
                logger.debug("Live get_invoice verification failed: %s", exc)
                return False, rec

        if rec and rec.status == "Paid":
            if expected_shannons is not None and rec.amount_shannons < expected_shannons:
                return False, rec
            return True, rec
        return False, rec
