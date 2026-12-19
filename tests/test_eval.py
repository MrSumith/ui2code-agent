import csv
import json

import pytest

from eval import analyze, make_label_sheet, run_benchmark, validate_judge
from src.dataset import select_samples
from tests.fakes import BAD_HTML, ScriptedClient, verdict


@pytest.fixture
def runs_dir(tmp_path, monkeypatch):
    d = tmp_path / "runs"
    monkeypatch.setattr(run_benchmark, "RUNS_DIR", d)
    return d


def test_benchmark_runner_resume_cap_and_analysis(runs_dir, tmp_path, sample, gt_html, capsys):
    # three samples, one per tier; fake returns BAD then the (identical-per-sample) ground truth of the first sample.
    ids = [s.id for s in select_samples("smoke")]
    client = ScriptedClient([BAD_HTML, gt_html], [verdict(4, fixes=["fix"]), verdict(9)] )
    # only the first mockup can reach SSIM~1 with gt_html; the others will plateau/ max out: that is fine for plumbing tests
    rc = run_benchmark.main(["--run-name", "t", "--ids", *ids, "--max-iter", "3", "--max-cost-usd", "50"], client=client)
    assert rc == 0
    rows = run_benchmark.load_rows(runs_dir / "t/agent/results.jsonl")
    assert [r["id"] for r in rows] == ids
    r0 = rows[0]
    assert r0["first_overall"] == 4 and r0["final_overall"] == 9 and r0["final_parity"] and r0["attempts"] == 2
    assert r0["first_parity"] is False and len(r0["ssim_by_attempt"]) == 2 and r0["cost_usd"] > 0

    # resume: nothing left to do, no API calls made
    calls_before = len(client.calls)
    run_benchmark.main(["--run-name", "t", "--ids", *ids, "--max-iter", "3"], client=client)
    assert len(client.calls) == calls_before

    # analysis
    out = tmp_path / "report"
    assert analyze.main(["--runs", "t", "--runs-dir", str(runs_dir), "--out", str(out)]) == 0
    md = (out / "summary.md").read_text()
    assert "Agent loop vs single shot" in md and "Parity rate within k attempts" in md
    assert (out / "parity_by_tier.png").exists() and (out / "score_by_attempt.png").exists() and (out / "summary.csv").exists()


def test_run_cost_cap_stops_launching_new_mockups(runs_dir, gt_html):
    ids = [s.id for s in select_samples("smoke")]
    client = ScriptedClient([gt_html], [verdict(9)], gen_usage=(1_000_000, 100_000), judge_usage=(0, 0))   # ~$3 per mockup
    run_benchmark.main(["--run-name", "cap", "--ids", *ids, "--max-cost-usd", "2.5"], client=client)
    assert len(run_benchmark.load_rows(runs_dir / "cap/agent/results.jsonl")) == 1


def test_dry_run_spends_nothing(runs_dir, capsys):
    client = ScriptedClient([BAD_HTML], [verdict(9)])
    assert run_benchmark.main(["--subset", "lean", "--dry-run"], client=client) == 0
    assert not client.calls and "typical" in capsys.readouterr().out


def test_ablation_mode_writes_separate_results(runs_dir, gt_html):
    ids = [select_samples("smoke")[0].id]
    run_benchmark.main(["--run-name", "ab", "--mode", "agent_ssim", "--ids", *ids, "--max-iter", "2"],
                       client=ScriptedClient([gt_html], [verdict(9)]))
    rows = run_benchmark.load_rows(runs_dir / "ab/agent_ssim/results.jsonl")
    assert rows and rows[0]["mode"] == "agent_ssim" and rows[0]["first_overall"] is None and rows[0]["final_overall"] == 9


