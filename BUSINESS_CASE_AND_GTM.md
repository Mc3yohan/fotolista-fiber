# FotoLista — Business Case, Market Research & Go-To-Market Plan

*Prepared for Show Me the Use Case: Nervos Fiber Network Product Hackathon (Nervos Community Catalyst · BlockDev · BRI Venture · MDI Venture).*

---

## 1. Executive Summary

**FotoLista** is a mobile-first WhatsApp Catalog photo studio where micro-merchants pay **`$0.05` per watermark-free HD export** (and **`$0.005`** for lightweight thumbnails) over a reusable **Nervos Fiber Network** payment channel (`HTTP 402 / L402`), instead of paying `$12–$20/month` international credit-card SaaS subscriptions.

## 2. Target Audience & Verified Market Pain

### Beachhead Market: Venezuelan & LATAM WhatsApp Fashion Resellers
- **Who:** Independent clothing, footwear, and beauty resellers posting **10–50 new items/week** across WhatsApp Business Catalogs and WhatsApp Status.
- **Current Friction:** Resellers photograph inventory on beds or cluttered tables, then either post low-converting raw photos, manually crop in ad-heavy free apps, or get blocked from Photoroom Pro / Canva Pro (`$12–$20/mo`) because international credit cards are scarce or carry steep FX markups.
- **Willingness to Pay:** A reseller posting 25 items/week spends **`$1.25/week` (`$5.00/month`)** at `$0.05/photo` — **75% cheaper** than a `$20/month` SaaS subscription, with **zero commitment** during slow weeks.

### High-Scale Expansion Market: Indonesian UMKM Social Commerce
- Indonesia closed 2024 with **35.9 million+ QRIS merchants** (*Bank Indonesia Payment System Report 2024*, Q4 2024 QRIS statistics), proving massive micro-merchant comfort with instant QR-based digital payments.
- Fashion, hijab, batik, and craft UMKM sellers in **Bandung, Jakarta, and Surabaya** share the exact same behavior: daily WhatsApp/Instagram catalog drops, high price sensitivity to USD monthly SaaS subscriptions, and instant adoption of pay-per-use mobile tools.
- FotoLista ships **trilingual from Day 1 (`EN | ES | Bahasa Indonesia`)** with a Bandung UMKM preset (`Rp 285.000` / Warm Boutique theme).

### TAM / SAM / SOM Estimates & Explicit Assumptions

| Tier | Scope & Assumptions | Annual Revenue Potential |
| :--- | :--- | :--- |
| **TAM** | ~45M WhatsApp/social micro-merchants across LATAM + Indonesia (35.9M+ Indonesian QRIS merchants + ~9M active LATAM WhatsApp Business sellers), assuming 30% need catalog photos (~13.5M) × 120 exports/yr × `$0.05` | **`$81M / year`** |
| **SAM** | ~1.8M active fashion, footwear, beauty & craft resellers in Venezuela, Colombia, Mexico, and Indonesia (Java) posting weekly catalog drops without international credit-card SaaS subscriptions × 120 exports/yr × `$0.05` | **`$10.8M / year`** |
| **SOM (18-Month Target)** | 15,000 active paying resellers acquired via Caracas + Bandung WhatsApp reseller groups & free-preview referral loop (avg. 80 HD exports/yr = `$4.00/reseller/yr`, plus `$0.10–$0.15` optional GPU presets in Month 2+) | **`$60K–$120K ARR`** |

### Competition & Why FotoLista Wins
- **Photoroom Pro / Canva Pro (`$12–$20/mo`):** Great editing suites, but locked behind recurring international credit cards and priced 3×–4× higher than an occasional reseller's monthly usage (`$1.25/wk` pay-as-you-go).
- **Free ad-supported mobile editors (PicsArt, InShot):** Cluttered mobile workflows, low-res outputs, forced watermarks unless subscribed, and slow per-item cropping without standardized WhatsApp price/handle framing.
- **Defensibility:** Distribution inside LATAM/UMKM WhatsApp seller networks, zero-signup L402 pay-per-export economics that card-based incumbents cannot copy without losing `$0.25+` per transaction on Stripe minimums, and future native WhatsApp Bot intake over hosted Fiber channels.

