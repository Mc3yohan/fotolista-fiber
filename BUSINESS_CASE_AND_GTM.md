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
- Indonesia closed 2024 with **35.9 million+ QRIS merchants** (Bank Indonesia), proving massive micro-merchant comfort with instant QR-based digital payments.
- Fashion, hijab, batik, and craft UMKM sellers in **Bandung, Jakarta, and Surabaya** share the exact same behavior: daily WhatsApp/Instagram catalog drops, high price sensitivity to USD monthly SaaS subscriptions, and instant adoption of pay-per-use mobile tools.
- FotoLista ships **trilingual from Day 1 (`EN | ES | Bahasa Indonesia`)** with a Bandung UMKM preset (`Rp 285.000` / Warm Boutique backdrop).

---

## 3. Why Only Nervos Fiber Network Makes Unit Economics Work

| Payment Rail | Checkout Amount | Rail Fee | Net Kept by FotoLista | Viable? |
| :--- | :--- | :--- | :--- | :--- |
| **Credit Card / Stripe** | `$0.05` | `$0.30 + 2.9%` (`$0.301`) | **`-$0.251` (Loss)** | **NO (600% fee)** |
| **Credit Card / Stripe** | `$0.005` | `$0.30 + 2.9%` (`$0.300`) | **`-$0.295` (Loss)** | **NO (6,000% fee)** |
| **Typical L1 Blockchain** | `$0.05` | `$0.10–$1.50` gas + block wait | **Negative** | **NO** |
| **Nervos Fiber Network (Reused Channel + L402)** | **`$0.05`** (`~35 CKB`) | **`<$0.0001`** (`~0.03 CKB`) | **`$0.0499` (`99.8%`)** | **YES (Instant)** |
| **Nervos Fiber Network (Sub-Cent Tier)** | **`$0.005`** (`~3.5 CKB`) | **`<$0.00001`** | **`$0.00499` (`99.8%`)** | **YES (Instant)** |

**Key Fiber Insight:** A merchant tops up ONE channel (`$1–$5` in CKB or RGB++ stablecoin) once per month and executes **20 to 100+ instant photo exports** with sub-second finality, zero login password friction, and cryptographic proof-of-payment (`L402`) that survives flaky mobile 4G reconnects without double charging.

---

## 4. Credible 3-Step Go-To-Market & User Acquisition Strategy

1. **Step 1 — Caracas WhatsApp Reseller Pilot (Weeks 1–2):**
   - Recruit 10 active footwear & apparel resellers across 2 Caracas wholesale WhatsApp groups.
   - Benchmark their current time-to-publish per product and catalog click-through rate.
   - Measure real willingness-to-pay via a frictionless local top-up bridge (Pago Móvil / USDT -> pre-funded Hosted Fiber LSP channel so resellers never manage seed phrases).
   - **Target Proof KPI:** 5 paying resellers, >=3 returning with a second weekly inventory drop.
2. **Step 2 — Organic WhatsApp Viral Loop (Weeks 3–6):**
   - Free previews include a subtle *"Made with FotoLista — $0.05/photo"* badge; paying resellers unlock watermark-free exports and earn **5 free HD export credits** for every reseller they refer via a single WhatsApp share link.
3. **Step 3 — Bandung UMKM & Hosted LSP Scale (Months 2–4):**
   - Partner with one Bandung UMKM fashion community admin to launch the **Bahasa Indonesia** landing flow with QRIS-to-Fiber Hosted LSP top-ups (`fiber-lsp-sdk` + RGB++ stablecoin channels so merchant balances stay pegged to IDR/USD without CKB price volatility).

---

## 5. Technical & Product Roadmap (Post-Hackathon)

- **Month 1:** Hosted Fiber LSP integration (`fiber-lsp-sdk` v0.11+) + RGB++ USD/IDR stablecoin channel settlement (removing CKB volatility for non-crypto merchants).
- **Month 2:** GPU-accelerated background removal & garment-on-model enhancement microservice (still priced at `$0.05–$0.15` pay-per-export over L402).
- **Month 3:** Native WhatsApp Bot intake — resellers simply forward raw photos to FotoLista's WhatsApp Business number and receive studio-ready catalog images back in 5 seconds, debited automatically from their Fiber channel.
