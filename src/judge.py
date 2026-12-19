"""Vision-LLM judge: scores a render against the target mockup and lists concrete fixes.

Uses forced tool-calling so the output is always schema-shaped JSON (no fence-stripping hacks).
"""
from __future__ import annotations

import logging
from dataclasses import asdict, dataclass, field

from .config import Settings
from .cost import CostTracker
from .errors import JudgeError
from .images import labeled_image_blocks
from .llm import LLMClient

log = logging.getLogger(__name__)
DIMENSIONS = ("layout", "spacing", "color", "typography", "content")

JUDGE_SYSTEM = """You are a meticulous visual QA reviewer for a design-to-code pipeline.
You receive a TARGET mockup and a CANDIDATE render of generated code, each possibly split into top-to-bottom parts.
Compare them like a designer doing pixel review. Judge only what is visible; ignore sub-pixel anti-aliasing.

Score each dimension 0-10 using these anchors:
- 10: indistinguishable at normal viewing size
- 8-9: only tiny differences (a few px of offset, a slightly different shade)
- 6-7: noticeable but minor differences (an element ~10-20px off, a wrong shade, slightly wrong font weight)
- 4-5: clear differences (wrong sizes, wrong alignment, missing decoration, noticeably wrong colors)
- 2-3: major differences (sections missing, wrong structure, wrong color scheme)
- 0-1: unrelated or blank

Dimensions: layout (structure, positions, sizes, overall page height), spacing (margins, padding, gaps),
color (backgrounds, text, borders, gradients), typography (font family style, size, weight, alignment),
content (all text, labels, and elements present and identical).
"overall" is your holistic score, not an average. Set parity=true ONLY if a designer would accept the candidate
as the same page without requesting changes.
"fixes": up to 6 concrete, actionable corrections for the code author, most visually important first. Name the
element, the property, and the target value (px or hex) whenever you can, e.g. "navbar is ~16px too tall; target
height is about 64px". If the candidate already matches, return an empty list."""

VERDICT_TOOL = {
    "name": "submit_verdict",
    "description": "Submit the visual comparison verdict.",
    "input_schema": {
        "type": "object",
        "properties": {
            **{d: {"type": "integer", "minimum": 0, "maximum": 10} for d in DIMENSIONS},
            "overall": {"type": "integer", "minimum": 0, "maximum": 10},
            "parity": {"type": "boolean"},
            "fixes": {"type": "array", "items": {"type": "string"}, "maxItems": 6},
        },
        "required": [*DIMENSIONS, "overall", "parity", "fixes"],
    },
}


@dataclass
class Verdict:
    layout: int
    spacing: int
    color: int
    typography: int
    content: int
    overall: int
    parity: bool
    fixes: list[str] = field(default_factory=list)

    def passed(self, settings: Settings) -> bool:
        """Parity as the loop defines it (see verdict_passed)."""
        return verdict_passed(self.to_dict(), settings)

    def to_dict(self) -> dict:
        return asdict(self)


def verdict_passed(v: dict, settings: Settings) -> bool:
    """THE parity rule, used by the loop, the benchmark rows and the judge validation:
    overall >= parity_overall_min, every dimension >= parity_dim_min, and (if parity_require_flag) the
    judge's own parity flag is true."""
    dims_ok = min(v[d] for d in DIMENSIONS) >= settings.parity_dim_min
    flag_ok = bool(v["parity"]) or not settings.parity_require_flag
    return bool(flag_ok and v["overall"] >= settings.parity_overall_min and dims_ok)


def parse_verdict(raw: dict | None) -> Verdict:
    if not raw:
        raise JudgeError("judge returned no tool call")
    try:
        scores = {k: max(0, min(10, int(round(float(raw[k]))))) for k in (*DIMENSIONS, "overall")}
        fixes = [str(f).strip() for f in (raw.get("fixes") or []) if str(f).strip()][:6]
        return Verdict(**scores, parity=bool(raw["parity"]), fixes=fixes)
    except (KeyError, TypeError, ValueError) as e:
        raise JudgeError(f"invalid judge output {raw!r}: {e}") from e


def judge(client: LLMClient, tracker: CostTracker, settings: Settings, mockup_path: str, render_path: str) -> Verdict:
    # No budget check here: judging is cheap and an unscored attempt is wasted money. The loop checks the budget
    # (decide_node) and the generator checks it before every expensive generate/refine call.
    content = labeled_image_blocks(mockup_path, "TARGET mockup", settings)
    content += labeled_image_blocks(render_path, "CANDIDATE render", settings)
    content.append({"type": "text", "text": "Compare the CANDIDATE to the TARGET and call submit_verdict."})
    resp = client.complete(model=settings.judge_model, system=JUDGE_SYSTEM, content=content, max_tokens=800,
                           temperature=settings.temperature, tool=VERDICT_TOOL)
    cost = tracker.add(resp.model, resp.usage, "judge")
    verdict = parse_verdict(resp.tool_input)
    log.info("judge: overall=%d parity=%s ($%.4f)", verdict.overall, verdict.parity, cost)
    return verdict
