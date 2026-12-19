"""Image preparation for the vision API.

Tall pages are cut into 1280x900 tiles so the API never has to downscale them (downscaling
a 3000px-tall page would make body text unreadable and ruin the judge).
"""
from __future__ import annotations

import base64
import io
import math
from pathlib import Path

from PIL import Image

from .config import Settings, get_settings

MAX_IMAGE_BYTES = 4_500_000      # API limit is 5 MB per image; stay under it
TOKENS_PER_MEGAPIXEL = 1333      # ~ width*height/750


def tile_image(img: Image.Image, tile_h: int, max_tiles: int) -> list[Image.Image]:
    w, h = img.size
    if h > tile_h * max_tiles:  # absurdly tall: shrink to fit the tile budget
        scale = (tile_h * max_tiles) / h
        img = img.resize((max(1, int(w * scale)), tile_h * max_tiles), Image.LANCZOS)
        w, h = img.size
    return [img.crop((0, y, w, min(y + tile_h, h))) for y in range(0, h, tile_h)]


def image_to_block(img: Image.Image) -> dict:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG", optimize=True)
    media, data = "image/png", buf.getvalue()
    if len(data) > MAX_IMAGE_BYTES:
        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=88)
        media, data = "image/jpeg", buf.getvalue()
    return {"type": "image", "source": {"type": "base64", "media_type": media, "data": base64.standard_b64encode(data).decode()}}


def labeled_image_blocks(path: str | Path, label: str, settings: Settings | None = None) -> list[dict]:
    """[text label, image, text label, image, ...] for every tile of the image at `path`."""
    s = settings or get_settings()
    with Image.open(path) as im:
        im.load()
        tiles = tile_image(im, s.tile_height, s.max_tiles)
    blocks: list[dict] = []
    for i, t in enumerate(tiles, 1):
        suffix = f" (part {i} of {len(tiles)}, top to bottom)" if len(tiles) > 1 else ""
        blocks.append({"type": "text", "text": f"{label}{suffix}:"})
        blocks.append(image_to_block(t))
    return blocks


def estimate_image_tokens(width: int, height: int, settings: Settings | None = None) -> int:
    s = settings or get_settings()
    tiles = min(s.max_tiles, math.ceil(height / s.tile_height))
    return int(tiles * min(width, 1568) * min(height, s.tile_height) / 750)
