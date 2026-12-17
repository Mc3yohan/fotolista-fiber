from __future__ import annotations

import asyncio
import csv
import hmac
import io
import secrets
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, Header, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response

from app.ckb_pricing import CkbNetworkClient, SHANNONS_PER_CKB, usd_to_ckb_and_shannons
from app.config import Settings, load_settings
from app.fiber_client import FiberPaymentClient
from app.l402 import L402MacaroonService, MacaroonClaims, compute_receipt_digest
from app.schemas import (
    CropMode,
    DemoPayRequest,
    DemoPayResponse,
    ExportFormat,
    ExportReceipt,
    JobCreateResponse,
    L402ChallengeBody,
    LayoutMode,
    PricingTier,
    StudioTheme,
)
from app.studio import (
    MAX_UPLOAD_BYTES,
    SAMPLE_CATALOG,
    generate_sample_raw_photo,
    make_original_preview,
    make_qr_data_url,
    make_sample_thumbnail_webp,
    normalize_upload_bytes,
    render_studio_catalog_image,
    to_data_url_jpeg,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"
MAX_JOBS = 80
MAX_RECEIPTS = 100
MAX_CACHED_HD = 12
CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _csv_safe(value: Any) -> str:
    text = str(value)
    if text and text[0] in CSV_FORMULA_PREFIXES:
        return "'" + text
    return text


async def _read_bounded_upload(upload: UploadFile, max_bytes: int = MAX_UPLOAD_BYTES) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(65536)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"Uploaded image exceeds {max_bytes // (1024 * 1024)} MB size limit.",
            )
        chunks.append(chunk)
    return b"".join(chunks)


@dataclass
class PhotoJob:
    job_id: str
    raw_bytes: bytes
    product_title: str
    price_label: str
    store_handle: str
    theme: StudioTheme
    export_format: ExportFormat
    created_at_utc: str
    crop_mode: CropMode = "fill"
    layout_mode: LayoutMode = "card"
    enhance_strength: int = 75
    bokeh_strength: int = 55


