from __future__ import annotations

import base64
import io
import math
from typing import Any

import qrcode
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

from app.schemas import ExportFormat, PricingTier, StudioTheme

MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_IMAGE_PIXELS = 25_000_000
MAX_PROCESS_DIM = 2400
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS

THEMES: dict[StudioTheme, dict[str, Any]] = {
    "white_studio": {
        "bg_top": (248, 250, 252),
        "bg_bot": (226, 232, 240),
        "card_bg": (255, 255, 255),
        "text": (15, 23, 42),
        "muted": (71, 85, 105),
        "pill_bg": (16, 185, 129),
        "pill_fg": (255, 255, 255),
        "border": (203, 213, 225),
    },
    "warm_boutique": {
        "bg_top": (250, 243, 235),
        "bg_bot": (236, 219, 200),
        "card_bg": (255, 252, 248),
        "text": (45, 31, 22),
        "muted": (120, 92, 74),
        "pill_bg": (180, 83, 9),
        "pill_fg": (255, 255, 255),
        "border": (214, 190, 166),
    },
    "dark_oled": {
        "bg_top": (12, 18, 34),
        "bg_bot": (4, 7, 15),
        "card_bg": (17, 25, 46),
        "text": (248, 250, 252),
        "muted": (148, 163, 184),
        "pill_bg": (37, 99, 235),
        "pill_fg": (255, 255, 255),
        "border": (51, 65, 85),
    },
    "mint_umkm": {
        "bg_top": (236, 253, 245),
        "bg_bot": (209, 250, 229),
        "card_bg": (255, 255, 255),
        "text": (6, 78, 59),
        "muted": (4, 120, 87),
        "pill_bg": (5, 150, 105),
        "pill_fg": (255, 255, 255),
        "border": (167, 243, 208),
    },
}

SAMPLE_CATALOG: dict[str, dict[str, str]] = {
    "sneaker_ccs": {
        "id": "sneaker_ccs",
        "title": "Urban Runner Pro · Talla 38–43",
        "price_label": "$45 USD",
        "store_handle": "@zapateria.caracas",
        "theme": "dark_oled",
        "region": "Caracas, Venezuela",
    },
    "dress_bandung": {
        "id": "dress_bandung",
        "title": "Kebayak Linen Dress · All Size",
        "price_label": "Rp 285.000",
        "store_handle": "@bandung.butik.umkm",
        "theme": "warm_boutique",
        "region": "Bandung, Indonesia",
    },
    "bag_bogota": {
        "id": "bag_bogota",
        "title": "Bolso Cuero Artesanal · Envío Hoy",
        "price_label": "$38 USD",
        "store_handle": "@cuero.latam",
        "theme": "white_studio",
        "region": "Bogotá, Colombia",
    },
}


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "C:/Windows/Fonts/segoeuib.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
        if bold
        else [
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    )
    for path in candidates:
        try:
            return ImageFont.truetype(path, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def _vertical_gradient(size: tuple[int, int], top: tuple[int, int, int], bot: tuple[int, int, int]) -> Image.Image:
    w, h = size
    base = Image.new("RGB", (1, h))
    px = base.load()
    assert px is not None
    for y in range(h):
        t = y / max(1, h - 1)
        r = int(top[0] + (bot[0] - top[0]) * t)
        g = int(top[1] + (bot[1] - top[1]) * t)
        b = int(top[2] + (bot[2] - top[2]) * t)
        px[0, y] = (r, g, b)
    return base.resize((w, h), Image.Resampling.BILINEAR)


def generate_sample_raw_photo(sample_id: str) -> bytes:
    """Generates a realistic dim 'home phone photo' of a fashion product on a cluttered table
    so judges immediately see the Before -> After transformation without needing to upload a file."""
    w, h = 900, 900
    # Dim, slightly yellowish indoor bedroom/table background (typical WhatsApp reseller raw photo)
    img = _vertical_gradient((w, h), (112, 102, 92), (76, 68, 62))
    draw = ImageDraw.Draw(img)

    # Wooden table planks / cluttered background lines
    for y in range(520, h, 42):
        draw.line([(0, y), (w, y + 8)], fill=(62, 54, 48), width=3)
    draw.rectangle([30, 40, 260, 220], fill=(95, 86, 78))
    draw.rectangle([680, 60, 870, 290], fill=(88, 80, 74))

    if sample_id == "sneaker_ccs":
        # Stylized sneaker silhouette on dim table
        draw.ellipse([175, 585, 735, 675], fill=(42, 38, 35))  # harsh indoor shadow
        # Midsole
        draw.rounded_rectangle([190, 515, 725, 620], radius=44, fill=(212, 214, 218), outline=(140, 144, 152), width=4)
        # Upper body
        draw.polygon(
            [(220, 520), (265, 330), (390, 325), (485, 415), (695, 455), (715, 525)],
            fill=(32, 94, 196),
            outline=(18, 52, 118),
        )
        # Accent stripe
        draw.polygon([(310, 485), (440, 385), (490, 412), (370, 505)], fill=(45, 212, 191))
        # Laces
        for i in range(4):
            lx = 415 + i * 32
            ly = 365 + i * 20
            draw.line([(lx, ly), (lx + 36, ly - 10)], fill=(235, 240, 246), width=8)
        # Collar
        draw.ellipse([255, 312, 405, 368], fill=(22, 34, 58))
    elif sample_id == "dress_bandung":
        # Boutique linen dress on hanger
        draw.line([(450, 120), (450, 175)], fill=(175, 165, 150), width=7)
        draw.line([(315, 215), (450, 168), (585, 215)], fill=(185, 170, 150), width=9)
        draw.polygon(
            [(345, 215), (555, 215), (530, 405), (665, 755), (235, 755), (370, 405)],
            fill=(196, 134, 96),
            outline=(140, 86, 56),
        )
        # Belt sash + subtle batik motif stripes
        draw.rectangle([365, 392, 535, 428], fill=(128, 62, 34))
        for y in range(470, 730, 52):
            draw.line([(290, y), (610, y)], fill=(224, 176, 138), width=4)
    else:
        # Artisan leather handbag
        draw.arc([325, 165, 575, 420], start=180, end=360, fill=(116, 66, 36), width=22)
        draw.rounded_rectangle([210, 310, 690, 690], radius=56, fill=(142, 78, 42), outline=(92, 48, 24), width=6)
        draw.polygon([(222, 330), (678, 330), (630, 495), (270, 495)], fill=(166, 94, 52))
        draw.rounded_rectangle([418, 468, 482, 536], radius=12, fill=(214, 176, 78), outline=(146, 114, 38), width=4)

    # Simulate slight phone softness / underexposure
    img = ImageEnhance.Brightness(img).enhance(0.86)
    img = ImageEnhance.Contrast(img).enhance(0.88)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=86)
    return buf.getvalue()


