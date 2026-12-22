"""
Staff photos for ID cards.

Uploads are decoded and re-encoded with Pillow rather than stored as sent: this
rejects anything that is not really an image, drops EXIF/GPS metadata and any
trailing payload, fixes phone-camera rotation, and gives every card the same
4:5 passport-style crop.
"""
from io import BytesIO

from fastapi import HTTPException, status
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_PIXELS = 40_000_000           # refuse decompression bombs well before Pillow's own limit
OUTPUT_SIZE = (480, 600)          # 4:5 portrait
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


def _bad(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


def normalise(data: bytes) -> bytes:
    """Return the photo as a 480x600 JPEG, or raise 400/413."""
    if not data:
        raise _bad("No photo was sent.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            detail="The photo is larger than 8 MB.")
    try:
        with Image.open(BytesIO(data)) as probe:
            if probe.format not in ALLOWED_FORMATS:
                raise _bad("Use a JPEG, PNG or WebP photo.")
            if probe.width * probe.height > MAX_PIXELS:
                raise _bad("The photo's resolution is too high.")
            probe.verify()
        with Image.open(BytesIO(data)) as img:
            img = ImageOps.exif_transpose(img)
            if img.mode in ("RGBA", "LA", "P"):
                img = img.convert("RGBA")
                background = Image.new("RGB", img.size, (255, 255, 255))
                background.paste(img, mask=img.getchannel("A"))
                img = background
            else:
                img = img.convert("RGB")
            img = ImageOps.fit(img, OUTPUT_SIZE, method=Image.Resampling.LANCZOS, centering=(0.5, 0.35))
            out = BytesIO()
            img.save(out, format="JPEG", quality=85, optimize=True)
            return out.getvalue()
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise _bad("This file is not a readable image.") from None
