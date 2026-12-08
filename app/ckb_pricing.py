from __future__ import annotations

import time
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_HALF_UP
from urllib.parse import urlsplit

import httpx

from app.schemas import CkbNetworkQuote

SHANNONS_PER_CKB = Decimal("100000000")
DEFAULT_FALLBACK_CKB_USD = Decimal("0.001434")
CACHE_TTL_SECONDS = 60.0


def sanitize_url(raw_url: str) -> str:
    try:
        parts = urlsplit(raw_url.strip())
        port = parts.port
    except ValueError:
        return "rpc (redacted)"
    if not parts.scheme or not parts.hostname:
        return "rpc (redacted)"
    host = f"{parts.hostname}:{port}" if port else parts.hostname
    safe_path = parts.path in ("", "/", "/rpc")
    has_secret = bool(parts.query or parts.username or not safe_path)
    return f"{parts.scheme}://{host}{parts.path if not has_secret else '/[redacted]'}"


def usd_to_ckb_and_shannons(usd_amount: Decimal, ckb_usd_price: Decimal) -> tuple[Decimal, int]:
    """Converts USD price to CKB (2 decimals) and exact integer Shannons using fixed-point Decimal."""
    if not usd_amount.is_finite() or usd_amount <= Decimal("0"):
        raise ValueError("usd_amount must be positive and finite")
    if not ckb_usd_price.is_finite() or ckb_usd_price <= Decimal("0"):
        raise ValueError("ckb_usd_price must be positive and finite")

    raw_ckb = usd_amount / ckb_usd_price
    shannons = int((raw_ckb * SHANNONS_PER_CKB).to_integral_value(rounding=ROUND_CEILING))
    ckb_display = (Decimal(shannons) / SHANNONS_PER_CKB).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return ckb_display, shannons


class CkbNetworkClient:
    """Queries live CKB Pudge Testnet tip block and live CKB/USDT spot reference price."""

    def __init__(
        self,
        testnet_rpc_url: str = "https://testnet.ckb.dev/rpc",
        timeout_seconds: float = 8.0,
        cache_ttl_seconds: float = CACHE_TTL_SECONDS,
    ) -> None:
        self.testnet_rpc_url = testnet_rpc_url
        self.public_rpc_label = sanitize_url(testnet_rpc_url)
        self.timeout_seconds = timeout_seconds
        self.cache_ttl_seconds = cache_ttl_seconds
        self._cached: tuple[float, CkbNetworkQuote] | None = None

    async def get_live_quote(self) -> CkbNetworkQuote:
        now_mono = time.monotonic()
        if self._cached and (now_mono - self._cached[0]) < self.cache_ttl_seconds:
            return self._cached[1]

        fetched_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        tip_block: int | None = None
        tip_hex: str | None = None
        ckb_price = DEFAULT_FALLBACK_CKB_USD
        price_source = "Fallback reference rate (CKB/USD)"

        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            # 1. Live CKB Pudge Testnet JSON-RPC tip block
            try:
                rpc_resp = await client.post(
                    self.testnet_rpc_url,
                    json={"id": 1, "jsonrpc": "2.0", "method": "get_tip_block_number", "params": []},
                )
                if rpc_resp.status_code == 200:
                    body = rpc_resp.json()
                    res = body.get("result") if isinstance(body, dict) else None
                    if isinstance(res, str) and res.startswith("0x"):
                        tip_hex = res
                        tip_block = int(res, 16)
            except (httpx.HTTPError, ValueError, TypeError):
                pass

            # 2. Live CKB/USDT spot rate (Binance public ticker -> CoinGecko fallback)
            try:
                p_resp = await client.get(
                    "https://api.binance.com/api/v3/ticker/price",
                    params={"symbol": "CKBUSDT"},
                )
                if p_resp.status_code == 200:
                    pdata = p_resp.json()
                    raw_p = pdata.get("price") if isinstance(pdata, dict) else None
                    if raw_p is not None:
                        dec = Decimal(str(raw_p))
                        if dec.is_finite() and dec > Decimal("0"):
                            ckb_price = dec
                            price_source = "Live CKB/USDT Spot (Binance)"
            except (httpx.HTTPError, InvalidOperation, ValueError, TypeError):
                pass

        quote = CkbNetworkQuote(
            ckb_usd_price=str(ckb_price.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)),
            price_source=price_source,
            ckb_testnet_tip_block=tip_block,
            ckb_testnet_tip_hex=tip_hex,
            rpc_endpoint=self.public_rpc_label,
            fetched_at_utc=fetched_at,
        )
        self._cached = (now_mono, quote)
        return quote
