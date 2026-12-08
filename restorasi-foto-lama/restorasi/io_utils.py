"""Validasi dan pembacaan file unggahan (FR-01, FR-02, keamanan)."""
from __future__ import annotations

import io
import os

import numpy as np
from PIL import Image, ImageOps

ALLOWED_EXT = {".jpg", ".jpeg", ".png"}
ALLOWED_FORMAT = {"JPEG", "PNG"}
MAX_BYTES = 5 * 1024 * 1024  # 5 MB
Image.MAX_IMAGE_PIXELS = 50_000_000  # cegah decompression bomb


class InputError(Exception):
    """Galat input yang aman ditampilkan ke pengguna."""


def load_image(name: str, data: bytes) -> np.ndarray:
    ext = os.path.splitext(name.lower())[1]
    if ext not in ALLOWED_EXT:
        raise InputError(f"'{name}': format tidak didukung. Gunakan JPG atau PNG.")
    if len(data) > MAX_BYTES:
        mb = len(data) / 1024 / 1024
        raise InputError(f"'{name}': ukuran {mb:.1f} MB melebihi batas 5 MB.")
    try:
        probe = Image.open(io.BytesIO(data))
        probe.verify()
        im = Image.open(io.BytesIO(data))
        if im.format not in ALLOWED_FORMAT:
            raise InputError(f"'{name}': isi file bukan JPG/PNG yang valid.")
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "P"):
            rgba = im.convert("RGBA")
            bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            im = Image.alpha_composite(bg, rgba)
        im = im.convert("RGB")
    except InputError:
        raise
    except Exception:
        raise InputError(f"'{name}': file rusak atau bukan gambar yang valid.")
    return np.array(im)


def to_bytes(img: np.ndarray, fmt: str = "PNG") -> bytes:
    buf = io.BytesIO()
    pil = Image.fromarray(img)
    if fmt.upper() in ("JPG", "JPEG"):
        pil.save(buf, "JPEG", quality=95)
    else:
        pil.save(buf, "PNG")
    return buf.getvalue()
