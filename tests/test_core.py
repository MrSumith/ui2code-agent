import pytest
from PIL import Image

from src.cost import CostTracker, Usage, price_for
from src.errors import BudgetExceeded, GenerationError, JudgeError
from src.generator import extract_html
from src.images import MAX_IMAGE_BYTES, image_to_block, labeled_image_blocks, tile_image
from src.judge import Verdict, parse_verdict
from src.metrics import compute_metrics


# ---------------- images
def test_tiling_splits_tall_pages_without_resizing():
    tiles = tile_image(Image.new("RGB", (1280, 2000), "white"), 900, 5)
    assert [t.size for t in tiles] == [(1280, 900), (1280, 900), (1280, 200)]


def test_tiling_caps_absurd_heights():
    tiles = tile_image(Image.new("RGB", (1280, 20000), "white"), 900, 5)
    assert len(tiles) == 5


def test_labeled_blocks_alternate_text_and_image(sample, settings):
    blocks = labeled_image_blocks(sample.mockup_path, "Target", settings)
    assert blocks[0]["type"] == "text" and blocks[1]["type"] == "image"
    assert blocks[1]["source"]["media_type"] in ("image/png", "image/jpeg")
    assert len(blocks) % 2 == 0


def test_noisy_image_falls_back_to_jpeg_under_size_limit():
    import numpy as np
    noise = Image.fromarray(np.random.default_rng(0).integers(0, 255, (1500, 1500, 3), dtype="uint8"))
    block = image_to_block(noise)
    import base64
    assert block["source"]["media_type"] == "image/jpeg"
    assert len(base64.b64decode(block["source"]["data"])) < MAX_IMAGE_BYTES


# ---------------- cost
def test_prices_and_arithmetic():
    t = CostTracker()
    assert t.add("claude-sonnet-5-5", Usage(1_000_000, 1_000_000)) == pytest.approx(12.0)
    assert t.add("claude-haiku-5-5", Usage(1_000_000, 1_000_000)) == pytest.approx(0.6)
    assert t.total_usd == pytest.approx(12.6)


def test_budget_enforced():
    t = CostTracker(budget_usd=0.01)
    t.check()
    t.add("claude-sonnet-5-5", Usage(10_000, 10_000))
    assert t.over_budget
    with pytest.raises(BudgetExceeded):
        t.check()


def test_price_env_override(monkeypatch):
    monkeypatch.setenv("PRICE_CLAUDE_HAIKU_5_5", "1.5,7.5")
    assert price_for("claude-haiku-5-5") == (1.5, 7.5)


def test_unknown_model_falls_back_conservatively():
    assert price_for("claude-future-9") == (2.0, 10.0)


# ---------------- metrics
def test_ground_truth_render_matches_mockup_png(renderer, sample, gt_html, tmp_path):
    """The benchmark PNGs must be exactly what the hardened renderer produces from the ground-truth HTML,
    otherwise a perfect model could never reach SSIM 1.0."""
    png = renderer.render_html(gt_html, tmp_path / "gt.png")
    m = compute_metrics(sample.mockup_path, png, tmp_path / "diff.png")
    assert m["ssim"] > 0.995 and m["height_ratio"] == 1.0
    assert (tmp_path / "diff.png").exists()


def test_wrong_page_scores_low_and_height_is_penalized(renderer, sample, tmp_path):
    png = renderer.render_html("<html><body><h1>nope</h1></body></html>", tmp_path / "bad.png")
    m = compute_metrics(sample.mockup_path, png)
    assert m["ssim_global"] > 0.9      # plain SSIM is fooled by flat backgrounds (the reason for the masked metric)...
    assert m["ssim"] < 0.5             # ...while content-masked SSIM is not


def test_metrics_do_not_stretch_size_mismatches(tmp_path):
    a, b = tmp_path / "a.png", tmp_path / "b.png"
    Image.new("RGB", (100, 100), "white").save(a)
    Image.new("RGB", (100, 50), "white").save(b)
    m = compute_metrics(a, b)
    assert m["height_ratio"] == 0.5 and m["ssim"] == pytest.approx(1.0)  # padded with white, not stretched


# ---------------- html extraction
def test_extract_from_fence():
    assert extract_html("Sure!\n```html\n<!DOCTYPE html><html><body>x</body></html>\n```\nDone.").startswith("<!DOCTYPE html>")


def test_extract_raw_with_prose_around():
    out = extract_html("Here you go: <html><body>hi</body></html> hope it helps")
    assert out.strip() == "<html><body>hi</body></html>"


def test_extract_rejects_non_html_and_truncated():
    with pytest.raises(GenerationError):
        extract_html("I cannot do that.")
    with pytest.raises(GenerationError):
        extract_html("```html\n<!DOCTYPE html><html><head><style>a{")


# ---------------- judge parsing
GOOD = dict(layout=9, spacing=8, color=9, typography=9, content=10, overall=9, parity=True, fixes=["x"])


def test_parse_clamps_and_coerces():
    v = parse_verdict({**GOOD, "layout": 14, "spacing": "7.6", "fixes": ["a", "", "b"]})
    assert v.layout == 10 and v.spacing == 8 and v.fixes == ["a", "b"]


def test_parse_rejects_missing_fields():
    with pytest.raises(JudgeError):
        parse_verdict(None)
    with pytest.raises(JudgeError):
        parse_verdict({"overall": 5})


def test_passed_requires_flag_overall_and_every_dimension(settings):
    assert parse_verdict(GOOD).passed(settings)
    assert not parse_verdict({**GOOD, "parity": False}).passed(settings)
    assert not parse_verdict({**GOOD, "overall": 7}).passed(settings)
    assert not parse_verdict({**GOOD, "color": 3}).passed(settings)
    assert isinstance(parse_verdict(GOOD), Verdict)


# ---------------- configurable parity rule
def test_parity_flag_can_be_made_optional():
    from src.config import get_settings
    from src.judge import verdict_passed
    strict = get_settings(parity_require_flag=True)
    relaxed = get_settings(parity_require_flag=False)
    v = {**GOOD, "parity": False, "overall": 8}                 # scores fine, but the judge's flag says "I'd request changes"
    assert not verdict_passed(v, strict) and verdict_passed(v, relaxed)
    assert not verdict_passed({**v, "color": 3}, relaxed)       # dimension floor still applies
    assert not verdict_passed({**v, "overall": 7}, relaxed)


def test_parity_rule_reads_environment(monkeypatch):
    from src.config import get_settings
    monkeypatch.setenv("PARITY_REQUIRE_FLAG", "false")
    monkeypatch.setenv("PARITY_OVERALL_MIN", "7")
    s = get_settings()
    assert s.parity_require_flag is False and s.parity_overall_min == 7
    assert get_settings().max_output_tokens == 16000


def test_loop_stops_at_parity_when_flag_not_required(renderer, sample, gt_html, tmp_path):
    from src.config import get_settings
    from src.pipeline import run_sample
    from tests.fakes import ScriptedClient, verdict
    s = get_settings(parity_require_flag=False)
    c = ScriptedClient([gt_html], [verdict(8, parity=False)])   # exactly the situation seen in a real run
    r = run_sample(sample.mockup_path, tmp_path / "r", c, renderer, s)
    assert r.success and r.stop_reason == "parity" and r.attempts == 1
