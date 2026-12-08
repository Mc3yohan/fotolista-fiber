from __future__ import annotations

import base64
import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes:
    pad = "=" * ((4 - len(encoded) % 4) % 4)
    return base64.urlsafe_b64decode(encoded + pad)


def strip_0x(hex_str: str) -> str:
    cleaned = hex_str.strip().lower()
    return cleaned[2:] if cleaned.startswith("0x") else cleaned


def sha256_preimage_hex(preimage_hex: str) -> str:
    """Computes lowercase 64-char SHA-256 hex digest of a 32-byte hex preimage."""
    raw = bytes.fromhex(strip_0x(preimage_hex))
    if len(raw) != 32:
        raise ValueError("Preimage must be exactly 32 bytes (64 hex characters)")
    return hashlib.sha256(raw).hexdigest()


@dataclass(frozen=True)
class MacaroonClaims:
    job_id: str
    tier: str
    payment_hash: str
    amount_shannons: int
    expires_at_epoch: int


class L402MacaroonService:
    """Issues and verifies HMAC-SHA256 L402 macaroons bound to an exact order and payment_hash."""

    def __init__(self, root_secret: str) -> None:
        if len(root_secret.strip()) < 16:
            raise ValueError("L402 root secret must be at least 16 characters")
        self._key = root_secret.encode("utf-8")

    def mint(self, claims: MacaroonClaims) -> str:
        payload_obj = {
            "v": 1,
            "job_id": claims.job_id,
            "tier": claims.tier,
            "payment_hash": strip_0x(claims.payment_hash),
            "amount_shannons": int(claims.amount_shannons),
            "exp": int(claims.expires_at_epoch),
        }
        payload_bytes = json.dumps(
            payload_obj, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        sig = hmac.new(self._key, payload_bytes, hashlib.sha256).digest()
        return f"{_b64url_encode(payload_bytes)}.{_b64url_encode(sig)}"

    def verify_l402_authorization(
        self,
        *,
        authorization_header: str,
        expected_job_id: str,
        now_epoch: int | None = None,
    ) -> tuple[bool, MacaroonClaims | None, str | None]:
        """Validates `Authorization: L402 <macaroon>:<preimage>` cryptographically."""
        now = int(now_epoch if now_epoch is not None else datetime.now(timezone.utc).timestamp())
        header = authorization_header.strip()
        if not header.lower().startswith("l402 "):
            return False, None, "Authorization header must start with 'L402 '"
        token_pair = header[5:].strip()
        if ":" not in token_pair:
            return False, None, "L402 token must be formatted as '<macaroon>:<preimage>'"

        macaroon_str, preimage_hex = token_pair.rsplit(":", 1)
        if "." not in macaroon_str:
            return False, None, "Malformed L402 macaroon structure"

        b64_payload, b64_sig = macaroon_str.split(".", 1)
        try:
            payload_bytes = _b64url_decode(b64_payload)
            provided_sig = _b64url_decode(b64_sig)
        except Exception:
            return False, None, "Invalid base64url encoding in L402 macaroon"

        expected_sig = hmac.new(self._key, payload_bytes, hashlib.sha256).digest()
        if not hmac.compare_digest(provided_sig, expected_sig):
            return False, None, "Invalid L402 macaroon HMAC signature"

        try:
            data = json.loads(payload_bytes.decode("utf-8"))
        except Exception:
            return False, None, "Malformed JSON claims in L402 macaroon"

        if not isinstance(data, dict):
            return False, None, "Invalid L402 claims object"

        job_id = str(data.get("job_id") or "")
        tier = str(data.get("tier") or "")
        payment_hash = strip_0x(str(data.get("payment_hash") or ""))
        amount_shannons = data.get("amount_shannons")
        exp = data.get("exp")

        if (
            not job_id
            or not tier
            or len(payment_hash) != 64
            or not isinstance(amount_shannons, int)
            or isinstance(amount_shannons, bool)
            or not isinstance(exp, int)
            or isinstance(exp, bool)
        ):
            return False, None, "Incomplete or invalid L402 macaroon claims"

        if job_id != expected_job_id:
            return False, None, "L402 macaroon is bound to a different photo export job"

        if now > exp:
            return False, None, "L402 macaroon has expired"

        try:
            computed_hash = sha256_preimage_hex(preimage_hex)
        except ValueError:
            return False, None, "Invalid 32-byte hex preimage"

        if not hmac.compare_digest(computed_hash, payment_hash):
            return False, None, "SHA-256(preimage) does not match macaroon payment_hash"

        return (
            True,
            MacaroonClaims(
                job_id=job_id,
                tier=tier,
                payment_hash=payment_hash,
                amount_shannons=amount_shannons,
                expires_at_epoch=exp,
            ),
            None,
        )


def compute_receipt_digest(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode(
        "utf-8"
    )
    return hashlib.sha256(canonical).hexdigest()
