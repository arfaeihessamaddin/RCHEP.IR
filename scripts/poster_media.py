"""Identify poster media and convert attachments to JPEG."""

import glob
import hashlib
import os
import re
import shutil
import subprocess
import tempfile

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PDF_RENDER_MAX_SIDE = 2200

LOGO_HINTS = re.compile(
    r"(?:^|[^a-z])(?:logo|icon|signature|banner|footer|header)(?:[^a-z]|$)|آرم|نشان|امضا",
    re.I,
)


def image_dimensions(payload):
    """ابعاد تصویر را بی‌وابستگی به کتابخانهٔ بیرونی از سرصفحهٔ PNG/JPEG می‌خواند."""
    try:
        if payload[:8] == b"\x89PNG\r\n\x1a\n":
            return int.from_bytes(payload[16:20], "big"), int.from_bytes(payload[20:24], "big")
        if payload[:2] == b"\xff\xd8":
            index = 2
            while index < len(payload) - 9:
                if payload[index] != 0xFF:
                    index += 1
                    continue
                marker = payload[index + 1]
                if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    height = int.from_bytes(payload[index + 5:index + 7], "big")
                    width = int.from_bytes(payload[index + 7:index + 9], "big")
                    return width, height
                segment = int.from_bytes(payload[index + 2:index + 4], "big")
                if segment <= 0:
                    break
                index += 2 + segment
    except Exception:
        return None
    return None


# داراییهای نشان/آرم خودِ مرکز و دانشگاه: اگر بایتهای یک پیوست با آنها یکی باشد،
# آن پیوست «نشان» است — هر نام و هر ابعادی که داشته باشد. نشان مرکز ۱۰۸۰×۶۷۵ است و
# با آستانههای هندسی بهراحتی از گاردریل رد میشد.
BRAND_ASSET_PATHS = (
    os.path.join(REPO_ROOT, "assets", "images", "rchep-logo.jpg"),
    os.path.join(REPO_ROOT, "assets", "images", "rchep-logo.png"),
    os.path.join(REPO_ROOT, "assets", "images", "sharif-logo.png"),
)
MIN_POSTER_SIDE = 1000          # پوستر خوانا از این کوچکتر نیست (آرم ۱۰۸۰×۶۷۵ رد میشود)
MIN_LANDSCAPE_LONG_SIDE = 1400  # تصویر افقی کوچکتر از این، سرصفحه/نشان است نه پوستر

_BRAND_DIGESTS = None


def brand_digests():
    """چکیدههای SHA-1 داراییهای نشان مرکز/دانشگاه (یکبار خوانده و نگه داشته میشود)."""
    global _BRAND_DIGESTS
    if _BRAND_DIGESTS is None:
        digests = set()
        for path in BRAND_ASSET_PATHS:
            try:
                with open(path, "rb") as asset:
                    digests.add(hashlib.sha1(asset.read()).digest())
            except OSError:
                continue
        _BRAND_DIGESTS = digests
    return _BRAND_DIGESTS


def is_brand_asset(payload):
    """آیا این تصویر همان نشان شناختهشدهٔ مرکز یا دانشگاه است؟"""
    try:
        return hashlib.sha1(payload).digest() in brand_digests()
    except Exception:
        return False


def is_poster_like(filename, payload):
    """آرم، نشان و امضای داخل ایمیل هرگز بهجای پوستر ذخیره نشوند."""
    if LOGO_HINTS.search(filename or ""):
        return False
    if is_brand_asset(payload):      # نشان خودِ مرکز/دانشگاه، هر نامی که داشته باشد
        return False
    dims = image_dimensions(payload)
    if not dims:
        return True
    width, height = dims
    if max(width, height) < MIN_POSTER_SIDE:                            # آرمها کوچکاند
        return False
    if width > height and max(width, height) < MIN_LANDSCAPE_LONG_SIDE:  # نشان/سرصفحهٔ افقی
        return False
    if width >= height and width / max(height, 1) > 1.9:                # نوار بنر پهن
        return False
    return True


def pdf_first_page_image(payload, max_side=PDF_RENDER_MAX_SIDE):
    """نخستین صفحهٔ پوستر PDF را به JPEG برمیگرداند (None اگر ابزاری نبود).

    پوسترهای سمینار معمولاً PDF میرسند. تا پیش از این وصله، پیوست PDF یکسره
    نادیده گرفته میشد و اگر آرم مرکز هم در پیکرهٔ ایمیل بود، همان بهجای پوستر
    ذخیره و ارسال میشد. ترتیب ابزارها: pdftoppm (لینوکس/CI) → sips (مک).
    """
    with tempfile.TemporaryDirectory() as workdir:
        source = os.path.join(workdir, "poster.pdf")
        with open(source, "wb") as handle:
            handle.write(payload)
        stem = os.path.join(workdir, "page")
        if shutil.which("pdftoppm"):
            subprocess.run(
                ["pdftoppm", "-f", "1", "-l", "1", "-jpeg", "-jpegopt", "quality=88",
                 "-scale-to", str(max_side), source, stem],
                check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif shutil.which("sips"):
            subprocess.run(
                ["sips", "-s", "format", "jpeg", "-Z", str(max_side), source,
                 "--out", stem + ".jpg"],
                check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            print("Review required: no PDF renderer (pdftoppm/sips) on this machine.")
            return None
        rendered_files = sorted(glob.glob(stem + "*.jpg") + glob.glob(stem + "*.jpeg"))
        if not rendered_files:
            return None
        with open(rendered_files[0], "rb") as handle:
            rendered = handle.read()
    return rendered if image_dimensions(rendered) else None


def _jpeg_via_pillow(payload):
    """تبدیل به JPEG با Pillow (در CI نصب است)؛ None اگر نشد."""
    try:
        from PIL import Image  # noqa: WPS433 (اختیاری)
    except ImportError:
        return None
    import io
    try:
        with Image.open(io.BytesIO(payload)) as img:
            rgb = img.convert("RGB")
            output = io.BytesIO()
            rgb.save(output, "JPEG", quality=90, optimize=True)
        return output.getvalue()
    except Exception:
        return None


def _jpeg_via_sips(payload):
    """تبدیل به JPEG با sips (مک)؛ None اگر نشد."""
    if not shutil.which("sips"):
        return None
    with tempfile.TemporaryDirectory() as workdir:
        source = os.path.join(workdir, "poster")
        target = os.path.join(workdir, "poster.jpg")
        with open(source, "wb") as handle:
            handle.write(payload)
        subprocess.run(
            ["sips", "-s", "format", "jpeg", "-s", "formatOptions", "90",
             source, "--out", target],
            check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if not os.path.exists(target):
            return None
        with open(target, "rb") as handle:
            converted = handle.read()
    return converted if image_dimensions(converted) else None


def to_jpeg(payload):
    """هر تصویر را به JPEG برمی‌گرداند (None اگر ابزاری نبود).

    همهٔ پوسترهای سایت باید JPEG باشند تا مرورگرها بی‌درنگ نشانشان دهند و
    حجم صفحه سبک بماند. اگر نشد، پوستر با قالب اصلی خودش ذخیره می‌شود تا
    از دست نرود و «Review required» در گزارش می‌آید.
    """
    if payload[:2] == b"\xff\xd8":     # از پیش JPEG است
        return payload
    return _jpeg_via_pillow(payload) or _jpeg_via_sips(payload)
