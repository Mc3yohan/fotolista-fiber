[English](README.md) | [Español](README.es.md) | [Business Case & GTM](BUSINESS_CASE_AND_GTM.md) | [Live `fnn v0.10.1` Testnet Proof](docs/LIVE_FNN_VERIFICATION.md)

# FotoLista — WhatsApp Catalog Photo Studio on Nervos Fiber Network (L402)

[![CI](https://github.com/Mc3yohan/fotolista-fiber/actions/workflows/ci.yml/badge.svg)](https://github.com/Mc3yohan/fotolista-fiber/actions/workflows/ci.yml)

**Turn phone photos into WhatsApp-ready catalog cards for `$0.05` per HD export (or `$0.005` sub-cent thumbnails) — zero `$20/month` credit-card subscription.**

Built from scratch in December 2026 for **Show Me the Use Case: Fiber Network Product Hackathon**.

- **Live Hosted Demo (`Render Free`):** [https://fotolista-fiber.onrender.com](https://fotolista-fiber.onrender.com) *(first load may take ~30–50s if the free container is waking from sleep)*
- **1080p Live-FNN Demo Video (`1m 48s`, Light/Dark UI + two real `fnn v0.10.1` Pudge payments in `13–14 ms` on camera):** [Watch / Download MP4 on GitHub Release `v2.0.0`](https://github.com/Mc3yohan/fotolista-fiber/releases/download/v2.0.0/fotolista_fiber_demo_v3_1080p.mp4)
- **Verified On-Chain 500 CKB Pudge Funding TX:** [View on Nervos Pudge Explorer (`0xdc0953bc...`)](https://pudge.explorer.nervos.org/transaction/0xdc0953bc688676af3b981189b2b6681621627b6e81022b65383f0324fc7d1440)

---

## The Problem & Target Audience

Millions of independent fashion, footwear, and beauty resellers across **Venezuela / Latin America** and **Indonesia (35.9M+ QRIS UMKM merchants)** sell 10–50 products per week directly over WhatsApp Status and WhatsApp Business Catalogs.

- **Pain:** Raw photos shot on dim tables or beds cut conversion. Existing photo-studio apps (Photoroom Pro, Canva Pro, Adobe) lock clean HD exports behind **`$12–$20/month` international credit-card subscriptions** that unbanked or card-restricted social resellers cannot pay — and do not need for occasional batch uploads.
- **Honest v1 Product Scope:** FotoLista v1 intentionally uses a **zero-GPU deterministic color-grading & studio catalog card engine** (Gray-World white balance, adaptive shadow-lift curve, optical portrait DoF bokeh, branded price/WhatsApp footer for `1080×1080` Catalog & `1080×1920` Status cards). That keeps compute cost near zero so **`$0.05/export` earns ~99% gross margin** from Day 1, while GPU AI cutout & garment-on-model presets sit cleanly on the post-hackathon roadmap.
- **Why Credit Cards Fail Here:** Charging `$0.05` on Stripe/cards triggers a `$0.30 + 2.9%` minimum fee (**600%+ fee** — economically impossible). L1 crypto transactions cost more in gas than the photo itself and wait on block confirmations.
- **Why Nervos Fiber Network Solves It:** A reusable Fiber payment channel settles repeated `$0.05` and `$0.005` **HTTP 402 (`L402`)** invoices off-chain in milliseconds for fractions of a cent — with zero user signup, zero recurring subscription, and automatic receipt recovery if mobile 4G drops mid-download.

> See [BUSINESS_CASE_AND_GTM.md](BUSINESS_CASE_AND_GTM.md) for full market research (LATAM + Indonesia UMKM), unit economics, 3-step user acquisition pilot, and 12-month roadmap.

---

## Screenshots

### Live `fnn v0.10.1` CKB Pudge Testnet Channel Proof (`live_fiber_rpc`, `13–34 ms` Real Settlement)
> Verified live against two real `fnn v0.10.1` nodes on CKB Pudge Testnet with a real on-chain `500 CKB` Fiber funding channel ([Explorer TX `0xdc0953bc...`](https://pudge.explorer.nervos.org/transaction/0xdc0953bc688676af3b981189b2b6681621627b6e81022b65383f0324fc7d1440)), real `fibt...` invoices, and **nine** off-chain `$0.05` & `$0.005` settlements in **`13–34 ms`** with **`0` fee** (`13–14 ms` for the 3 Dec 17 v2.0.0 rows displayed below). See [docs/LIVE_FNN_VERIFICATION.md](docs/LIVE_FNN_VERIFICATION.md) for full hashes, preimages, and channel balance proofs.

![FotoLista Live fnn v0.10.1 Proof](assets/live_fnn_v0101_unlocked.png)

### Editorial Light Mode · Direct-Manipulation Before/After Handle + Live HTTP 402 (`L402`) Checkout (`1440×900`)
![FotoLista Desktop L402](assets/desktop_studio_l402.png)

### Dark Mode · Expanded Advanced Studio, Unlocked Clean Export & Collapsible Protocol Inspector Ledger
![FotoLista Unlocked & Ledger](assets/desktop_unlocked_ledger.png)

### Mobile Portrait (`375×812`, `0px` Overflow) — Bahasa Indonesia UMKM Mode
![FotoLista Mobile Bahasa Indonesia](assets/mobile_375_id.png)

---

## How FotoLista Uses Nervos Fiber Network & CKB

1. **Authentic HTTP 402 (`L402`) Protocol Flow:**
   - `POST /api/jobs` processes the uploaded (or sample) phone photo into a studio-graded WhatsApp Catalog (`1080×1080`) or Status (`1080×1920`) preview **for free** with a watermark.
   - `GET /api/jobs/{job_id}/export?tier=hd_export|subcent_thumb` returns **HTTP `402 Payment Required`** with standard `WWW-Authenticate: L402 macaroon="...", invoice="..."`, a scannable QR code, and fixed-point `Decimal` CKB/Shannons pricing (`1 CKB = 10^8 Shannons`).
   - Every macaroon is **HMAC-SHA256 signed** and cryptographically bound to `(job_id, tier, payment_hash, amount_shannons, expiry)`.
   - After Fiber payment settles and releases the 32-byte `preimage`, retrying with `Authorization: L402 <macaroon>:<preimage>` verifies HMAC signature, job/tier binding, expiry, `SHA-256(preimage) == payment_hash`, and Fiber invoice settlement (`get_invoice == Paid`) — returning **HTTP `200 OK`** with the clean HD JPEG and a deterministic `SHA-256` receipt digest.
   - **Mobile Drop-Safe Recovery:** Re-submitting the same `L402` header after a dropped cellular connection returns the already-paid HD export with **zero double charge**.
2. **Official Fiber JSON-RPC v0.10.1 Integration + Live CKB Pudge Testnet:**
   - `app/fiber_client.py` implements official Fiber JSON-RPC methods (`node_info`, `new_invoice`, `get_invoice`, `send_payment`, `get_payment` async polling, `list_channels`) for `Fibt` (Pudge Testnet) channels — verified end-to-end against two live `fnn v0.10.1` nodes ([full proof](docs/LIVE_FNN_VERIFICATION.md)).
   - `app/ckb_pricing.py` queries live **CKB Pudge Testnet RPC** (`https://testnet.ckb.dev/rpc` `get_tip_block_number`) and live `CKB/USD` spot rates (CoinGecko → OKX → Binance) to anchor every invoice in real time.

### Honest Scope Transparency (What Is Live vs Simulated on Public Hosted Demo)

| Component | Status on Public Hosted Interface | Status When Connected to Local `fnn` Nodes |
| :--- | :--- | :--- |
| Studio Image Pipeline (`1080×1080` & `1080×1920` zero-GPU color grading + branded WhatsApp catalog cards) | **100% Live** (real uploads & photographic reseller samples) | **100% Live** |
| HTTP `402` Challenge + HMAC-SHA256 Macaroons + `SHA-256(preimage)` + Amount Verification | **100% Live** | **100% Live** |
| CKB Pudge Testnet Tip Block (`testnet.ckb.dev/rpc`) & `CKB/USD` Spot Rate | **Live Multi-Source Fallback** (CoinGecko → OKX → Binance → static reference; active source exposed in `/api/health`) | **Live Multi-Source Fallback** |
| Idempotent Reconnect Recovery & Reusable Channel Ledger / CSV | **Live (Bounded In-Memory Session)** — recovers within macaroon expiry window (`15 min`) and bounded RAM cache (`80` jobs / `100` receipts / `12` cached HD renders, deterministic re-render on recovery) | **Live (Bounded In-Memory Session)** |
| Fiber Payment Channel Settlement (`send_payment` / `get_invoice`) | **Hosted Demo Channel Simulator** (explicitly badged `Demo Sim` / `demo_channel_simulator`, pre-funded `500 CKB` reusable demo channel because no public shared LSP is hosted) | **100% Live Fiber RPC** when `FIBER_MERCHANT_RPC_URL` is set in `.env` (server-side `/api/fiber/demo-pay` is locked behind `403` by default in live mode so external users pay from their own Fiber wallet and paste their preimage) |

---

## Quick Start

```bash
git clone https://github.com/Mc3yohan/fotolista-fiber.git
cd fotolista-fiber
cp .env.example .env
python -m venv .venv
# Windows: .venv\Scripts\activate | Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000 --env-file .env
```

> `app/config.py` also auto-loads `.env` (without overriding existing OS environment variables) and automatically replaces example `replace-with-*` placeholder secrets with a fresh cryptographic key at boot.

Open `http://127.0.0.1:8000` (switch between **EN**, **ES**, and **ID Bahasa** in the top right).

### Connect Real Nervos Fiber Nodes (`fnn v0.10.1+` on CKB Pudge Testnet)

Set `FIBER_MERCHANT_RPC_URL` (and optionally `FIBER_BUYER_RPC_URL`) in `.env` pointing to your funded local `fnn` testnet RPC endpoints, then restart `uvicorn`. FotoLista automatically switches from `demo_channel_simulator` to `live_fiber_rpc`.

### Run Automated Tests

```bash
python -m pytest -v
# or stdlib runner:
python -m unittest discover -s tests -v
```

### Run with Docker (Non-Root Container)

```bash
docker build -t fotolista-fiber .
docker run --rm -p 8000:8000 --env-file .env fotolista-fiber
```

---

## Team & License

- **Builder:** Víctor Yohan Betancourt Marín (`@Mc3yohan`, Caracas, Venezuela) — Full-Stack & Payment Systems Engineer.
- **License:** [MIT](LICENSE).
