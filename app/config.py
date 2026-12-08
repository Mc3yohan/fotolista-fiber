from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Settings:
    l402_root_secret: str
    fiber_merchant_rpc_url: str
    fiber_buyer_rpc_url: str
    fiber_currency: str
    ckb_testnet_rpc_url: str
    standard_export_usd: Decimal
    micro_export_usd: Decimal
    invoice_expiry_seconds: int
    http_timeout_seconds: float
    demo_channel_initial_ckb: Decimal
    enable_server_buyer_demo: bool = False
    demo_buyer_token: str = ""


def load_settings() -> Settings:
    secret = os.getenv("FOTOLISTA_L402_SECRET", "").strip()
    if not secret:
        # Ephemeral strong secret for zero-config local/demo runs; configure in .env for persistent restarts
        secret = secrets.token_hex(32)

    return Settings(
        l402_root_secret=secret,
        fiber_merchant_rpc_url=os.getenv("FIBER_MERCHANT_RPC_URL", "").strip(),
        fiber_buyer_rpc_url=os.getenv("FIBER_BUYER_RPC_URL", "").strip(),
        fiber_currency=os.getenv("FIBER_CURRENCY", "Fibt").strip() or "Fibt",
        ckb_testnet_rpc_url=os.getenv(
            "CKB_TESTNET_RPC_URL", "https://testnet.ckb.dev/rpc"
        ).strip(),
        standard_export_usd=Decimal(os.getenv("STANDARD_EXPORT_USD", "0.05")),
        micro_export_usd=Decimal(os.getenv("MICRO_EXPORT_USD", "0.005")),
        invoice_expiry_seconds=int(os.getenv("INVOICE_EXPIRY_SECONDS", "900")),
        http_timeout_seconds=float(os.getenv("HTTP_TIMEOUT_SECONDS", "10.0")),
        demo_channel_initial_ckb=Decimal(os.getenv("DEMO_CHANNEL_INITIAL_CKB", "500.00")),
        enable_server_buyer_demo=os.getenv("FOTOLISTA_ENABLE_SERVER_BUYER_DEMO", "").strip().lower() in {"1", "true", "yes"},
        demo_buyer_token=os.getenv("FOTOLISTA_DEMO_BUYER_TOKEN", "").strip(),
    )