def validate_and_open_image(raw_bytes: bytes) -> Image.Image:
    if not raw_bytes or len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise ValueError("Image must be between 1 byte and 8 MB")
    try:
        with Image.open(io.BytesIO(raw_bytes)) as opened:
            if opened.width * opened.height > MAX_IMAGE_PIXELS:
                raise ValueError("Image pixel dimensions exceed safe processing limit (25 MP)")
            opened.verify()
        img = Image.open(io.BytesIO(raw_bytes))
        if img.width * img.height > MAX_IMAGE_PIXELS:
            raise ValueError("Image pixel dimensions exceed safe processing limit (25 MP)")
        img = ImageOps.exif_transpose(img).convert("RGB")
        if img.width > MAX_PROCESS_DIM or img.height > MAX_PROCESS_DIM:
            img.thumbnail((MAX_PROCESS_DIM, MAX_PROCESS_DIM), Image.Resampling.LANCZOS)
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Unsupported or corrupted image file (use JPG, PNG, or WEBP)") from exc
    return img


def _enhance_product_photo(src: Image.Image) -> Image.Image:
    """Applies commercial studio color grading: auto-tone, lighting lift, vibrance & crisp micro-sharpen."""
    enhanced = ImageOps.autocontrast(src, cutoff=1)
    enhanced = ImageEnhance.Brightness(enhanced).enhance(1.12)
    enhanced = ImageEnhance.Contrast(enhanced).enhance(1.14)
    enhanced = ImageEnhance.Color(enhanced).enhance(1.18)
    enhanced = enhanced.filter(ImageFilter.UnsharpMask(radius=1.6, percent=130, threshold=3))
    return enhanced


def _round_corners(img: Image.Image, radius: int) -> Image.Image:
    mask = Image.new("L", img.size, 0)
    d = ImageDraw.Draw(mask)
    d.rounded_rectangle([0, 0, img.size[0] - 1, img.size[1] - 1], radius=radius, fill=255)
    out = img.convert("RGBA")
    out.putalpha(mask)
    return out


