"""CLI: reproduce ONE mockup.

    python -m src.run --input path/to/mockup.png --out outputs/run1 --max-iter 5
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .config import OUTPUT_DIR, get_settings
from .errors import LLMAuthError
from .logging_setup import setup_logging
from .pipeline import run_sample
from .renderer import Renderer


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Reproduce a UI mockup as HTML with a render-and-verify agent loop.")
    p.add_argument("--input", required=True, help="path to the mockup image (PNG/JPG)")
    p.add_argument("--out", default=None, help="output folder (default: outputs/<image name>)")
    p.add_argument("--max-iter", type=int, default=None, help="max attempts (default from config: 5)")
    p.add_argument("--feedback", choices=["judge", "metrics"], default="judge",
                   help="judge = full agent (Vision-LLM feedback); metrics = ablation (SSIM + diff map only)")
    p.add_argument("--model", default=None, help="generator model (default GENERATOR_MODEL / claude-sonnet-5-5)")
    p.add_argument("--judge-model", default=None, help="judge model (default JUDGE_MODEL / claude-sonnet-5-5)")
    p.add_argument("--max-cost-usd", type=float, default=None, help="hard cost cap for this mockup (default 1.00)")
    p.add_argument("-v", "--verbose", action="store_true")
    return p


def main(argv: list[str] | None = None, client=None) -> int:
    args = build_parser().parse_args(argv)
    setup_logging("INFO" if args.verbose else "WARNING")
    src = Path(args.input)
    if not src.exists():
        print(f"error: {src} not found", file=sys.stderr)
        return 2
    overrides = {k: v for k, v in dict(generator_model=args.model, judge_model=args.judge_model).items() if v}
    settings = get_settings(**overrides)
    out = Path(args.out) if args.out else OUTPUT_DIR / src.stem
    if client is None:
        from .llm import make_client
        try:
            client = make_client(settings)
        except LLMAuthError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2

    def show(a: dict) -> None:
        j = a["judge"]
        judged = f" judge={j['overall']}/10 parity={j['parity']}" if j else ""
        print(f"  attempt {a['iteration'] + 1}: ssim={a['ssim']:.3f}{judged}  cost=${a['cost_usd']:.3f}")

    print(f"Reproducing {src.name} (generator={settings.generator_model}, judge={settings.judge_model}, feedback={args.feedback})")
    try:
        with Renderer() as r:
            res = run_sample(src, out, client, r, settings, feedback_mode=args.feedback, max_iterations=args.max_iter,
                             budget_usd=args.max_cost_usd, on_attempt=show)
    except LLMAuthError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(f"\nstop reason : {res.stop_reason}   attempts: {res.attempts}   time: {res.seconds:.0f}s   cost: ${res.cost_usd:.3f}")
    if res.best is None:
        print("no usable output was produced")
        return 1
    print(f"final HTML  : {out / 'final.html'}\nfinal render: {out / 'final.png'}\nfull log    : {out / 'result.json'}")
    return 0 if res.success else 1


if __name__ == "__main__":
    raise SystemExit(main())
