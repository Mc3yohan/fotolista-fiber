[English](README.md) | [Español](README.es.md) | [Business Case & GTM](BUSINESS_CASE_AND_GTM.md)

# FotoLista — Estudio de Catálogo WhatsApp sobre Nervos Fiber Network (L402)

[![CI](https://github.com/Mc3yohan/fotolista-fiber/actions/workflows/ci.yml/badge.svg)](https://github.com/Mc3yohan/fotolista-fiber/actions/workflows/ci.yml)

**Convierte fotos de celular en tarjetas listas para catálogo o estado de WhatsApp por `USD 0.05` por exportación HD (o `USD 0.005` en miniatura sub-centavo), sin tarjeta internacional ni suscripción mensual.**

Construido desde cero en diciembre de 2026 para **Show Me the Use Case: Fiber Network Product Hackathon**.

## Cómo usa Nervos Fiber Network y CKB
- **Protocolo HTTP `402` (`L402`) real:** `GET /api/jobs/{id}/export` responde `402 Payment Required` con `WWW-Authenticate: L402 macaroon="...", invoice="..."`, código QR y conversión determinista `Decimal` de USD a CKB/Shannons.
- **Verificación criptográfica server-side:** macaroons firmados con `HMAC-SHA256` ligados al pedido y validación `SHA-256(preimage) == payment_hash` más verificación de estado `Paid`.
- **Recuperación móvil sin doble cobro:** si falla el 4G tras pagar, reenviar el mismo encabezado `L402` recupera la foto HD sin cobrar dos veces.
- **Integración dual honesta:** consulta en vivo el bloque actual de **CKB Pudge Testnet** (`https://testnet.ckb.dev/rpc`) y el precio `CKB/USDT`; soporta nodos reales `fnn` (`new_invoice`, `get_invoice`, `send_payment`, `node_info`) vía `.env` y modo `demo_channel_simulator` claramente etiquetado para pruebas públicas en web sin nodo local.

## Ejecución Rápida
```bash
cp .env.example .env
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```
Pruebas:
```bash
python -m unittest discover -s tests -v
```
