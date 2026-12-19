"""Run the agent over the benchmark (or a cheap subset) and record one row per mockup.

Examples
  python -m eval.run_benchmark --subset smoke --dry-run                 # estimate cost, spend nothing
  python -m eval.run_benchmark --run-name dev1 --subset dev --model claude-haiku-5-5 --judge-model claude-haiku-5-5
  python -m eval.run_benchmark --run-name final --subset lean --mode agent
  python -m eval.run_benchmark --run-name final --subset lean --mode agent_ssim     # ablation: no judge feedback

Runs are resumable: re-running the same command skips mockups that already have a result.
Output: eval/runs/<run-name>/<mode>/results.jsonl  (+ one folder per mockup with every attempt's HTML/PNG)
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from src.config import RUNS_DIR, get_settings
from src.dataset import SUBSET_PRESETS, select_samples
from src.errors import LLMAuthError
from src.estimate import estimate, format_estimate
from src.graph import _passed
from src.judge import DIMENSIONS
from src.logging_setup import setup_logging
from src.pipeline import RunResult, run_sample
from src.renderer import Renderer

MODES = {"agent": "judge", "agent_ssim": "metrics", "baseline": "judge"}   # mode -> feedback mode


def build_row(run: str, mode: str, sample, res: RunResult, settings) -> dict:
    h = res.history
    final = res.final_judge
    final_parity = bool(final and _passed(final, settings) and res.best["ssim"] >= settings.ssim_min)
    first = h[0] if h else None
    return {
        "run": run, "mode": mode, "id": sample.id, "tier": sample.tier, "slug": sample.slug,
        "stop_reason": res.stop_reason, "attempts": res.attempts, "loop_success": res.success,
        "first_ssim": first["ssim"] if first else None,
        "first_overall": first["judge"]["overall"] if first and first["judge"] else None,
        "first_parity": first["passed"] if first and first["judge"] else None,
        "first_flag": first["judge"]["parity"] if first and first["judge"] else None,
        "final_flag": final["parity"] if final else None,
        "final_min_dim": min(final[d] for d in DIMENSIONS) if final else None,
        "final_ssim": res.best["ssim"] if res.best else None,
        "final_overall": final["overall"] if final else None,
        "final_parity": final_parity,
        "ssim_by_attempt": [x["ssim"] for x in h],
        "overall_by_attempt": [x["judge"]["overall"] if x["judge"] else None for x in h],
        "passed_by_attempt": [x["passed"] for x in h],
        "cost_usd": res.cost_usd, "input_tokens": res.input_tokens, "output_tokens": res.output_tokens,
        "seconds": res.seconds, "generator_model": res.generator_model, "judge_model": res.judge_model,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }


def load_rows(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()] if path.exists() else []


def main(argv: list[str] | None = None, client=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-name", default="run1")
    ap.add_argument("--mode", choices=list(MODES), default="agent",
                    help="agent = full loop; agent_ssim = ablation without judge feedback; baseline = single shot")
    ap.add_argument("--subset", choices=list(SUBSET_PRESETS), default="dev",
                    help="smoke=3 mockups, dev=12, lean=24, full=50 (stratified across tiers)")
    ap.add_argument("--per-tier", type=int, default=None,
                    help="take N evenly spaced mockups from EACH tier (overrides --subset), e.g. --per-tier 5 = 15 mockups")
    ap.add_argument("--tier", choices=["simple", "medium", "complex"])
    ap.add_argument("--ids", nargs="*", help="explicit sample ids (overrides --subset)")
    ap.add_argument("--max-iter", type=int, default=None)
    ap.add_argument("--model", default=None, help="generator model")
    ap.add_argument("--judge-model", default=None)
    ap.add_argument("--max-cost-usd", type=float, default=5.0, help="stop launching new mockups once this run's total reaches it")
    ap.add_argument("--per-sample-cost-usd", type=float, default=None)
    ap.add_argument("--retry-errors", action="store_true",
                    help="re-run mockups whose previous result was an error (e.g. truncated output); other rows are kept")
    ap.add_argument("--dry-run", action="store_true", help="print the cost estimate and exit")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)
    setup_logging("INFO" if args.verbose else "WARNING")

    overrides = {k: v for k, v in dict(generator_model=args.model, judge_model=args.judge_model).items() if v}
    if args.per_sample_cost_usd:
        overrides["max_cost_usd_per_sample"] = args.per_sample_cost_usd
    settings = get_settings(**overrides)
    max_it = 1 if args.mode == "baseline" else args.max_iter
    samples = select_samples(args.subset, args.tier, args.ids, per_tier=args.per_tier)
    fb = MODES[args.mode]

    est = estimate(samples, settings, mode=fb, max_iterations=max_it or settings.max_iterations,
                   expected_attempts=1.0 if args.mode == "baseline" else 2.5)
    print(format_estimate(est, settings))
    if args.dry_run:
        return 0

    out_dir = RUNS_DIR / args.run_name / args.mode
    out_dir.mkdir(parents=True, exist_ok=True)
    results_path = out_dir / "results.jsonl"
    rows = load_rows(results_path)
    if args.retry_errors:
        failed = [x["id"] for x in rows if str(x["stop_reason"]).startswith("error")]
        rows = [x for x in rows if x["id"] not in failed]
        results_path.write_text("".join(json.dumps(x) + "\n" for x in rows), encoding="utf-8")
        print(f"--retry-errors: will re-run {len(failed)} errored mockup(s): {failed}")
    done = {r["id"] for r in rows}
    spent = sum(r["cost_usd"] for r in rows)
    todo = [s for s in samples if s.id not in done]
    print(f"Parity rule: overall >= {settings.parity_overall_min}, every dimension >= {settings.parity_dim_min}, "
          f"judge parity flag {'required' if settings.parity_require_flag else 'NOT required'}")
    print(f"\n{len(samples)} mockups selected, {len(done & {s.id for s in samples})} already done, {len(todo)} to run. "
          f"Run cap ${args.max_cost_usd:.2f} (already spent ${spent:.2f}).\n")

    if client is None and todo:
        from src.llm import make_client
        try:
            client = make_client(settings)
        except LLMAuthError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2

    try:
        with Renderer() as renderer, results_path.open("a", encoding="utf-8") as fh:
            for n, s in enumerate(todo, 1):
                if spent >= args.max_cost_usd:
                    print(f"\nRun cost cap ${args.max_cost_usd:.2f} reached; stopping. Re-run with a higher --max-cost-usd to continue.")
                    break
                res = run_sample(s.mockup_path, out_dir / s.id, client, renderer, settings, feedback_mode=fb, max_iterations=max_it)
                row = build_row(args.run_name, args.mode, s, res, settings)
                fh.write(json.dumps(row) + "\n")
                fh.flush()
                rows.append(row)
                spent += res.cost_usd
                print(f"[{n}/{len(todo)}] {s.id:34s} {res.stop_reason:15s} attempts={res.attempts} "
                      f"final={row['final_overall']}/10 ssim={row['final_ssim']} ${res.cost_usd:.3f}  (run total ${spent:.2f})")
    except LLMAuthError as e:
        print(f"\nfatal: {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\ninterrupted; completed mockups are saved. Re-run the same command to resume.")
        return 130

    ok = [r for r in rows if r["final_parity"]]
    print(f"\nDone: {len(rows)} mockups, final parity {len(ok)}/{len(rows)}, total cost ${sum(r['cost_usd'] for r in rows):.2f}")
    print(f"Next: python -m eval.analyze --runs {args.run_name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
