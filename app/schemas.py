from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


StudioTheme = Literal["white_studio", "warm_boutique", "dark_oled", "mint_umkm"]
ExportFormat = Literal["catalog_1x1", "status_9x16"]
PricingTier = Literal["hd_export", "subcent_thumb"]
CropMode = Literal["fill", "fit"]
LayoutMode = Literal["card", "photo_only"]


class CkbNetworkQuote(BaseModel):
    ckb_usd_price: str
    price_source: str
    ckb_testnet_tip_block: int | None
    ckb_testnet_tip_hex: str | None
    rpc_endpoint: str
    fetched_at_utc: str


class JobCreateResponse(BaseModel):
    job_id: str
    product_title: str
    price_label: str
    store_handle: str
    theme: StudioTheme
    export_format: ExportFormat
    crop_mode: CropMode = "fill"
    layout_mode: LayoutMode = "card"
    enhance_strength: int = 75
    bokeh_strength: int = 55
    original_preview_b64: str
    studio_preview_b64: str
    standard_usd: str
    standard_ckb: str
    standard_shannons: int
    micro_usd: str
    micro_ckb: str
    micro_shannons: int
    created_at_utc: str


class L402ChallengeBody(BaseModel):
    error: str = "payment_required"
    protocol: str = "L402"
    job_id: str
    tier: PricingTier
    amount_usd: str
    amount_ckb: str
    amount_shannons: int
    payment_hash: str
    invoice: str
    macaroon: str
    qr_data_url: str
    expires_at_utc: str
    fiber_mode: Literal["live_fiber_rpc", "demo_channel_simulator"]
    ckb_testnet_tip_block: int | None
    stripe_comparison_note: str


class DemoPayRequest(BaseModel):
    job_id: str = Field(..., min_length=6, max_length=64)
    invoice: str = Field(..., min_length=12, max_length=2048)
    payment_hash: str = Field(..., min_length=64, max_length=66)


class DemoPayResponse(BaseModel):
    status: Literal["Paid"]
    fiber_mode: Literal["live_fiber_rpc", "demo_channel_simulator"]
    payment_hash: str
    preimage: str
    amount_ckb: str
    amount_shannons: int
    fee_shannons: int
    latency_ms: int
    channel_id: str
    channel_balance_ckb: str
    payments_on_channel: int
    paid_at_utc: str


class ExportReceipt(BaseModel):
    receipt_id: str
    receipt_sha256: str
    job_id: str
    tier: PricingTier
    product_title: str
    export_format: ExportFormat
    amount_usd: str
    amount_ckb: str
    amount_shannons: int
    fee_shannons: int
    payment_hash: str
    preimage_verified: bool
    macaroon_verified: bool
    fiber_mode: Literal["live_fiber_rpc", "demo_channel_simulator"]
    ckb_testnet_tip_block: int | None
    latency_ms: int
    recovered_without_double_charge: bool
    settled_at_utc: str
    hd_image_b64: str
    filename: str
