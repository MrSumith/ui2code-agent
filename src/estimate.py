"""Pre-flight cost estimate, so you know roughly what a run will cost before spending anything.

These are estimates from image sizes and ground-truth HTML length, not measurements. Real runs are
tracked exactly in results (cost_usd). Expect +/- 40%: model output length is the biggest unknown.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .config import Settings
from .cost import price_for
from .dataset import Sample
from .images import estimate_image_tokens

PROMPT_OVERHEAD = 900        # system + instructions
JUDGE_OVERHEAD = 1200        # rubric + instructions
JUDGE_OUT = 400
CHARS_PER_TOKEN = 3.5


@dataclass
class Estimate:
    n_samples: int
    baseline_usd: float      # one generation + one judge per sample (no loop)
    expected_usd: float      # loop that needs `expected_attempts` attempts on average
    worst_usd: float         # every sample uses all max_iterations attempts
    expected_attempts: float
    max_iterations: int


def _html_tokens(s: Sample, settings: Settings) -> int:
    chars = len(s.ground_truth_html.read_text(encoding="utf-8"))
    return min(settings.max_output_tokens, int(chars / CHARS_PER_TOKEN))


def sample_costs(s: Sample, settings: Settings, mode: str = "judge") -> tuple[float, float, float]:
    """(generate, refine, judge) USD for one attempt of each kind."""
    g_in, g_out = price_for(settings.generator_model)
    j_in, j_out = price_for(settings.judge_model)
    img = estimate_image_tokens(s.image_size[0], s.image_size[1], settings)
    out_tok = _html_tokens(s, settings)
    gen = ((img + PROMPT_OVERHEAD) * g_in + out_tok * g_out) / 1e6
    ref_images = 3 if mode == "metrics" else 2
    ref = ((ref_images * img + out_tok + PROMPT_OVERHEAD + 600) * g_in + out_tok * g_out) / 1e6
    jud = ((2 * img + JUDGE_OVERHEAD) * j_in + JUDGE_OUT * j_out) / 1e6
    return gen, ref, jud


def estimate(samples: list[Sample], settings: Settings, mode: str = "judge", expected_attempts: float = 2.5,
             max_iterations: int | None = None) -> Estimate:
    max_it = max_iterations or settings.max_iterations
    base = exp = worst = 0.0
    for s in samples:
        gen, ref, jud = sample_costs(s, settings, mode)
        per_attempt_judge = jud if mode == "judge" else 0.0
        final_judge = jud if mode != "judge" else 0.0
        base += gen + jud
        exp += gen + per_attempt_judge + (expected_attempts - 1) * (ref + per_attempt_judge) + final_judge
        worst += gen + per_attempt_judge + (max_it - 1) * (ref + per_attempt_judge) + final_judge
    return Estimate(len(samples), base, exp, worst, expected_attempts, max_it)


def format_estimate(e: Estimate, settings: Settings) -> str:
    return (f"Estimated cost for {e.n_samples} mockups  (generator={settings.generator_model}, judge={settings.judge_model})\n"
            f"  single-shot only (no loop) : ${e.baseline_usd:6.2f}\n"
            f"  agent, ~{e.expected_attempts:.1f} attempts avg    : ${e.expected_usd:6.2f}   <- typical\n"
            f"  agent, all {e.max_iterations} attempts used : ${e.worst_usd:6.2f}   <- upper bound\n"
            f"Prices come from src/cost.py (verify them); estimates are +/-40%.")
