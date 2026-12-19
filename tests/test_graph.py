import json

from src.pipeline import run_sample
from tests.fakes import BAD_HTML, ScriptedClient, verdict

GOOD = verdict(9)


def run(renderer, sample, tmp_path, client, settings, **kw):
    return run_sample(sample.mockup_path, tmp_path / "run", client, renderer, settings, **kw)


def test_stops_immediately_on_parity(renderer, sample, gt_html, tmp_path, settings):
    c = ScriptedClient([gt_html], [GOOD])
    r = run(renderer, sample, tmp_path, c, settings)
    assert r.success and r.stop_reason == "parity" and r.attempts == 1
    assert r.best["ssim"] > 0.995
    assert (tmp_path / "run/final.html").exists() and (tmp_path / "run/final.png").exists()
    assert c.n_gen == 1 and c.n_judge == 1
    assert json.loads((tmp_path / "run/result.json").read_text())["success"] is True


def test_refines_using_judge_feedback_until_parity(renderer, sample, gt_html, tmp_path, settings):
    c = ScriptedClient([BAD_HTML, gt_html], [verdict(3, fixes=["navbar is 20px too short"]), GOOD])
    r = run(renderer, sample, tmp_path, c, settings)
    assert r.success and r.attempts == 2
    assert r.history[0]["score"] < r.history[1]["score"]
    refine_call = [x for x in c.calls if x["tool"] is None][1]
    prompt = refine_call["content"][-1]["text"]
    assert "navbar is 20px too short" in prompt and "wrong page" in prompt      # fixes + current code are sent
    assert sum(b["type"] == "image" for b in refine_call["content"]) >= 2        # target + current render


def test_max_iterations_returns_best_attempt_not_last(renderer, sample, tmp_path, settings):
    # attempt scores (overall): 5, 8 (but judge says no parity), 6  -> best must be attempt 1
    c = ScriptedClient([BAD_HTML], [verdict(5), verdict(8, parity=False), verdict(6)])
    r = run(renderer, sample, tmp_path, c, settings, max_iterations=3)
    assert not r.success and r.stop_reason == "max_iterations" and r.attempts == 3
    assert r.best["iteration"] == 1
    assert r.final_judge["overall"] == 8


def test_plateau_stops_early(renderer, sample, tmp_path, settings):
    c = ScriptedClient([BAD_HTML], [verdict(5, parity=False)])
    r = run(renderer, sample, tmp_path, c, settings, max_iterations=8)
    assert r.stop_reason == "plateau" and r.attempts == 3        # first attempt + patience(2) without improvement
    assert c.n_gen == 3                                          # and no API money spent beyond that


def test_cost_budget_stops_loop(renderer, sample, tmp_path, settings):
    c = ScriptedClient([BAD_HTML], [verdict(3), verdict(4), verdict(5)], gen_usage=(50_000, 50_000))
    r = run(renderer, sample, tmp_path, c, settings, budget_usd=0.05, max_iterations=5)
    assert r.stop_reason == "budget" and r.attempts == 1 and r.cost_usd > 0.05


def test_bad_first_generation_is_a_clean_error_not_a_crash(renderer, sample, tmp_path, settings):
    class Refuses(ScriptedClient):
        def complete(self, **kw):
            resp = super().complete(**kw)
            resp.text = "Sorry, I can't help with that."
            return resp
    r = run(renderer, sample, tmp_path, Refuses([BAD_HTML]), settings)
    assert not r.success and r.attempts == 0 and r.best is None and r.stop_reason.startswith("error: GenerationError")


def test_truncated_output_is_reported(renderer, sample, gt_html, tmp_path, settings):
    r = run(renderer, sample, tmp_path, ScriptedClient([gt_html], [GOOD], stop_reason="max_tokens"), settings)
    assert r.stop_reason.startswith("error") and "truncated" in r.stop_reason


def test_error_after_good_attempt_keeps_best(renderer, sample, tmp_path, settings):
    class FailsOnRefine(ScriptedClient):
        def complete(self, **kw):
            if kw.get("tool") is None and self._g >= 1:
                self._g += 1
                resp = super().complete(**kw)
                resp.text = "no html here"
                return resp
            return super().complete(**kw)
    r = run(renderer, sample, tmp_path, FailsOnRefine([BAD_HTML], [verdict(4)]), settings)
    assert r.stop_reason.startswith("error") and r.best is not None and r.best["iteration"] == 0
    assert (tmp_path / "run/final.html").exists()


def test_metrics_only_mode_uses_no_judge_in_loop_and_judges_final_once(renderer, sample, gt_html, tmp_path, settings):
    c = ScriptedClient([BAD_HTML, gt_html], [verdict(9)])
    r = run(renderer, sample, tmp_path, c, settings, feedback_mode="metrics")
    assert r.success and r.stop_reason == "parity" and r.attempts == 2   # reached via SSIM target
    assert c.n_judge == 1                                                # only the final comparable score
    assert r.final_judge["overall"] == 9
    refine_call = [x for x in c.calls if x["tool"] is None][1]
    assert sum(b["type"] == "image" for b in refine_call["content"]) >= 3  # target, render, diff map


def test_on_attempt_callback_fires_per_attempt(renderer, sample, tmp_path, settings):
    seen = []
    c = ScriptedClient([BAD_HTML], [verdict(3), verdict(5), verdict(6)])
    run(renderer, sample, tmp_path, c, settings, max_iterations=3, on_attempt=seen.append)
    assert [a["iteration"] for a in seen] == [0, 1, 2]


def test_cost_is_tracked_per_call(renderer, sample, gt_html, tmp_path, settings):
    c = ScriptedClient([gt_html], [GOOD], gen_usage=(1_000_000, 0), judge_usage=(0, 1_000_000))
    r = run(renderer, sample, tmp_path, c, settings)
    assert abs(r.cost_usd - (2.0 + 10.0)) < 1e-6       # 1M input + 1M output on Sonnet pricing
