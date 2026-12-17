[English](README.md) | [Español](README.es.md) | [Business Case & GTM](BUSINESS_CASE_AND_GTM.md) | [Prueba Real `fnn v0.10.1` Pudge Testnet](docs/LIVE_FNN_VERIFICATION.md)

# FotoLista — Estudio de Catálogo WhatsApp sobre Nervos Fiber Network (L402)

[![CI](https://github.com/Mc3yohan/fotolista-fiber/actions/workflows/ci.yml/badge.svg)](https://github.com/Mc3yohan/fotolista-fiber/actions/workflows/ci.yml)

**Convierte fotos de celular en tarjetas listas para catálogo o estado de WhatsApp por `USD 0.05` por exportación HD (o `USD 0.005` en miniatura sub-centavo), sin tarjeta internacional ni suscripción mensual.**

Construido desde cero en diciembre de 2026 para **Show Me the Use Case: Fiber Network Product Hackathon**.

## Cómo usa Nervos Fiber Network y CKB
- **Protocolo HTTP `402` (`L402`) real:** `GET /api/jobs/{id}/export` responde `402 Payment Required` con `WWW-Authenticate: L402 macaroon="...", invoice="..."`, código QR y conversión determinista `Decimal` de USD a CKB/Shannons.
- **Verificación criptográfica server-side:** macaroons firmados con `HMAC-SHA256` ligados al pedido y validación `SHA-256(preimage) == payment_hash` más verificación de estado `Paid`.
- **Recuperación móvil sin doble cobro:** si falla el 4G tras pagar, reenviar el mismo encabezado `L402` recupera la foto HD sin cobrar dos veces.
- **Enfoque honesto v1 (cero GPU, ~99% margen bruto):** El motor de estudio v1 ejecuta balance de blancos Gray-World, rescate de sombras, desenfoque óptico retrato y tarjetas de catálogo `1080×1080` y Estado `1080×1920` sin GPU, haciendo viable cobrar `USD 0.05` desde el día 1. El recorte de fondo con IA/GPU queda documentado como hoja de ruta post-hackathon.
- **Demo Público en Vivo (`Render Free`):** [https://fotolista-fiber.onrender.com](https://fotolista-fiber.onrender.com) *(modo Claro/Oscuro editorial, Estudio Avanzado colapsable e Inspector L402)*
- **Video Demo `1080p` en vivo (`1m 48s`, 2 pagos reales `fnn v0.10.1` en `13–14 ms` en cámara):** [Ver / Descargar MP4 en GitHub Release `v2.0.0`](https://github.com/Mc3yohan/fotolista-fiber/releases/download/v2.0.0/fotolista_fiber_demo_v3_1080p.mp4)
- **Integración dual honesta y verificada en vivo:** consulta en vivo el bloque actual de **CKB Pudge Testnet** (`https://testnet.ckb.dev/rpc`) y el precio `CKB/USD` (CoinGecko → OKX → Binance); **probado en vivo con 2 nodos reales `fnn v0.10.1` y canal on-chain de `500 CKB`** ([TX Pudge `0xdc0953bc...`](https://pudge.explorer.nervos.org/transaction/0xdc0953bc688676af3b981189b2b6681621627b6e81022b65383f0324fc7d1440), **9 pagos reales en `13–34 ms`**, ver [docs/LIVE_FNN_VERIFICATION.md](docs/LIVE_FNN_VERIFICATION.md)) y con modo `demo_channel_simulator` claramente etiquetado para pruebas públicas en web sin nodo local.

## Ejecución Rápida
```bash
cp .env.example .env
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000 --env-file .env
```
Pruebas:
```bash
python -m unittest discover -s tests -v
```
