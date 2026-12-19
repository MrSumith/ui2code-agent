"""How far can the Vision-LLM judge be trusted? Compare it with your own labels.

    python -m eval.validate_judge --run final
Reports accuracy, precision, recall, F1, Cohen's kappa vs your y/n labels, and how judge scores track SSIM.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from scipy.stats import spearmanr

from src.config import LABELS_DIR, REPORTS_DIR, RUNS_DIR, get_settings
from dataclasses import replace

from src.judge import verdict_passed

YES, NO = {"y", "yes", "1", "true", "t"}, {"n", "no", "0", "false", "f"}


def confusion_metrics(human: list[bool], judge: list[bool]) -> dict:
    tp = sum(h and j for h, j in zip(human, judge)); tn = sum((not h) and (not j) for h, j in zip(human, judge))
    fp = sum((not h) and j for h, j in zip(human, judge)); fn = sum(h and (not j) for h, j in zip(human, judge))
    n = len(human)
    acc = (tp + tn) / n if n else float("nan")
    prec = tp / (tp + fp) if tp + fp else float("nan")
    rec = tp / (tp + fn) if tp + fn else float("nan")
    f1 = 2 * prec * rec / (prec + rec) if prec == prec and rec == rec and prec + rec else float("nan")
    pe = (((tp + fn) / n) * ((tp + fp) / n) + ((tn + fp) / n) * ((tn + fn) / n)) if n else float("nan")
    kappa = (acc - pe) / (1 - pe) if n and pe != 1 else float("nan")
    return dict(n=n, tp=tp, tn=tn, fp=fp, fn=fn, accuracy=acc, precision=prec, recall=rec, f1=f1, kappa=kappa)


def rule_sweep(human: list[bool], verdicts: list[dict], settings) -> list[dict]:
    rows = []
    for flag in (True, False):
        for t in (6, 7, 8, 9):
            s = replace(settings, parity_overall_min=t, parity_require_flag=flag)
            m = confusion_metrics(human, [verdict_passed(x, s) for x in verdicts])
            rows.append({"flag": "yes" if flag else "no", "t": t, **{k: m[k] for k in ("accuracy", "precision", "recall", "kappa")}})
    return rows


def ssim_vs_judge(run: str, runs_dir: Path) -> tuple[float, int]:
    xs, ys = [], []
    for f in (runs_dir / run / "agent").glob("results.jsonl"):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                for s, o in zip(row["ssim_by_attempt"], row["overall_by_attempt"]):
                    if o is not None:
                        xs.append(s); ys.append(o)
    if len(xs) < 3:
        return float("nan"), len(xs)
    return float(spearmanr(xs, ys).statistic), len(xs)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--runs-dir", default=str(RUNS_DIR))
    ap.add_argument("--labels-dir", default=str(LABELS_DIR))
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    settings = get_settings()
    base = Path(args.labels_dir) / args.run
    key = json.loads((base / "key.json").read_text(encoding="utf-8"))
    human, judge_pass, h_scores, j_scores, verdicts, skipped = [], [], [], [], [], 0
    with (base / "labels.csv").open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            v = row["human_parity"].strip().lower()
            if v not in YES | NO:
                skipped += 1
                continue
            human.append(v in YES)
            verdicts.append(key[row["pair_id"]]["judge"])
            judge_pass.append(verdict_passed(key[row["pair_id"]]["judge"], settings))
            if row["human_score"].strip():
                h_scores.append(float(row["human_score"])); j_scores.append(key[row["pair_id"]]["judge"]["overall"])
    if not human:
        raise SystemExit(f"no labeled rows in {base}/labels.csv (fill human_parity with y or n)")
    m = confusion_metrics(human, judge_pass)
    n_yes, n_no = sum(human), len(human) - sum(human)
    one_sided = min(n_yes, n_no) < 5
    rho, n_rho = ssim_vs_judge(args.run, Path(args.runs_dir))
    lines = [f"# Judge validation: {args.run}\n", f"Labeled pairs used: {m['n']} (skipped unlabeled: {skipped}). "
             f"You said parity = yes for {n_yes} and no for {n_no}.\n"]
    if one_sided:
        lines += [f"> **WARNING: your labels are one-sided ({n_yes} yes / {n_no} no).** Precision, recall, F1 and kappa are not "
                  "meaningful with so few examples of one class (accuracy here just equals the share of pairs on which you "
                  "and the judge agree). Re-run `eval.make_label_sheet` (it now samples across the judge's score range), label "
                  "with the strict rule in its docstring, and fill human_score for every pair.\n"]
    lines += [f"Parity rule used: overall >= {settings.parity_overall_min}, every dimension >= {settings.parity_dim_min}, "
              f"judge flag {'required' if settings.parity_require_flag else 'not required'}.\n",
              "| metric | value |", "|---|---|"]
    lines += [f"| {k} | {v:.3f} |" if isinstance(v, float) else f"| {k} | {v} |" for k, v in m.items() if k != "n"]
    if len(h_scores) >= 3:
        mae = sum(abs(h - j) for h, j in zip(h_scores, j_scores)) / len(h_scores)
        within1 = sum(abs(h - j) <= 1 for h, j in zip(h_scores, j_scores)) / len(h_scores)
        sp = spearmanr(h_scores, j_scores).statistic if len(set(h_scores)) > 1 and len(set(j_scores)) > 1 else float("nan")
        lines += [f"| spearman(human score, judge overall) | {sp:.3f} (n={len(h_scores)}) |",
                  f"| mean abs. error, judge overall vs human score | {mae:.2f} points |",
                  f"| judge within 1 point of your score | {100 * within1:.0f}% |"]
    lines.append(f"| spearman(SSIM, judge overall) over all attempts | {rho:.3f} (n={n_rho}) |")
    sweep = rule_sweep(human, verdicts, settings)
    lines += ["", "## Which parity rule agrees best with your labels?", "",
              "| judge flag required | overall >= | accuracy | precision | recall | kappa |", "|---|---|---|---|---|---|"]
    lines += [f"| {r['flag']} | {r['t']} | {r['accuracy']:.2f} | {r['precision']:.2f} | {r['recall']:.2f} | {r['kappa']:.2f} |" for r in sweep]
    lines += ["", "Choosing a rule from the same labels you evaluate on flatters it. Pick the rule, then confirm it on a fresh labeled set.", ""]
    lines += ["", "Precision = when the judge says parity, how often you agree. Recall = of the pages you accept, how many the judge accepts.",
              "If precision is low the loop stops too early (judge too lenient); if recall is low it keeps refining pages that are fine."]
    out = Path(args.out) if args.out else REPORTS_DIR / args.run
    out.mkdir(parents=True, exist_ok=True)
    (out / "judge_validation.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
