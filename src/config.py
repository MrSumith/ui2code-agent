"""Central configuration. Everything tunable lives here; env vars override defaults."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:  # python-dotenv is optional
    pass

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
MOCKUP_DIR = DATA_DIR / "mockups"
GROUND_TRUTH_DIR = DATA_DIR / "ground_truth"
BENCHMARK_INDEX = DATA_DIR / "benchmark.json"
OUTPUT_DIR = ROOT / "outputs"
RUNS_DIR = ROOT / "eval" / "runs"
REPORTS_DIR = ROOT / "eval" / "reports"
LABELS_DIR = ROOT / "eval" / "labels"


@dataclass(frozen=True)
class RenderConfig:
    width: int = 1280          # fixed viewport width: keeps renders comparable
    height: int = 800
    full_page: bool = True     # capture the whole scroll height
    max_height: int = 4000     # safety cap for runaway pages
    timeout_ms: int = 15000


RENDER = RenderConfig()


def _env(name: str, default: str) -> str:
    return os.getenv(name, default)


def _env_float_or_none(name: str, default: str) -> float | None:
    raw = os.getenv(name, default).strip().lower()
    return None if raw in ("", "none", "null") else float(raw)


@dataclass(frozen=True)
class Settings:
    # --- models (override via .env: GENERATOR_MODEL / JUDGE_MODEL) ---
    generator_model: str = field(default_factory=lambda: _env("GENERATOR_MODEL", "claude-sonnet-5-5"))
    judge_model: str = field(default_factory=lambda: _env("JUDGE_MODEL", "claude-sonnet-5-5"))
    temperature: float | None = field(  # None = don't send (newer models/SDKs fix sampling server-side)
       default_factory=lambda: _env_float_or_none("LLM_TEMPERATURE", "none"))
    max_output_tokens: int = field(default_factory=lambda: int(_env("MAX_OUTPUT_TOKENS", "16000")))
    request_timeout_s: float = 180.0
    sdk_max_retries: int = 4            # SDK retries 429/5xx/connection errors with exponential backoff

    # --- agent loop ---
    max_iterations: int = 5             # total attempts: 1 generation + up to (n-1) refinements
    plateau_patience: int = 2           # stop after this many attempts without meaningful improvement
    plateau_min_delta: float = 0.25     # "meaningful" = score up by at least this (score is on a 0-10 scale)
    max_cost_usd_per_sample: float = 1.00

    # --- parity definition ---
    parity_overall_min: int = field(default_factory=lambda: int(_env("PARITY_OVERALL_MIN", "8")))   # judge overall must be >= this ...
    parity_dim_min: int = 6             # ... and every rubric dimension >= this ...
    # ... and the judge's own parity flag must be true. The flag is strict ("a designer would request NO changes").
    # Set PARITY_REQUIRE_FLAG=false to define parity as "scores clear the bars" only. Decide using labeled data.
    parity_require_flag: bool = field(default_factory=lambda: _env("PARITY_REQUIRE_FLAG", "true").lower() not in ("0", "false", "no"))
    ssim_min: float = 0.0               # ... and (optional) SSIM >= this. Calibrate in Phase 3/4, then raise.
    ssim_target: float = 0.90           # stop rule for the metrics-only ablation (content-masked SSIM); calibrate on your data

    # --- images sent to the model ---
    tile_height: int = 900              # tall pages are sent as 1280x900 tiles so no detail is downscaled
    max_tiles: int = 5


def get_settings(**overrides) -> Settings:
    """Fresh settings (reads env at call time); keyword overrides win."""
    s = Settings()
    if overrides:
        from dataclasses import replace
        s = replace(s, **overrides)
    return s
