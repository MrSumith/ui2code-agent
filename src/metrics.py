"""Objective image metrics: content-masked SSIM (plus global SSIM), mean absolute difference, height ratio, diff heatmap."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import binary_dilation
from skimage.metrics import structural_similarity

BG_TOLERANCE = 8      # gray levels: pixels within this of the page's dominant color count as background
MASK_DILATION = 5     # grow the content mask so SSIM windows around content are included


def _pad_to_common(a: Image.Image, b: Image.Image) -> tuple[np.ndarray, np.ndarray]:
    """Pad (never stretch) both images onto a white canvas of the same size, so a render that is
    too short or too tall is penalized instead of silently resized."""
    w, h = max(a.width, b.width), max(a.height, b.height)

    def canvas(im: Image.Image) -> np.ndarray:
        c = Image.new("RGB", (w, h), "white")
        c.paste(im.convert("RGB"), (0, 0))
        return np.asarray(c, dtype=np.uint8)

    return canvas(a), canvas(b)


def _dominant_gray(g: np.ndarray) -> int:
    return int(np.bincount(g.astype(np.uint8).ravel(), minlength=256).argmax())


def _content_ssim(gm: np.ndarray, gr: np.ndarray, ssim_map: np.ndarray) -> float:
    """SSIM averaged only where either image has content (pixels that differ from that image's own
    dominant background color). Plain SSIM rewards a blank page against a mostly-empty mockup
    (we measured 0.95 for a completely wrong page), so it is a poor signal on UI screenshots."""
    mask = (np.abs(gm - _dominant_gray(gm)) > BG_TOLERANCE) | (np.abs(gr - _dominant_gray(gr)) > BG_TOLERANCE)
    if not mask.any():
        return 1.0
    mask = binary_dilation(mask, iterations=MASK_DILATION)
    return float(ssim_map[mask].mean())


def compute_metrics(mockup_path: str | Path, render_path: str | Path, diff_path: str | Path | None = None) -> dict:
    with Image.open(mockup_path) as m, Image.open(render_path) as r:
        m.load(); r.load()
        am, ar = _pad_to_common(m, r)
        mock_h, rend_h = m.height, r.height
    gm = np.asarray(Image.fromarray(am).convert("L"), dtype=np.float64)
    gr = np.asarray(Image.fromarray(ar).convert("L"), dtype=np.float64)
    score, ssim_map = structural_similarity(gm, gr, data_range=255.0, full=True)
    ssim_global = float(score)
    ssim_content = _content_ssim(gm, gr, ssim_map)
    diff = np.abs(am.astype(np.int16) - ar.astype(np.int16))
    mad = float(diff.mean() / 255.0)
    if diff_path is not None:
        save_diff_heatmap(am, diff, diff_path)
    return {"ssim": round(ssim_content, 4), "ssim_global": round(ssim_global, 4), "mad": round(mad, 4), "height_ratio": round(rend_h / mock_h, 3),
            "mockup_height": mock_h, "render_height": rend_h}


def save_diff_heatmap(mockup_rgb: np.ndarray, diff: np.ndarray, out_path: str | Path) -> None:
    """Faded mockup with differences in red; the model also sees this in metrics-feedback mode."""
    intensity = np.clip(diff.max(axis=2) * 3, 0, 255).astype(np.float32) / 255.0
    base = (mockup_rgb.astype(np.float32) * 0.35 + 255 * 0.65)
    red = np.array([220, 30, 30], dtype=np.float32)
    out = base * (1 - intensity[..., None]) + red * intensity[..., None]
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(out.astype(np.uint8)).save(out_path)
