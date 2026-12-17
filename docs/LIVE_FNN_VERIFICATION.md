# Live Nervos Fiber Network (`fnn v0.10.1`) Verification on CKB Pudge Testnet

This document records end-to-end live testing of **FotoLista** against two real **`fnn v0.10.1`** nodes (`nervosnetwork/fiber` official binary, commit `d9b6bbd 2026-11-14`) connected to the live **CKB Pudge Testnet** (`https://testnet.ckbapp.dev/`, chain hash `0x10639e0895502b5688a6be8cf69460d76541bfa4821629d86d62ba0aae3f9606`) on **December 8 & December 17, 2026**.

## 0. System Architecture & L402 Fiber Settlement Flow

```text
Reseller Phone (EN/ES/ID)         FotoLista FastAPI + Pillow              Merchant fnn v0.10.1 (Pudge)
        |                                     |                                        |
        |-- 1. POST /api/jobs (photo) ------->| Zero-GPU Gray-World + DoF + Card       |
        |<-- Free watermarked preview --------|                                        |
        |                                     |                                        |
        |-- 2. GET /api/jobs/{id}/export ---->| Live CKB Pudge tip + CoinGecko/OKX     |
        |                                     |-- new_invoice(shannons, Fibt) -------->|
        |                                     |<-- real fibt... invoice + pay_hash ----|
        |<-- HTTP 402 + WWW-Authenticate:     |                                        |
        |    L402 macaroon + QR + fibt... ----|                                        |
        |                                     |                                        |
        |== 3. External Buyer fnn v0.10.1 pays fibt... over reused 500 CKB channel ===>| (13-34 ms, 0 fee)
        |<== Reveals 32-byte preimage (SHA-256(preimage) == payment_hash) =============|
        |                                     |                                        |
        |-- 4. GET /export + Auth: L402 ----->| Verify HMAC macaroon + expiry +        |
        |      <macaroon>:<preimage>          | SHA-256(preimage) == payment_hash      |
        |                                     |-- get_invoice(payment_hash) ---------->|
        |                                     |<-- status=Paid, amt>=expected ---------|
        |<-- HTTP 200 OK + Clean 1080px HD ---|                                        |
        |    + SHA-256 Receipt (drop-safe) ---|                                        |
```

---

## 1. Real On-Chain CKB Pudge Testnet Fiber Channel

Two independent `fnn v0.10.1` nodes (`fotolista-merchant` and `fotolista-buyer`) were funded via the official Nervos Pudge Testnet faucet (`10,000 CKB` each), connected peer-to-peer, and opened a real public **`500 CKB`** Fiber payment channel (`open_channel` -> `ChannelReady`):

