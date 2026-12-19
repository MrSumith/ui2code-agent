"""Benchmark loader used by every later phase (baseline, agent loop, evaluation)."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .config import BENCHMARK_INDEX, DATA_DIR

TIERS = ("simple", "medium", "complex")


@dataclass(frozen=True)
class Sample:
    id: str
    tier: str
    slug: str
    theme: str
    mockup_path: Path            # the PNG the agent must reproduce
    ground_truth_html: Path      # the HTML that produced the PNG (never shown to the agent)
    image_size: tuple[int, int]


def load_benchmark(tier: str | None = None, limit: int | None = None) -> list[Sample]:
    """Load samples, optionally filtered by tier ('simple' | 'medium' | 'complex')."""
    if tier is not None and tier not in TIERS:
        raise ValueError(f"tier must be one of {TIERS}, got {tier!r}")
    raw = json.loads(Path(BENCHMARK_INDEX).read_text(encoding="utf-8"))["samples"]
    out = [
        Sample(
            id=s["id"], tier=s["tier"], slug=s["slug"], theme=s["theme"],
            mockup_path=DATA_DIR / Path(s["mockup"]).relative_to("data"),
            ground_truth_html=DATA_DIR / Path(s["ground_truth_html"]).relative_to("data"),
            image_size=tuple(s["image_size"]),
        )
        for s in raw
        if tier is None or s["tier"] == tier
    ]
    return out[:limit] if limit else out


# ----------------------------------------------------------------------------- subsets (cost control)
SUBSET_PRESETS = {"smoke": 1, "dev": 4, "lean": 8, "full": None}   # samples per tier


def stratified_subset(samples: list[Sample], per_tier: int | None) -> list[Sample]:
    """Evenly spaced picks within each tier (deterministic), so a small subset still spans the themes
    and page types instead of being the first N alphabetically. per_tier=None returns everything."""
    if per_tier is None:
        return list(samples)
    out: list[Sample] = []
    for tier in TIERS:
        group = [s for s in samples if s.tier == tier]
        if not group:
            continue
        k = min(per_tier, len(group))
        idx = sorted({round(i * (len(group) - 1) / max(k - 1, 1)) for i in range(k)}) if k > 1 else [len(group) // 2]
        out += [group[i] for i in idx]
    return out


def select_samples(subset: str = "full", tier: str | None = None, ids: list[str] | None = None,
                   per_tier: int | None = None) -> list[Sample]:
    """Priority: ids, then per_tier (N evenly spaced from each tier), then a named preset
    (smoke=3, dev=12, lean=24, full=50 samples)."""
    if ids:
        by_id = {s.id: s for s in load_benchmark()}
        missing = [i for i in ids if i not in by_id]
        if missing:
            raise ValueError(f"unknown sample ids: {missing}")
        return [by_id[i] for i in ids]
    if per_tier is not None:
        if per_tier < 1:
            raise ValueError("per_tier must be >= 1")
        return stratified_subset(load_benchmark(tier), per_tier)
    if subset not in SUBSET_PRESETS:
        raise ValueError(f"subset must be one of {list(SUBSET_PRESETS)}")
    return stratified_subset(load_benchmark(tier), SUBSET_PRESETS[subset])