def create_app(
    *,
    settings: Settings | None = None,
    ckb_client: CkbNetworkClient | None = None,
    fiber_client: FiberPaymentClient | None = None,
) -> FastAPI:
    cfg = settings or load_settings()
    ckb = ckb_client or CkbNetworkClient(
        testnet_rpc_url=cfg.ckb_testnet_rpc_url,
        timeout_seconds=cfg.http_timeout_seconds,
    )
    fiber = fiber_client or FiberPaymentClient(
        merchant_rpc_url=cfg.fiber_merchant_rpc_url,
        buyer_rpc_url=cfg.fiber_buyer_rpc_url,
        currency=cfg.fiber_currency,
        timeout_seconds=cfg.http_timeout_seconds,
        demo_initial_ckb=cfg.demo_channel_initial_ckb,
    )
    macaroons = L402MacaroonService(cfg.l402_root_secret)

    jobs_store: OrderedDict[str, PhotoJob] = OrderedDict()
    invoiced_job_ids: set[str] = set()
    receipts_store: OrderedDict[str, ExportReceipt] = OrderedDict()
    hd_image_cache: OrderedDict[str, str] = OrderedDict()
    # Map (job_id, tier, payment_hash) -> receipt_id to prove idempotent recovery with zero double charge
    settled_index: dict[tuple[str, str, str], str] = {}
    settlement_lock = asyncio.Lock()

    app = FastAPI(
        title="FotoLista · Fiber Network L402 Photo Studio",
        version="1.2.0",
        description=(
            "Pay-per-export ($0.05 HD / $0.005 sub-cent thumb) WhatsApp Catalog photo studio "
            "for LATAM & Indonesian UMKM social resellers, powered by Nervos Fiber Network L402."
        ),
    )

    def _put_job(job: PhotoJob) -> None:
        jobs_store[job.job_id] = job
        jobs_store.move_to_end(job.job_id)
        while len(jobs_store) > MAX_JOBS:
            # Prefer evicting untouched preview jobs ahead of invoiced/paid jobs
            victim = next((jid for jid in jobs_store if jid not in invoiced_job_ids), None)
            if victim is not None:
                jobs_store.pop(victim, None)
            else:
                evicted_id, _ = jobs_store.popitem(last=False)
                invoiced_job_ids.discard(evicted_id)

    def _put_hd_cache(receipt_id: str, hd_b64: str) -> None:
        hd_image_cache[receipt_id] = hd_b64
        hd_image_cache.move_to_end(receipt_id)
        while len(hd_image_cache) > MAX_CACHED_HD:
            hd_image_cache.popitem(last=False)

    def _put_receipt(rcpt: ExportReceipt, hd_b64: str) -> None:
        compact = rcpt.model_copy(update={"hd_image_b64": ""})
        receipts_store[compact.receipt_id] = compact
        receipts_store.move_to_end(compact.receipt_id)
        _put_hd_cache(compact.receipt_id, hd_b64)
        while len(receipts_store) > MAX_RECEIPTS:
            old_id, _ = receipts_store.popitem(last=False)
            hd_image_cache.pop(old_id, None)
            stale_keys = [k for k, v in settled_index.items() if v == old_id]
            for k in stale_keys:
                settled_index.pop(k, None)

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/favicon.ico", include_in_schema=False)
    async def favicon() -> Response:
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
            '<rect width="32" height="32" rx="8" fill="#166534"/>'
            '<text x="16" y="21.5" text-anchor="middle" font-family="system-ui,sans-serif" '
            'font-size="14" font-weight="800" fill="#FFFFFF">FL</text></svg>'
        )
        return Response(content=svg, media_type="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})

    @app.get("/healthz", include_in_schema=False)
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        quote = await ckb.get_live_quote()
        node = await fiber.get_node_status()
        # Browser one-click demo pay button is ONLY shown in simulator mode;
        # live mode always uses external Fiber wallet preimage verification in the browser
        # (X-Demo-Buyer-Token remains available for authenticated CLI/headless scripts).
        node["server_buyer_demo_enabled"] = not fiber.is_live_rpc
        return {
            "status": "ok",
            "app": "FotoLista · Fiber Network L402",
            "ckb_network": quote.model_dump(mode="json"),
            "fiber": node,
            "pricing_usd": {
                "hd_export": str(cfg.standard_export_usd),
                "subcent_thumb": str(cfg.micro_export_usd),
            },
        }

    @app.get("/api/samples")
    async def list_samples() -> dict[str, Any]:
        return {"samples": list(SAMPLE_CATALOG.values())}

    @app.get("/api/samples/{sample_id}/thumb", include_in_schema=False)
    async def sample_thumbnail(sample_id: str) -> Response:
        if sample_id not in SAMPLE_CATALOG:
            raise HTTPException(status_code=404, detail="Unknown sample")
        thumb_bytes = await asyncio.to_thread(make_sample_thumbnail_webp, sample_id)
        return Response(
            content=thumb_bytes,
            media_type="image/webp",
            headers={"Cache-Control": "public, max-age=86400"},
        )

    @app.post("/api/jobs", response_model=JobCreateResponse)
    async def create_photo_job(
        product_title: str = Form(default=""),
        price_label: str = Form(default=""),
        store_handle: str = Form(default=""),
        theme: StudioTheme = Form(default="white_studio"),
        export_format: ExportFormat = Form(default="catalog_1x1"),
        crop_mode: CropMode = Form(default="fill"),
        layout_mode: LayoutMode = Form(default="card"),
        enhance_strength: int = Form(default=75),
        bokeh_strength: int = Form(default=55),
        sample_id: str | None = Form(default=None),
        file: UploadFile | None = File(default=None),
    ) -> JobCreateResponse:
        enhance_clamped = max(0, min(100, enhance_strength))
        bokeh_clamped = max(0, min(100, bokeh_strength))
        if file is not None:
            raw_bytes = await _read_bounded_upload(file)
        elif sample_id and sample_id in SAMPLE_CATALOG:
            raw_bytes = generate_sample_raw_photo(sample_id)
        else:
            raw_bytes = generate_sample_raw_photo("sneaker_ccs")

        clean_title = " ".join(product_title.split())[:40]
        clean_price = " ".join(price_label.split())[:20]
        clean_handle = " ".join(store_handle.split())[:32]
        has_text = bool(clean_title or clean_price or clean_handle)

        try:
            normalized_bytes = await asyncio.to_thread(normalize_upload_bytes, raw_bytes)
            orig_preview, studio_preview = await asyncio.gather(
                asyncio.to_thread(
                    make_original_preview,
                    normalized_bytes,
                    export_format=export_format,
                    crop_mode=crop_mode,
                    layout_mode=layout_mode,
                    has_text=has_text,
                ),
                asyncio.to_thread(
                    render_studio_catalog_image,
                    normalized_bytes,
                    product_title=clean_title,
                    price_label=clean_price,
                    store_handle=clean_handle,
                    theme=theme,
                    export_format=export_format,
                    watermarked=True,
                    crop_mode=crop_mode,
                    layout_mode=layout_mode,
                    enhance_strength=enhance_clamped,
                    bokeh_strength=bokeh_clamped,
                ),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        quote = await ckb.get_live_quote()
        ckb_rate = Decimal(quote.ckb_usd_price)
        std_ckb, std_shannons = usd_to_ckb_and_shannons(cfg.standard_export_usd, ckb_rate)
        mic_ckb, mic_shannons = usd_to_ckb_and_shannons(cfg.micro_export_usd, ckb_rate)

        job_id = f"job_{secrets.token_hex(6)}"
        created_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        job = PhotoJob(
            job_id=job_id,
            raw_bytes=normalized_bytes,
            product_title=clean_title,
            price_label=clean_price,
            store_handle=clean_handle,
            theme=theme,
            export_format=export_format,
            created_at_utc=created_at,
            crop_mode=crop_mode,
            layout_mode=layout_mode,
            enhance_strength=enhance_clamped,
            bokeh_strength=bokeh_clamped,
        )
        _put_job(job)

        return JobCreateResponse(
            job_id=job_id,
            product_title=job.product_title,
            price_label=job.price_label,
            store_handle=job.store_handle,
            theme=theme,
            export_format=export_format,
            crop_mode=crop_mode,
            layout_mode=layout_mode,
            enhance_strength=enhance_clamped,
            bokeh_strength=bokeh_clamped,
            original_preview_b64=to_data_url_jpeg(orig_preview),
            studio_preview_b64=to_data_url_jpeg(studio_preview),
            standard_usd=str(cfg.standard_export_usd),
            standard_ckb=str(std_ckb),
            standard_shannons=std_shannons,
            micro_usd=str(cfg.micro_export_usd),
            micro_ckb=str(mic_ckb),
            micro_shannons=mic_shannons,
            created_at_utc=created_at,
        )

    @app.get("/api/jobs/{job_id}/export")
    async def export_paid_image(
        job_id: str,
        tier: PricingTier = Query(default="hd_export"),
        authorization: str | None = Header(default=None),
    ) -> JSONResponse:
        job = jobs_store.get(job_id)
        usd_price = cfg.standard_export_usd if tier == "hd_export" else cfg.micro_export_usd

        # 1. No Authorization header -> Issue authentic HTTP 402 L402 Payment Challenge
        if not authorization:
            if not job:
                raise HTTPException(status_code=404, detail="Photo job not found or expired")
            quote = await ckb.get_live_quote()
            ckb_rate = Decimal(quote.ckb_usd_price)
            amount_ckb, amount_shannons = usd_to_ckb_and_shannons(usd_price, ckb_rate)
            try:
                inv = await fiber.create_invoice(
                    amount_shannons=amount_shannons,
                    description=f"FotoLista {tier} ({job.job_id}): {job.product_title}",
                    expiry_seconds=cfg.invoice_expiry_seconds,
                )
            except Exception as exc:
                raise HTTPException(
                    status_code=502,
                    detail="Failed to create Fiber Network invoice from configured fnn RPC node.",
                ) from exc
            invoiced_job_ids.add(job.job_id)
            mac = macaroons.mint(
                MacaroonClaims(
                    job_id=job.job_id,
                    tier=tier,
                    payment_hash=inv.payment_hash,
                    amount_shannons=inv.amount_shannons,
                    expires_at_epoch=inv.expires_at_epoch,
                )
            )
            expires_iso = (
                datetime.fromtimestamp(inv.expires_at_epoch, tz=timezone.utc)
                .isoformat()
                .replace("+00:00", "Z")
            )
            qr_data_url = await asyncio.to_thread(make_qr_data_url, inv.invoice_address)
            body = L402ChallengeBody(
                job_id=job.job_id,
                tier=tier,
                amount_usd=str(usd_price),
                amount_ckb=str(amount_ckb),
                amount_shannons=inv.amount_shannons,
                payment_hash=inv.payment_hash,
                invoice=inv.invoice_address,
                macaroon=mac,
                qr_data_url=qr_data_url,
                expires_at_utc=expires_iso,
                fiber_mode=inv.fiber_mode,
                ckb_testnet_tip_block=quote.ckb_testnet_tip_block,
                stripe_comparison_note=(
                    f"Stripe card minimum ($0.30 + 2.9%) would take >600% of this ${usd_price} export; "
                    "Fiber Network settles off-chain in milliseconds for a fraction of a cent."
                ),
            )
            return JSONResponse(
                status_code=402,
                content=body.model_dump(mode="json"),
                headers={
                    "WWW-Authenticate": f'L402 macaroon="{mac}", invoice="{inv.invoice_address}"',
                    "Cache-Control": "no-store",
                },
            )

        # 2. Verify L402 Authorization: L402 <macaroon>:<preimage>
        ok, claims, err_msg = macaroons.verify_l402_authorization(
            authorization_header=authorization,
            expected_job_id=job_id,
        )
        if not ok or claims is None:
            raise HTTPException(status_code=401, detail=err_msg or "Invalid L402 token")

        if claims.tier != tier:
            raise HTTPException(
                status_code=401,
                detail=f"L402 macaroon tier '{claims.tier}' does not match requested tier '{tier}'",
            )

        settled_ok, inv_rec = await fiber.verify_invoice_settled(
            claims.payment_hash,
            expected_shannons=claims.amount_shannons,
        )
        if not settled_ok:
            raise HTTPException(
                status_code=402,
                detail="Fiber invoice is not settled as Paid yet; complete payment and retry with the preimage.",
            )

        # Guard settlement & idempotent receipt recovery with a lock so concurrent retries never duplicate receipts
        idx_key = (job_id, tier, claims.payment_hash)
        async with settlement_lock:
            if idx_key in settled_index and settled_index[idx_key] in receipts_store:
                existing = receipts_store[settled_index[idx_key]]
                cached_img = hd_image_cache.get(existing.receipt_id)
                if not cached_img:
                    if not job:
                        raise HTTPException(
                            status_code=404,
                            detail="Receipt exists but source image expired from in-memory cache",
                        )
                    re_bytes = await asyncio.to_thread(
                        render_studio_catalog_image,
                        job.raw_bytes,
                        product_title=job.product_title,
                        price_label=job.price_label,
                        store_handle=job.store_handle,
                        theme=job.theme,
                        export_format=job.export_format,
                        watermarked=False,
                        tier=tier,
                        crop_mode=job.crop_mode,
                        layout_mode=job.layout_mode,
                        enhance_strength=job.enhance_strength,
                        bokeh_strength=job.bokeh_strength,
                    )
                    cached_img = to_data_url_jpeg(re_bytes)
                _put_hd_cache(existing.receipt_id, cached_img)
                recovered = existing.model_copy(
                    update={"recovered_without_double_charge": True, "hd_image_b64": cached_img}
                )
                return JSONResponse(
                    status_code=200,
                    content=recovered.model_dump(mode="json"),
                    headers={"X-L402-Receipt-SHA256": recovered.receipt_sha256},
                )

            if not job:
                raise HTTPException(status_code=404, detail="Photo job not found or expired")

            hd_bytes = await asyncio.to_thread(
                render_studio_catalog_image,
                job.raw_bytes,
                product_title=job.product_title,
                price_label=job.price_label,
                store_handle=job.store_handle,
                theme=job.theme,
                export_format=job.export_format,
                watermarked=False,
                tier=tier,
                crop_mode=job.crop_mode,
                layout_mode=job.layout_mode,
                enhance_strength=job.enhance_strength,
                bokeh_strength=job.bokeh_strength,
            )
            hd_b64 = to_data_url_jpeg(hd_bytes)
            settled_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            actual_shannons = inv_rec.amount_shannons if inv_rec else claims.amount_shannons
            actual_ckb = (Decimal(actual_shannons) / SHANNONS_PER_CKB).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            fee_shannons = inv_rec.fee_shannons if inv_rec else 0
            latency_ms = inv_rec.latency_ms if inv_rec else 0
            fiber_mode = inv_rec.fiber_mode if inv_rec else fiber.mode
            cached_tip = ckb.get_cached_tip() if hasattr(ckb, "get_cached_tip") else None
            if cached_tip is None:
                try:
                    cached_tip = (await ckb.get_live_quote()).ckb_testnet_tip_block
                except Exception:
                    cached_tip = None

            canonical = {
                "job_id": job.job_id,
                "tier": tier,
                "product_title": job.product_title,
                "export_format": job.export_format,
                "amount_usd": str(usd_price),
                "amount_ckb": str(actual_ckb),
                "amount_shannons": actual_shannons,
                "fee_shannons": fee_shannons,
                "payment_hash": claims.payment_hash,
                "fiber_mode": fiber_mode,
                "ckb_testnet_tip_block": cached_tip,
                "settled_at_utc": settled_at,
            }
            digest = compute_receipt_digest(canonical)
            receipt_id = f"rcpt_{digest[:16]}"
            ext_tag = "1080x1920" if job.export_format == "status_9x16" else "1080x1080"
            if tier == "subcent_thumb":
                ext_tag = "thumb"

            receipt = ExportReceipt(
                receipt_id=receipt_id,
                receipt_sha256=digest,
                job_id=job.job_id,
                tier=tier,
                product_title=job.product_title,
                export_format=job.export_format,
                amount_usd=str(usd_price),
                amount_ckb=str(actual_ckb),
                amount_shannons=actual_shannons,
                fee_shannons=fee_shannons,
                payment_hash=claims.payment_hash,
                preimage_verified=True,
                macaroon_verified=True,
                fiber_mode=fiber_mode,
                ckb_testnet_tip_block=cached_tip,
                latency_ms=latency_ms,
                recovered_without_double_charge=False,
                settled_at_utc=settled_at,
                hd_image_b64=hd_b64,
                filename=f"fotolista_{job.job_id}_{ext_tag}.jpg",
            )
            _put_receipt(receipt, hd_b64)
            settled_index[idx_key] = receipt_id
            return JSONResponse(
                status_code=200,
                content=receipt.model_dump(mode="json"),
                headers={"X-L402-Receipt-SHA256": receipt.receipt_sha256},
            )

    @app.post("/api/fiber/demo-pay", response_model=DemoPayResponse)
    async def pay_invoice(
        req: DemoPayRequest,
        x_demo_buyer_token: str | None = Header(default=None),
    ) -> DemoPayResponse:
        if req.job_id not in jobs_store:
            raise HTTPException(status_code=404, detail="Job not found")
        if fiber.is_live_rpc:
            if not cfg.enable_server_buyer_demo or not cfg.demo_buyer_token:
                raise HTTPException(
                    status_code=403,
                    detail="Server-side buyer demo payment is disabled in live Fiber RPC mode. Pay the invoice from your own Fiber wallet and submit Authorization: L402 <macaroon>:<preimage>.",
                )
            if not x_demo_buyer_token or not hmac.compare_digest(
                x_demo_buyer_token, cfg.demo_buyer_token
            ):
                raise HTTPException(status_code=403, detail="Invalid X-Demo-Buyer-Token")
        try:
            res = await fiber.pay_invoice_from_buyer(
                invoice_address=req.invoice,
                payment_hash=req.payment_hash,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(
                status_code=502,
                detail="Fiber RPC payment settlement failed; verify node connectivity and channel liquidity.",
            ) from exc

        ckb_amt = (Decimal(res["amount_shannons"]) / SHANNONS_PER_CKB).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        return DemoPayResponse(
            status="Paid",
            fiber_mode=res["fiber_mode"],
            payment_hash=res["payment_hash"],
            preimage=res["preimage"],
            amount_ckb=str(ckb_amt),
            amount_shannons=res["amount_shannons"],
            fee_shannons=res["fee_shannons"],
            latency_ms=res["latency_ms"],
            channel_id=res["channel_id"],
            channel_balance_ckb=res["channel_balance_ckb"],
            payments_on_channel=res["payments_on_channel"],
            paid_at_utc=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        )

    @app.get("/api/ledger")
    async def get_ledger() -> dict[str, Any]:
        node = await fiber.get_node_status()
        rows = [
            {
                "receipt_id": r.receipt_id,
                "job_id": r.job_id,
                "tier": r.tier,
                "product_title": r.product_title,
                "amount_usd": r.amount_usd,
                "amount_ckb": r.amount_ckb,
                "fee_shannons": r.fee_shannons,
                "latency_ms": r.latency_ms,
                "fiber_mode": r.fiber_mode,
                "ckb_testnet_tip_block": r.ckb_testnet_tip_block,
                "settled_at_utc": r.settled_at_utc,
                "receipt_sha256": r.receipt_sha256,
            }
            for r in reversed(receipts_store.values())
        ]
        total_usd = sum((Decimal(r["amount_usd"]) for r in rows), Decimal("0.00"))
        stripe_equiv_fee = (Decimal(len(rows)) * Decimal("0.30")) + (total_usd * Decimal("0.029"))
        return {
            "fiber": node,
            "exports_unlocked": len(rows),
            "total_volume_usd": str(total_usd.quantize(Decimal("0.001"))),
            "equivalent_stripe_min_fees_usd": str(stripe_equiv_fee.quantize(Decimal("0.01"))),
            "receipts": rows[:30],
        }

    @app.get("/api/ledger.csv")
    async def export_ledger_csv() -> PlainTextResponse:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "receipt_id",
                "settled_at_utc",
                "product_title",
                "tier",
                "amount_usd",
                "amount_ckb",
                "fee_shannons",
                "latency_ms",
                "fiber_mode",
                "ckb_testnet_tip_block",
                "receipt_sha256",
            ]
        )
        for r in receipts_store.values():
            writer.writerow(
                [
                    _csv_safe(r.receipt_id),
                    _csv_safe(r.settled_at_utc),
                    _csv_safe(r.product_title),
                    _csv_safe(r.tier),
                    _csv_safe(r.amount_usd),
                    _csv_safe(r.amount_ckb),
                    _csv_safe(r.fee_shannons),
                    _csv_safe(r.latency_ms),
                    _csv_safe(r.fiber_mode),
                    _csv_safe(r.ckb_testnet_tip_block or ""),
                    _csv_safe(r.receipt_sha256),
                ]
            )
        return PlainTextResponse(
            content=buf.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="fotolista_fiber_ledger.csv"'},
        )

    @app.get("/api/receipt/{receipt_id}")
    async def download_receipt_json(receipt_id: str) -> JSONResponse:
        r = receipts_store.get(receipt_id)
        if not r:
            raise HTTPException(status_code=404, detail="Receipt not found")
        payload = r.model_dump(mode="json")
        # Omit large base64 JPEG from audit receipt JSON so it stays compact and inspectable
        payload.pop("hd_image_b64", None)
        return JSONResponse(
            content=payload,
            headers={
                "Content-Disposition": f'attachment; filename="{receipt_id}.json"',
                "X-L402-Receipt-SHA256": r.receipt_sha256,
            },
        )

    return app


app = create_app()