### Security, Regulation & Key Risks (With Safeguards)
1. **L402 Payment Integrity & Underpayment Risk:** Mitigated via HMAC-SHA256 macaroons bound to `(job_id, tier, payment_hash, amount_shannons, expiry)`, server-side `SHA-256(preimage) == payment_hash`, and `get_invoice` verifying `Paid` + `settled_amt >= expected_shannons`.
2. **Non-Custodial Boundary:** In live RPC mode (`FIBER_MERCHANT_RPC_URL` set), server-side `/api/fiber/demo-pay` returns `403` by default so external visitors cannot spend the merchant's channel balance; no user private keys are stored on the server.
3. **Upload / DoS / Memory Exhaustion Risk:** Hard upload size limit (`8 MB`), Pillow `Image.verify()`, image downscaling (`<=1400 px`), bounded LRU memory caches (`40` jobs / `100` receipts / `12` HD renders), and CSV formula neutralization.
4. **Jurisdictional & Fiat-Bridge Compliance (Venezuela / Indonesia):** FotoLista v1 is non-custodial software accepting CKB/Fiber testnet/mainnet payments directly. When launching fiat top-ups (Month 1–2 Hosted LSP), fiat collection will run strictly through **licensed local payment aggregators** (Bank Indonesia-licensed QRIS PSPs in Indonesia; compliant local partners/P2P rails in LATAM), with legal/compliance review prior to custodial balance handling.
5. **CKB Volatility Risk:** Addressed on the Month 1 roadmap by settling Hosted LSP merchant channels in **RGB++ USD/IDR stablecoins** instead of unhedged CKB.

---

## 3. Why Only Nervos Fiber Network Makes Unit Economics Work

| Payment Rail | Checkout Amount | Rail Fee | Net Kept by FotoLista | Viable? |
| :--- | :--- | :--- | :--- | :--- |
| **Credit Card / Stripe** | `$0.05` | `$0.30 + 2.9%` (`$0.301`) | **`-$0.251` (Loss)** | **NO (600% fee)** |
| **Credit Card / Stripe** | `$0.005` | `$0.30 + 2.9%` (`$0.300`) | **`-$0.295` (Loss)** | **NO (6,000% fee)** |
| **Typical L1 Blockchain** | `$0.05` | `$0.10–$1.50` gas + block wait | **Negative** | **NO** |
| **Nervos Fiber Network (Reused Channel + L402)** | **`$0.05`** (`~35 CKB`) | **`<$0.0001`** (`~0.03 CKB`) | **`$0.0499` (`99.8%`)** | **YES (Instant)** |
| **Nervos Fiber Network (Sub-Cent Tier)** | **`$0.005`** (`~3.5 CKB`) | **`<$0.00001`** | **`$0.00499` (`99.8%`)** | **YES (Instant)** |

