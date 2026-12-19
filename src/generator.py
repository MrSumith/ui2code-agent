"""Generator: mockup (+ feedback) -> a single self-contained HTML file."""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from .config import RENDER, Settings
from .cost import CostTracker
from .errors import GenerationError
from .images import labeled_image_blocks
from .llm import LLMClient

log = logging.getLogger(__name__)

GENERATOR_SYSTEM = f"""You are a senior front-end engineer who reproduces UI screenshots as pixel-accurate HTML/CSS.

Hard rules:
- Output ONE complete, self-contained HTML file: <!DOCTYPE html> ... </html>, with all CSS in a single <style> block.
- No JavaScript, no external resources of any kind (no web fonts, CDN links, <img src="http..."> or url(http...)).
  Photos/illustrations in the screenshot must be recreated with CSS gradients or solid colored blocks of the same size and color.
- The page is rendered at a fixed viewport width of {RENDER.width}px. Match the screenshot's layout, sizes, spacing,
  colors (estimate exact hex values), border radii, borders, and font sizes/weights as closely as you can.
- Copy all visible text exactly as shown. Keep the same text, order, and casing.
- Fonts: use the generic family that looks closest (sans-serif, serif, or monospace) with a sensible stack; do not invent font files.
- Reply with the HTML only. No explanations, no markdown commentary."""

_FENCE = re.compile(r"```(?:html|HTML)?\s*\n(.*?)```", re.DOTALL)


def extract_html(text: str) -> str:
    """Pull the HTML document out of a model reply (handles ``` fences and stray prose)."""
    candidates = [m.group(1) for m in _FENCE.finditer(text)]
    body = max(candidates, key=len) if candidates else text
    low = body.lower()
    start = low.find("<!doctype")
    if start == -1:
        start = low.find("<html")
    if start == -1:
        raise GenerationError("model reply contained no HTML document")
    html = body[start:].strip()
    end = html.lower().rfind("</html>")
    if end != -1:
        html = html[: end + len("</html>")]
    if "<body" not in html.lower():
        raise GenerationError("HTML has no <body>; reply was probably truncated")
    return html + "\n"


@dataclass
class Feedback:
    """What the refiner is told about the previous attempt."""
    mode: str                      # "judge" | "metrics"
    metrics: dict
    verdict: dict | None = None    # judge output (judge mode)
    diff_path: str | None = None   # red-highlighted difference image (metrics mode)


def _call(client: LLMClient, tracker: CostTracker, settings: Settings, content: list[dict], label: str) -> str:
    tracker.check()
    resp = client.complete(model=settings.generator_model, system=GENERATOR_SYSTEM, content=content,
                           max_tokens=settings.max_output_tokens, temperature=settings.temperature)
    cost = tracker.add(resp.model, resp.usage, label)
    log.info("%s: %d in / %d out tokens, $%.4f", label, resp.usage.input_tokens, resp.usage.output_tokens, cost)
    if resp.stop_reason == "max_tokens":
        raise GenerationError(f"output hit max_tokens={settings.max_output_tokens} and was truncated "
                              f"(raise MAX_OUTPUT_TOKENS in .env)")
    return extract_html(resp.text)


def generate(client: LLMClient, tracker: CostTracker, settings: Settings, mockup_path: str) -> str:
    content = labeled_image_blocks(mockup_path, "Target screenshot", settings)
    content.append({"type": "text", "text": "Reproduce this page as one self-contained HTML file."})
    return _call(client, tracker, settings, content, "generate")


def _feedback_text(fb: Feedback) -> str:
    m = fb.metrics
    lines = [f"Automatic comparison: SSIM={m['ssim']} (1.0 is identical), mean pixel difference={m['mad']}, "
             f"your page height / target height={m['height_ratio']}."]
    if fb.mode == "judge" and fb.verdict:
        v = fb.verdict
        lines.append(f"Reviewer scores (0-10): layout {v['layout']}, spacing {v['spacing']}, color {v['color']}, "
                     f"typography {v['typography']}, content {v['content']}, overall {v['overall']}.")
        if v.get("fixes"):
            lines.append("Fix these issues, most important first:")
            lines += [f"{i}. {f}" for i, f in enumerate(v["fixes"], 1)]
    else:
        lines.append("The last image highlights in red where your render differs from the target. "
                     "Find what is wrong in those regions and fix it.")
    return "\n".join(lines)


def refine(client: LLMClient, tracker: CostTracker, settings: Settings, mockup_path: str, code: str,
           render_path: str, fb: Feedback) -> str:
    content = labeled_image_blocks(mockup_path, "Target screenshot", settings)
    content += labeled_image_blocks(render_path, "Your current render", settings)
    if fb.mode == "metrics" and fb.diff_path:
        content += labeled_image_blocks(fb.diff_path, "Difference map (red = mismatch)", settings)
    content.append({"type": "text", "text": (
        "Here is the HTML that produced your current render:\n\n```html\n" + code + "\n```\n\n" + _feedback_text(fb) +
        "\n\nReturn the COMPLETE updated HTML file. Change only what is needed to fix the issues; keep everything "
        "that already matches the target exactly as it is.")})
    return _call(client, tracker, settings, content, "refine")