def test_label_sheet_and_judge_validation_roundtrip(runs_dir, tmp_path, gt_html):
    ids = [select_samples("smoke")[0].id]
    client = ScriptedClient([BAD_HTML, gt_html], [verdict(4, fixes=["x"]), verdict(9)])
    run_benchmark.main(["--run-name", "lab", "--ids", *ids, "--max-iter", "2"], client=client)
    labels_dir = tmp_path / "labels"
    assert make_label_sheet.main(["--run", "lab", "--n", "2", "--runs-dir", str(runs_dir), "--labels-dir", str(labels_dir)]) == 0
    base = labels_dir / "lab"
    assert len(list((base / "pairs").glob("*.png"))) == 2
    key = json.loads((base / "key.json").read_text())
    rows = list(csv.DictReader((base / "labels.csv").open()))
    for r in rows:                      # a perfectly agreeing human: says yes exactly when the judge passes
        r["human_parity"] = "y" if key[r["pair_id"]]["judge"]["overall"] >= 8 else "n"
    with (base / "labels.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)
    out = tmp_path / "rep"
    assert validate_judge.main(["--run", "lab", "--runs-dir", str(runs_dir), "--labels-dir", str(labels_dir), "--out", str(out)]) == 0
    assert "| accuracy | 1.000 |" in (out / "judge_validation.md").read_text()


def test_confusion_metrics_math():
    m = validate_judge.confusion_metrics([True, True, False, False], [True, False, False, True])
    assert (m["tp"], m["tn"], m["fp"], m["fn"]) == (1, 1, 1, 1) and m["accuracy"] == 0.5 and m["kappa"] == 0.0


def _run_two(runs_dir, gt_html, tmp_path):
    ids = [select_samples("smoke")[0].id]
    run_benchmark.main(["--run-name", "d", "--ids", *ids, "--max-iter", "3"],
                       client=ScriptedClient([BAD_HTML, gt_html], [verdict(4, fixes=["x"]), verdict(8, parity=False), verdict(8, parity=False)]))


def test_analysis_explains_why_strict_parity_failed(runs_dir, tmp_path, gt_html):
    _run_two(runs_dir, gt_html, tmp_path)
    out = tmp_path / "rep"
    analyze.main(["--runs", "d", "--runs-dir", str(runs_dir), "--out", str(out)])
    md = (out / "summary.md").read_text()
    assert "Graded fidelity" in md and "score>=8 with loop" in md
    assert "judge-flag diagnostics" in md and "flag = true" in md
    rows = run_benchmark.load_rows(runs_dir / "d/agent/results.jsonl")
    assert rows[0]["final_parity"] is False and rows[0]["final_flag"] is False and rows[0]["final_overall"] == 8


def test_label_sheet_spans_the_judge_score_range(runs_dir, tmp_path, gt_html, capsys):
    _run_two(runs_dir, gt_html, tmp_path)
    make_label_sheet.main(["--run", "d", "--n", "3", "--runs-dir", str(runs_dir), "--labels-dir", str(tmp_path / "L")])
    assert "'<=5': 1" in capsys.readouterr().out          # the bad attempt is included, not only the high-scoring ones


def test_validation_warns_when_labels_are_one_sided(runs_dir, tmp_path, gt_html):
    _run_two(runs_dir, gt_html, tmp_path)
    L = tmp_path / "L"
    make_label_sheet.main(["--run", "d", "--n", "3", "--runs-dir", str(runs_dir), "--labels-dir", str(L)])
    rows = list(csv.DictReader((L / "d/labels.csv").open()))
    for r in rows:
        r["human_parity"], r["human_score"] = "y", "8"
    with (L / "d/labels.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)
    validate_judge.main(["--run", "d", "--runs-dir", str(runs_dir), "--labels-dir", str(L), "--out", str(tmp_path / "rep")])
    md = (tmp_path / "rep/judge_validation.md").read_text()
    assert "WARNING: your labels are one-sided" in md and "Which parity rule agrees best" in md and "within 1 point" in md


def test_retry_errors_reruns_only_failed_mockups(runs_dir, gt_html):
    ids = [s.id for s in select_samples("smoke")][:2]

    class Truncates(ScriptedClient):
        def complete(self, **kw):
            r = super().complete(**kw)
            if self.n_gen == 1 and kw.get("tool") is None:
                r.stop_reason = "max_tokens"
            return r
    run_benchmark.main(["--run-name", "re", "--ids", *ids, "--max-iter", "1"], client=Truncates([gt_html], [verdict(9)]))
    rows = run_benchmark.load_rows(runs_dir / "re/agent/results.jsonl")
    assert rows[0]["stop_reason"].startswith("error") and not rows[1]["stop_reason"].startswith("error")
    good = ScriptedClient([gt_html], [verdict(9)])
    run_benchmark.main(["--run-name", "re", "--ids", *ids, "--max-iter", "1", "--retry-errors"], client=good)
    rows = run_benchmark.load_rows(runs_dir / "re/agent/results.jsonl")
    assert len(rows) == 2 and all(not r["stop_reason"].startswith("error") for r in rows) and good.n_gen == 1