### Non-Crypto Merchant Onboarding & Channel Bootstrap Math (Solving the Cold-Start Problem)
Asking an unbanked Caracas or Bandung reseller to buy CKB on an exchange, install a node, and lock a minimum L1 funding cell would kill conversion. FotoLista solves this with a **Hosted Fiber LSP Channel Sponsorship** model (Post-Hackathon Month 1):
1. **Local Fiat/Stablecoin Top-Up:** Reseller tops up a prepaid **$2.00 – $5.00 balance** (40–100 HD exports) via **Pago Móvil / Binance P2P USDT** in Venezuela or a **Bank Indonesia-licensed QRIS payment aggregator** in Indonesia.
2. **Amortized Single L1 Channel Open (CKB State-Capacity Accounting):** The Hosted LSP opens **one** Fiber channel per active reseller using **xUDT** stablecoin liquidity (the CKB asset standard routed by Fiber's `udt_type_script`, onto which RGB++ USD/IDR stablecoins leap to eliminate CKB price volatility). Each channel open pays **`<$0.002`** in L1 TX fees and locks **~142–200 CKB (~$0.25–$0.30) of refundable state-capacity working capital** per xUDT funding cell — fully recovered by the LSP when an inactive channel is closed, keeping net onboarding cost below **`0.1%`** of volume across 40–100+ exports.
3. **Why Fiber Network Instead of a Centralized Postgres Credits Table?**
   - **Zero-account, wallet-native L402 API:** Any Fiber wallet, external WhatsApp Bot, or AI reseller agent can pay `$0.05` or `$0.005` per photo via standard HTTP 402 with zero registration, zero custodial balance lock-in, and cryptographic proof-of-payment (`SHA-256` preimage).
   - **Cross-border unbanked self-custody:** Venezuelan & global crypto-native resellers pay directly from self-custodial Fiber channels with zero card networks or chargebacks.
   - **Reusable multi-app balance:** A reseller's single Fiber channel works across FotoLista and any other Fiber-enabled commerce tool, instead of trapping `$5` inside disconnected SaaS silos.
4. **Zero-GPU Margin Discipline (`~99%` Direct L402 / `~95–98%` QRIS-Bridged):** FotoLista v1 intentionally runs pure CPU optical color grading, portrait DoF, and catalog card framing (<200 ms/image on commodity CPU), earning **`~99%` gross margin on direct Fiber L402 payments** (and **`~95–98%`** on QRIS-bridged top-ups after 0.3%–0.7% Bank Indonesia QRIS MDR + hosting) — reserving higher-ticket GPU background-removal / try-on presets (`$0.10–$0.15`) for Month 2 once channel liquidity is proven.

---

## 4. Credible 3-Step Go-To-Market & Post-Hackathon Validation Targets

> *Note: The milestones below are post-hackathon user-validation targets, not already-completed pilot figures.*

1. **Step 1 — Caracas WhatsApp Reseller Pilot (Weeks 1–2 Post-Hackathon):**
   - Recruit 10 active footwear & apparel resellers across 2 Caracas wholesale WhatsApp groups.
   - Benchmark their current time-to-publish per product and catalog click-through rate.
   - Measure real willingness-to-pay via a frictionless local top-up bridge (Pago Móvil / USDT -> pre-funded Hosted Fiber LSP channel so resellers never manage seed phrases).
   - **Validation Target KPI:** 5 paying resellers, >=3 returning with a second weekly inventory drop.
2. **Step 2 — Organic WhatsApp Viral Loop (Weeks 3–6 Post-Hackathon, Planned Feature):**
   - Today's free previews carry a diagonal preview watermark (`FotoLista PREVIEW · Unlock HD $0.05 via Fiber L402`); in Month 1 we will add an optional shareable referral footer awarding **5 free HD export credits** for every reseller referred via WhatsApp.
3. **Step 3 — Bandung UMKM & Hosted LSP Scale (Months 2–4):**
   - Partner with one Bandung UMKM fashion community admin to launch the **Bahasa Indonesia** landing flow with QRIS-to-Fiber Hosted LSP top-ups (`fiber-lsp-sdk` + **xUDT / RGB++** stablecoin channels so merchant balances stay pegged to IDR/USD without CKB price volatility).

---

## 5. Technical & Product Roadmap (Post-Hackathon)

- **Month 1:** Hosted Fiber LSP integration (`fiber-lsp-sdk` v0.11+) + **xUDT / RGB++** USD/IDR stablecoin channel settlement (removing CKB volatility for non-crypto merchants).
- **Month 2:** GPU-accelerated background removal & garment-on-model enhancement microservice (still priced at `$0.05–$0.15` pay-per-export over L402).
- **Month 3:** Native WhatsApp Bot intake — resellers simply forward raw photos to FotoLista's WhatsApp Business number and receive studio-ready catalog images back in 5 seconds, debited automatically from their Fiber channel.
