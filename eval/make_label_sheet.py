"""Create blind labeling material for validating the judge against YOUR eyes.

    python -m eval.make_label_sheet --run final --n 40

Produces eval/labels/<run>/pairs/NN.png (mockup LEFT | render RIGHT), labels.csv to fill in, and key.json
(the judge's answers, kept apart so you label blind). Then:   python -m eval.validate_judge --run final
In labels.csv:
  human_parity: y ONLY if you would ship the right image with NO change requests at normal zoom; otherwise n.
                (Noticing a missing gap or a collapsed widget and still saying y contradicts this: mark it n.)
  human_score : 0-10 for EVERY pair (strongly recommended: it still measures the judge when your y/n are all y).
Pairs are sampled across the judge's score range (not just its passes), so you will see clearly bad ones too.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
from pathlib import Path

from PIL import Image

from src.config import LABELS_DIR, RUNS_DIR


def collect_pairs(run: str, runs_dir: Path = RUNS_DIR) -> list[dict]:
    pairs = []
    for f in (runs_dir / run / "agent").glob("results.jsonl"):
        for line in f.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            res = json.loads((f.parent / row["id"] / "result.json").read_text(encoding="utf-8"))
            for h in res["history"]:
                if h["judge"]:
                    pairs.append({"sample": row["id"], "tier": row["tier"], "iteration": h["iteration"],
                                  "mockup": res["mockup"], "render": str(f.parent / row["id"] / h["png"]),
                                  "judge": h["judge"], "ssim": h["ssim"], "judge_passed_loop": h["passed"]})
    return pairs


def side_by_side(left: str, right: str, out: Path, half_width: int = 800) -> None:
    a, b = Image.open(left).convert("RGB"), Image.open(right).convert("RGB")

    def fit(im: Image.Image) -> Image.Image:
        return im.resize((half_width, max(1, round(im.height * half_width / im.width))), Image.LANCZOS)

    a, b = fit(a), fit(b)
    canvas = Image.new("RGB", (2 * half_width + 20, max(a.height, b.height)), (90, 90, 90))
    canvas.paste(a, (0, 0)); canvas.paste(b, (half_width + 20, 0))
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--runs-dir", default=str(RUNS_DIR))
    ap.add_argument("--labels-dir", default=str(LABELS_DIR))
    args = ap.parse_args(argv)
    pairs = collect_pairs(args.run, Path(args.runs_dir))
    if not pairs:
        raise SystemExit("no judged attempts found; run eval.run_benchmark --mode agent first")
    rng = random.Random(args.seed)
    rng.shuffle(pairs)
    # stratify by the judge's overall score (<=5, 6, 7, 8, >=9) so the labeled set spans good AND bad renders;
    # sampling only "passes" and "fails" gives a one-sided set when the judge rarely passes anything.
    bucket = lambda o: 0 if o <= 5 else 1 if o == 6 else 2 if o == 7 else 3 if o == 8 else 4
    groups: dict[int, list] = {b: [] for b in range(5)}
    for p in pairs:
        groups[bucket(p["judge"]["overall"])].append(p)
    chosen: list = []
    while len(chosen) < args.n and any(groups.values()):
        for b in range(5):
            if groups[b] and len(chosen) < args.n:
                chosen.append(groups[b].pop())
    rng.shuffle(chosen)
    dist = {lab: sum(bucket(p["judge"]["overall"]) == b for p in chosen) for b, lab in enumerate(["<=5", "6", "7", "8", ">=9"])}
    print(f"judge-score mix of the sheet: {dist}")

    base = Path(args.labels_dir) / args.run
    key, rows = {}, []
    for i, p in enumerate(chosen, 1):
        pid = f"{i:02d}"
        side_by_side(p["mockup"], p["render"], base / "pairs" / f"{pid}.png")
        key[pid] = {k: p[k] for k in ("sample", "tier", "iteration", "judge", "ssim")}
        rows.append({"pair_id": pid, "human_parity": "", "human_score": "", "notes": ""})
    with (base / "labels.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["pair_id", "human_parity", "human_score", "notes"])
        w.writeheader(); w.writerows(rows)
    (base / "key.json").write_text(json.dumps(key, indent=2), encoding="utf-8")
    print(f"{len(chosen)} pairs in {base}/pairs. Fill in {base}/labels.csv (y/n per pair), then run eval.validate_judge.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