| Field | Live CKB Pudge Testnet Value |
| :--- | :--- |
| **Fiber Node Binary** | `fnn v0.10.1` (`d9b6bbd 2026-11-14`) |
| **Merchant Node Pubkey** | `03c1e737076f09a83ca79a4b1acbe31caf5809118b8434844f7cd1275c6681fa4e` |
| **Buyer Node Pubkey** | `038022495b7684667d41338d1e7b3797f9b771a8b955e10bc9090ac1a4e5ccf5ef` |
| **Merchant Pudge Address** | `ckt1qzda0cr08m85hc8jlnfp3zer7xulejywt49kt2rr0vthywaa50xwsq2ga92htrf7uphhpqrv7mf3fjvf30h0xcc2z2rny` |
| **Buyer Pudge Address** | `ckt1qzda0cr08m85hc8jlnfp3zer7xulejywt49kt2rr0vthywaa50xwsqwagl2wxxwlgagl0mln85cpphx2qgc6alqx3l6e7` |
| **Fiber Channel ID** | `0xaabc6d316fbe92df2905e912f3da05c907032e5c725dc8faacb3ad08fd19a7e3` |
| **On-Chain Channel Outpoint** | `0xdc0953bc688676af3b981189b2b6681621627b6e81022b65383f0324fc7d144000000000` |
| **Public Pudge Explorer Link** | [View Funding TX on Nervos Pudge Explorer](https://pudge.explorer.nervos.org/transaction/0xdc0953bc688676af3b981189b2b6681621627b6e81022b65383f0324fc7d1440) |
| **Channel State** | `ChannelReady` (`enabled: true`, `is_public: true`) |

---

## 2. Live Off-Chain Fiber Payments Over the Same Reused Channel

All **nine** live off-chain payments below settled over channel `0xaabc6d316fbe92df2905e912f3da05c907032e5c725dc8faacb3ad08fd19a7e3` with **zero L1 gas per photo**, **zero routing fee**, and **`13–34 ms` settlement time** (Dec 8 batch: `16–20 ms`; Dec 17 v1.1 batch: `23–34 ms`; Dec 17 v2.0 editorial studio batch: `13–14 ms`):

| # | Use Case | Amount (`CKB` / Shannons) | Settlement Latency (`created_at` → `last_updated_at`) | Fee | Merchant `get_invoice` | Cryptographic Proof (`SHA-256(preimage) == payment_hash`) |
| :---: | :--- | :--- | :---: | :---: | :---: | :--- |
| **1** | `$0.05` HD Export (`fnn` 2-Node RPC, Dec 8) | `34.80 CKB` (`3,480,000,000`) | **`20 ms`** (`0x1a25673024b` → `0x1a25673025f`) | `0` | `Paid` | Hash `0x44c9c707eda9c18e...442d70f9`<br>Preimage `0xd0f421124bd5ad2e...37d46c97` |
| **2** | `$0.005` Sub-Cent Thumbnail (`fnn` 2-Node RPC, Dec 8) | `3.48 CKB` (`348,000,000`) | **`16 ms`** (`0x1a256730375` → `0x1a256730385`) | `0` | `Paid` | Hash `0x7a15cf33900201ee...8c570275`<br>Preimage `0x3262731333cd8f73...e998743a` |
| **3** | `$0.05` Full Browser UI Non-Custodial L402 Flow (`CKB Tip #23,321,403`, Dec 8) | `34.20 CKB` (`3,419,972,641`) | **`20 ms`** | `0` | `Paid` | Hash `0xafe59c480ecb798a...674121c1`<br>Preimage `0xaafbf45cbd189ff8...60ba584f`<br>Receipt `rcpt_2c5fcfb179008aca` |
| **4** | `$0.05` Live Demo Recording — Caracas Sneaker (`CKB Tip #23,417,339`, Dec 17) | `38.64 CKB` (`3,863,987,636`) | **`34 ms`** | `0` | `Paid` | Hash `0x514dfd183a653fcf...ab19b8b3`<br>Preimage `0xf1f447da43485003...31402a2c` |
| **5** | `$0.005` Live Demo Recording — Bandung Kebaya (`CKB Tip #23,417,344`, Dec 17) | `3.86 CKB` (`385,802,470`) | **`31 ms`** | `0` | `Paid` | Hash `0x19084832ff9142d7...1b361e2d`<br>Preimage `0xbeeb18dd36ffd3d9...610a8867` |
| **6** | `$0.05` Non-Custodial UI Proof Capture (`CKB Tip #23,417,348`, Dec 17) | `38.58 CKB` (`3,858,024,692`) | **`23 ms`** | `0` | `Paid` | Hash `0x18dbb2c8db3ffb2d...ee942402`<br>Preimage `0xa3d24cdb9a9c2d24...80e3e8cc` |
| **7** | `$0.05` v2.0 Live Demo Recording — Caracas Sneaker (`CKB Tip #23,417,655`, Dec 17) | `38.73 CKB` (`3,872,966,693`) | **`13 ms`** | `0` | `Paid` | Hash `0x6e4a429b43620279...`<br>Preimage `0x2b7c14bc7a97a195...` |
| **8** | `$0.005` v2.0 Live Demo Recording — Bandung Kebaya (`CKB Tip #23,417,662`, Dec 17) | `3.87 CKB` (`387,296,670`) | **`14 ms`** | `0` | `Paid` | Hash `0xacc00e58a5e56109...`<br>Preimage `0x6f0bb75662e0ab29...` |
| **9** | `$0.05` v2.0 Editorial Light UI Proof Capture (`CKB Tip #23,417,662`, Dec 17) | `38.73 CKB` (`3,872,966,693`) | **`13 ms`** | `0` | `Paid` | Hash `0x1bb5b60b48cecf6b...`<br>Preimage `0xb373dad3533cad5e...` |

### Exact Off-Chain Channel Balance Conservation (Payments #1 + #2)
> *Note on `400.00 CKB` usable balance:* On a `500 CKB` CKB Fiber funding channel, `fnn` reserves `~100 CKB` for the channel funding/commitment cell reserve (`funding_udt`/channel reserve), leaving `400.00 CKB` (`0x9502f9000` shannons) spendable off-chain.

- **Before payments:** `local_balance = 0x9502f9000` (`400.00 CKB`), `remote_balance = 0x0` (`0.00 CKB`), `latest_commitment_transaction_hash = 0xef42091cab80a4e7eb2505b833701dcdd4bd280dd5149e3c53f3dcadc7ffe37f`.
- **After `34.80 CKB + 3.48 CKB = 38.28 CKB`:** `local_balance = 0x86c04eb00` (`361.72 CKB`), `remote_balance = 0xe42aa500` (`38.28 CKB`), `latest_commitment_transaction_hash = 0x149f6c4b4b94b06a61b62e8605387c165f1b004343e3c41b5fbb919758059d40`.

---

## 3. Full Browser UI Capture Connected to Live `fnn v0.10.1` (`live_fiber_rpc`)

Captured with `FIBER_MERCHANT_RPC_URL=http://127.0.0.1:18227` and `FOTOLISTA_ENABLE_SERVER_BUYER_DEMO=false` (strict non-custodial production mode — `/api/fiber/demo-pay` returns `403` and the Demo button is hidden in the UI; the real `fibt...` invoice is paid by an independent external buyer `fnn v0.10.1` node, and the revealed 32-byte preimage is verified via `Authorization: L402 <macaroon>:<preimage>`):

> *Latency reporting note:* In strict non-custodial mode, the merchant node only receives the settled invoice via `get_invoice` and does not observe the buyer's outbound `send_payment` start timestamp — therefore the merchant UI and ledger honestly report **`external`** (`external Fiber wallet`), while the buyer node's own `get_payment` RPC recorded **`13–34 ms`** end-to-end TLC settlement latency across all nine test payments (`13–14 ms` for the three Dec 17 v2.0 rows displayed in the screenshot below).

![FotoLista Live fnn v0.10.1 CKB Pudge Testnet Proof](../assets/live_fnn_v0101_unlocked.png)

---

## 4. Real-World Protocol Discovery Caught & Fixed During Live Testing

Running directly against `fnn v0.10.1` revealed that `send_payment` returns asynchronously (`status: "Created"`, `payment_preimage: null`) until TLC settlement completes ~16–20 ms later and `get_payment` returns `status: "Success"` with the revealed 32-byte `payment_preimage`.

`app/fiber_client.py` was upgraded to poll `get_payment` until `Success`/`Failed` (computing exact node settlement latency from `last_updated_at - created_at` and reading real `list_channels` balance), covered by `test_live_fiber_async_send_payment_polls_get_payment_until_success` in `tests/test_api_e2e.py`.
