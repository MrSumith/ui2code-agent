"""Turn raw results into tables and charts (the numbers that go on your resume).

    python -m eval.analyze --runs final
    python -m eval.analyze --runs final_haiku final_sonnet     # model comparison
Writes eval/reports/<first-run>/summary.md, summary.csv and PNG charts.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from src.config import REPORTS_DIR, RUNS_DIR  # noqa: E402

TIERS = ["simple", "medium", "complex"]


def load(runs: list[str], runs_dir: Path = RUNS_DIR) -> pd.DataFrame:
    rows = []
    for run in runs:
        for f in sorted((runs_dir / run).glob("*/results.jsonl")):
            rows += [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
    if not rows:
        raise SystemExit(f"no results found for runs {runs} under {runs_dir}")
    return pd.DataFrame(rows)


def md_table(df: pd.DataFrame, floatfmt: str = "{:.2f}") -> str:
    cols = list(df.columns)
    fmt = {c: ("{:.4f}" if "cost" in str(c) else "{:.0f}" if "seconds" in str(c) else floatfmt) for c in cols}
    cell = lambda c, v: "n/a" if isinstance(v, float) and pd.isna(v) else fmt[c].format(v) if isinstance(v, float) else str(v)
    lines = ["| " + " | ".join(map(str, cols)) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for _, r in df.iterrows():
        lines.append("| " + " | ".join(cell(c, v) for c, v in zip(cols, r)) + " |")
    return "\n".join(lines)


def pct(x) -> str:
    return "n/a" if pd.isna(x) else f"{100 * x:.0f}%"


def loop_vs_noloop(df: pd.DataFrame) -> pd.DataFrame:
    """Attempt 1 of the agent run IS the single-shot baseline (same prompt, same model), so one run gives both."""
    a = df[df["mode"] == "agent"]
    out = []
    for tier in [*TIERS, "ALL"]:
        g = a if tier == "ALL" else a[a["tier"] == tier]
        if g.empty:
            continue
        first, final = g["first_overall"].mean(), g["final_overall"].mean()
        out.append({
            "tier": tier, "n": len(g),
            "parity_no_loop": pct(g["first_parity"].astype(float).mean()),
            "parity_with_loop": pct(g["final_parity"].astype(float).mean()),
            "overall_no_loop": first, "overall_with_loop": final,
            "overall_lift": "n/a" if not first else f"{100 * (final - first) / first:+.0f}%",
            "ssim_no_loop": g["first_ssim"].mean(), "ssim_with_loop": g["final_ssim"].mean(),
            "avg_attempts": g["attempts"].mean(),
            "avg_attempts_to_parity": g.loc[g["loop_success"], "attempts"].mean(),
            "cost_per_mockup_usd": g["cost_usd"].mean(), "seconds_per_mockup": g["seconds"].mean(),
        })
    return pd.DataFrame(out)


def ablation(df: pd.DataFrame) -> pd.DataFrame:
    out = []
    for (run, mode), g in df.groupby(["run", "mode"]):
        out.append({"run": run, "mode": mode, "n": len(g), "final_parity": pct(g["final_parity"].astype(float).mean()),
                    "final_overall": g["final_overall"].mean(), "final_ssim": g["final_ssim"].mean(),
                    "attempts": g["attempts"].mean(), "cost_per_mockup_usd": g["cost_usd"].mean(),
                    "generator": g["generator_model"].iloc[0]})
    return pd.DataFrame(out)


def parity_within_k(df: pd.DataFrame, max_k: int = 8) -> pd.DataFrame:
    a = df[df["mode"] == "agent"]
    if a.empty:
        return pd.DataFrame()
    max_k = min(max_k, int(a["attempts"].max()) or 1)
    rows = []
    for k in range(1, max_k + 1):
        hit = a["passed_by_attempt"].apply(lambda p: any(p[:k]))
        rows.append({"attempts_allowed": k, "parity_rate": pct(hit.mean()), "_rate": hit.mean()})
    return pd.DataFrame(rows)


def fidelity_thresholds(df: pd.DataFrame) -> pd.DataFrame:
    """Graded alternative to strict parity: share of mockups whose judge score reaches t/10, first attempt vs final.
    Errors count as misses (denominator is every mockup), so nothing is hidden."""
    a = df[df["mode"] == "agent"]
    out = []
    for tier in [*TIERS, "ALL"]:
        g = a if tier == "ALL" else a[a["tier"] == tier]
        if g.empty:
            continue
        row = {"tier": tier, "n": len(g)}
        for t in (7, 8, 9):
            row[f"score>={t} single shot"] = f"{int((g['first_overall'].fillna(-1) >= t).sum())}/{len(g)}"
            row[f"score>={t} with loop"] = f"{int((g['final_overall'].fillna(-1) >= t).sum())}/{len(g)}"
        out.append(row)
    return pd.DataFrame(out)


def reach_within_k(df: pd.DataFrame, t: int = 8, max_k: int = 8) -> pd.DataFrame:
    a = df[df["mode"] == "agent"]
    if a.empty:
        return pd.DataFrame()
    max_k = min(max_k, int(a["attempts"].max()) or 1)
    rows = []
    for k in range(1, max_k + 1):
        hit = a["overall_by_attempt"].apply(lambda s: any(o is not None and o >= t for o in s[:k]))
        rows.append({"attempts_allowed": k, f"reached score>={t}": f"{int(hit.sum())}/{len(a)}"})
    return pd.DataFrame(rows)


def judge_flag_diagnostics(df: pd.DataFrame, runs_dir: Path) -> pd.DataFrame:
    """WHY did (or didn't) attempts pass? Reads every judged attempt and splits the parity rule into its parts."""
    atts = []
    for _, r in df[df["mode"] == "agent"].iterrows():
        f = runs_dir / r["run"] / r["mode"] / r["id"] / "result.json"
        if f.exists():
            for h in json.loads(f.read_text(encoding="utf-8"))["history"]:
                if h.get("judge"):
                    j = h["judge"]
                    atts.append({"overall": j["overall"], "flag": bool(j["parity"]),
                                 "min_dim": min(j[d] for d in ("layout", "spacing", "color", "typography", "content"))})
    if not atts:
        return pd.DataFrame()
    d = pd.DataFrame(atts)
    hi = d[d["overall"] >= 8]
    rows = [
        {"measure": "judged attempts", "value": str(len(d))},
        {"measure": "judge parity flag = true", "value": f"{int(d['flag'].sum())}/{len(d)}"},
        {"measure": "attempts with overall >= 8", "value": f"{len(hi)}/{len(d)}"},
        {"measure": "  ...of those, flag = true", "value": f"{int(hi['flag'].sum())}/{len(hi)}" if len(hi) else "n/a"},
        {"measure": "  ...of those, min dimension >= 6", "value": f"{int((hi['min_dim'] >= 6).sum())}/{len(hi)}" if len(hi) else "n/a"},
    ]
    return pd.DataFrame(rows)


def best_so_far(series: list, n: int, key=float) -> list:
    out, cur = [], None
    for i in range(n):
        v = series[i] if i < len(series) else None
        if v is not None:
            cur = v if cur is None else max(cur, v)
        out.append(cur)
    return out


def make_charts(df: pd.DataFrame, out: Path) -> list[Path]:
    paths = []
    a = df[df["mode"] == "agent"]
    if not a.empty:
        fig, ax = plt.subplots(figsize=(6.5, 4))
        w, xs = 0.38, range(len(TIERS))
        no = [a[a.tier == t]["first_parity"].astype(float).mean() * 100 for t in TIERS]
        lp = [a[a.tier == t]["final_parity"].astype(float).mean() * 100 for t in TIERS]
        ax.bar([x - w / 2 for x in xs], no, w, label="single shot (no loop)")
        ax.bar([x + w / 2 for x in xs], lp, w, label="agent loop")
        ax.set_xticks(list(xs)); ax.set_xticklabels(TIERS); ax.set_ylabel("% reaching visual parity"); ax.set_ylim(0, 105)
        ax.set_title("Visual parity: loop vs single shot"); ax.legend(); fig.tight_layout()
        p = out / "parity_by_tier.png"; fig.savefig(p, dpi=150); plt.close(fig); paths.append(p)

        fig, ax = plt.subplots(figsize=(6.5, 4))
        n = int(a["attempts"].max())
        for t in TIERS:
            g = a[a.tier == t]
            if g.empty:
                continue
            curves = [best_so_far(r, n) for r in g["overall_by_attempt"]]
            # a run that stopped early (e.g. reached parity) keeps its best score for later attempts
            m = [sum(c[i] for c in curves if c[i] is not None) / max(1, sum(c[i] is not None for c in curves)) for i in range(n)]
            ax.plot(range(1, n + 1), m, marker="o", label=t)
        ax.set_xlabel("attempt"); ax.set_ylabel("best judge score so far (0-10)"); ax.set_ylim(0, 10.5)
        ax.set_title("Quality by attempt"); ax.legend(); fig.tight_layout()
        p = out / "score_by_attempt.png"; fig.savefig(p, dpi=150); plt.close(fig); paths.append(p)

    fig, ax = plt.subplots(figsize=(6.5, 4))
    for (run, mode), g in df.groupby(["run", "mode"]):
        ax.bar([f"{run}\n{mode}\n{t}" for t in TIERS if (g.tier == t).any()],
               [g[g.tier == t]["cost_usd"].mean() for t in TIERS if (g.tier == t).any()], alpha=0.8)
    ax.set_ylabel("USD per mockup"); ax.set_title("Cost per mockup"); ax.tick_params(axis="x", labelsize=6); fig.tight_layout()
    p = out / "cost_per_mockup.png"; fig.savefig(p, dpi=150); plt.close(fig); paths.append(p)
    return paths


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--runs-dir", default=str(RUNS_DIR))
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    df = load(args.runs, Path(args.runs_dir))
    out = Path(args.out) if args.out else REPORTS_DIR / args.runs[0]
    out.mkdir(parents=True, exist_ok=True)

    sections = [f"# Results: {', '.join(args.runs)}\n", f"{len(df)} mockup runs. Parity = judge says parity and scores clear the configured bars.\n"]
    lv = loop_vs_noloop(df)
    if not lv.empty:
        sections += ["## Agent loop vs single shot (attempt 1 = single shot)\n", md_table(lv)]
        lv.to_csv(out / "summary.csv", index=False)
    ft = fidelity_thresholds(df)
    if not ft.empty:
        sections += ["\n## Graded fidelity: share of mockups reaching a judge score (single shot vs loop)\n",
                     "Strict parity needs the judge's parity flag; this table shows quality without it. Errors count as misses.\n", md_table(ft)]
    rk = reach_within_k(df, 8)
    if not rk.empty:
        sections += ["\n## Reached judge score >= 8 within k attempts\n", md_table(rk)]
    diag = judge_flag_diagnostics(df, Path(args.runs_dir))
    if not diag.empty:
        sections += ["\n## Why strict parity passed or failed (judge-flag diagnostics)\n",
                     "If many attempts score >= 8 but the flag is rarely true, the judge's flag is stricter than its scores; "
                     "validate against your own labels before choosing a parity rule.\n", md_table(diag)]
    sections += ["\n## Run / mode comparison (use for the SSIM-only ablation and model comparison)\n",
                 "`final_overall` is the SAME judge scoring the final render in both modes, so compare that column. In `agent_ssim` the loop "
                 "stops when SSIM reaches the target, a different bar, so its `loop_success`/stop reason is not comparable.\n", md_table(ablation(df))]
    k = parity_within_k(df)
    if not k.empty:
        sections += ["\n## Parity rate within k attempts\n", md_table(k[["attempts_allowed", "parity_rate"]])]
    reasons = df.groupby(["mode", "stop_reason"]).size().reset_index(name="count")
    sections += ["\n## Why runs stopped\n", md_table(reasons)]
    failed = df[~df["final_parity"].astype(bool)][["run", "mode", "id", "final_overall", "final_ssim", "stop_reason"]]
    if not failed.empty:
        sections += ["\n## Mockups that did not reach parity (read these for your limitations section)\n", md_table(failed)]
    charts = make_charts(df, out)
    sections += ["\n## Charts\n"] + [f"![{c.stem}]({c.name})" for c in charts]
    (out / "summary.md").write_text("\n".join(sections) + "\n", encoding="utf-8")
    print((out / "summary.md").read_text(encoding="utf-8"))
    print(f"\nWrote {out}/summary.md, summary.csv and {len(charts)} charts")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