def render_studio_catalog_image(
    raw_bytes: bytes,
    *,
    product_title: str,
    price_label: str,
    store_handle: str,
    theme: StudioTheme,
    export_format: ExportFormat,
    watermarked: bool,
    tier: PricingTier = "hd_export",
) -> bytes:
    """Transforms a raw reseller phone photo into a WhatsApp Catalog (1080x1080) or Status (1080x1920) asset."""
    src = validate_and_open_image(raw_bytes)
    graded = _enhance_product_photo(src)
    pal = THEMES[theme]

    if export_format == "status_9x16":
        cw, ch = (1080, 1920)
        if watermarked:
            cw, ch = (540, 960)
        elif tier == "subcent_thumb":
            cw, ch = (420, 746)
    else:
        cw, ch = (1080, 1080)
        if watermarked:
            cw, ch = (560, 560)
        elif tier == "subcent_thumb":
            cw, ch = (420, 420)

    scale = cw / 1080.0
    canvas = _vertical_gradient((cw, ch), pal["bg_top"], pal["bg_bot"]).convert("RGBA")

    # Subtle studio glow circle behind product card
    glow = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse(
        [int(cw * 0.08), int(ch * 0.06), int(cw * 0.92), int(ch * 0.72)],
        fill=(255, 255, 255, 34 if theme != "dark_oled" else 18),
    )
    glow = glow.filter(ImageFilter.GaussianBlur(radius=max(8, int(48 * scale))))
    canvas = Image.alpha_composite(canvas, glow)

    pad = int(64 * scale)
    footer_h = int(215 * scale) if export_format == "catalog_1x1" else int(330 * scale)
    header_h = int(95 * scale) if export_format == "status_9x16" else int(24 * scale)

    # Product image frame
    box_w = cw - pad * 2
    box_h = ch - header_h - footer_h - pad
    fitted = ImageOps.fit(graded, (box_w, box_h), method=Image.Resampling.LANCZOS)
    card_radius = max(14, int(36 * scale))
    rounded = _round_corners(fitted, radius=card_radius)

    # Soft studio drop shadow
    shadow_layer = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow_layer)
    sd.rounded_rectangle(
        [pad, header_h + int(16 * scale), pad + box_w, header_h + box_h + int(16 * scale)],
        radius=card_radius,
        fill=(0, 0, 0, 72),
    )
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=max(6, int(22 * scale))))
    canvas = Image.alpha_composite(canvas, shadow_layer)
    canvas.paste(rounded, (pad, header_h), rounded)

    draw = ImageDraw.Draw(canvas)
    # Crisp frame border
    draw.rounded_rectangle(
        [pad, header_h, pad + box_w, header_h + box_h],
        radius=card_radius,
        outline=pal["border"],
        width=max(1, int(2 * scale)),
    )

    # Merchant info bar at bottom
    bar_top = header_h + box_h + int(28 * scale)
    title_font = _load_font(max(16, int(42 * scale)), bold=True)
    handle_font = _load_font(max(12, int(26 * scale)), bold=False)
    price_font = _load_font(max(16, int(38 * scale)), bold=True)

    clean_title = (product_title.strip() or "New Arrival")[:38]
    clean_handle = (store_handle.strip() or "@catalog.whatsapp")[:32]
    clean_price = (price_label.strip() or "$25 USD")[:18]

    # Price pill right-aligned
    pb = draw.textbbox((0, 0), clean_price, font=price_font)
    pw = (pb[2] - pb[0]) + int(48 * scale)
    ph = (pb[3] - pb[1]) + int(28 * scale)
    px1 = cw - pad - pw
    py1 = bar_top + int(8 * scale)
    draw.rounded_rectangle(
        [px1, py1, px1 + pw, py1 + ph],
        radius=max(10, int(18 * scale)),
        fill=pal["pill_bg"],
    )
    draw.text(
        (px1 + int(24 * scale), py1 + int(10 * scale)),
        clean_price,
        fill=pal["pill_fg"],
        font=price_font,
    )

    # Product title + WhatsApp store handle on left
    draw.text((pad, bar_top + int(4 * scale)), clean_title, fill=pal["text"], font=title_font)
    draw.text(
        (pad, bar_top + int(64 * scale)),
        f"{clean_handle}  ·  WhatsApp Ready",
        fill=pal["muted"],
        font=handle_font,
    )

    if export_format == "status_9x16":
        cta_font = _load_font(max(13, int(26 * scale)), bold=True)
        draw.text(
            (pad, bar_top + int(132 * scale)),
            "Swipe up or reply to order on WhatsApp",
            fill=pal["muted"],
            font=cta_font,
        )

    if watermarked:
        wm = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        wd = ImageDraw.Draw(wm)
        wm_font = _load_font(max(15, int(38 * scale)), bold=True)
        step_y = max(90, int(210 * scale))
        for y in range(-cw // 2, ch + cw // 2, step_y):
            wd.text(
                (int(36 * scale), y),
                "FotoLista PREVIEW  ·  Unlock HD $0.05 via Fiber L402",
                fill=(255, 255, 255, 118) if theme == "dark_oled" else (15, 23, 42, 82),
                font=wm_font,
            )
        wm = wm.rotate(24, resample=Image.Resampling.BICUBIC, center=(cw // 2, ch // 2))
        canvas = Image.alpha_composite(canvas, wm)

    out = io.BytesIO()
    canvas.convert("RGB").save(out, format="JPEG", quality=92 if not watermarked else 84, optimize=True)
    return out.getvalue()


def make_original_preview(raw_bytes: bytes) -> bytes:
    src = validate_and_open_image(raw_bytes)
    preview = ImageOps.fit(src, (560, 560), method=Image.Resampling.LANCZOS)
    out = io.BytesIO()
    preview.save(out, format="JPEG", quality=82)
    return out.getvalue()


def make_qr_data_url(text: str) -> str:
    qr = qrcode.QRCode(version=None, box_size=6, border=2)
    qr.add_data(text)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0F172A", back_color="#F8FAFC")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def to_data_url_jpeg(raw: bytes) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(raw).decode("ascii")
