from src.dataset import SUBSET_PRESETS, load_benchmark, select_samples
from src.estimate import estimate, format_estimate
from src.config import get_settings
from src.run import main
from tests.fakes import BAD_HTML, ScriptedClient, verdict


def test_cli_end_to_end_with_fake_client(sample, gt_html, tmp_path, capsys, monkeypatch):
    client = ScriptedClient([BAD_HTML, gt_html], [verdict(4, fixes=["fix header"]), verdict(9)])
    rc = main(["--input", str(sample.mockup_path), "--out", str(tmp_path / "o"), "--max-iter", "4"], client=client)
    out = capsys.readouterr().out
    assert rc == 0 and "stop reason : parity" in out and (tmp_path / "o/final.html").exists()


def test_cli_missing_input_and_missing_key(tmp_path, monkeypatch, capsys):
    assert main(["--input", str(tmp_path / "nope.png")]) == 2
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    img = tmp_path / "a.png"
    from PIL import Image
    Image.new("RGB", (10, 10)).save(img)
    assert main(["--input", str(img)]) == 2
    assert "ANTHROPIC_API_KEY" in capsys.readouterr().err


def test_subset_presets_are_stratified_and_deterministic():
    sizes = {name: len(select_samples(name)) for name in SUBSET_PRESETS}
    assert sizes == {"smoke": 3, "dev": 12, "lean": 24, "full": 50}
    a, b = select_samples("dev"), select_samples("dev")
    assert [s.id for s in a] == [s.id for s in b]
    assert {s.tier for s in a} == {"simple", "medium", "complex"} and len({s.theme for s in a}) >= 5   # spans themes


def test_select_by_ids_and_unknown_id():
    ids = [s.id for s in load_benchmark()[:2]]
    assert [s.id for s in select_samples(ids=ids)] == ids
    import pytest
    with pytest.raises(ValueError):
        select_samples(ids=["nope"])


def test_estimate_scales_with_model_price_and_subset():
    sonnet = get_settings(generator_model="claude-sonnet-5-5", judge_model="claude-sonnet-5-5")
    haiku = get_settings(generator_model="claude-haiku-5-5", judge_model="claude-haiku-5-5")
    full, dev = select_samples("full"), select_samples("dev")
    e_full, e_dev, e_haiku = estimate(full, sonnet), estimate(dev, sonnet), estimate(full, haiku)
    assert e_dev.expected_usd < e_full.expected_usd / 3
    assert e_haiku.expected_usd < e_full.expected_usd / 10
    assert e_full.baseline_usd < e_full.expected_usd < e_full.worst_usd
    assert "typical" in format_estimate(e_full, sonnet)


def test_doctor_reports_failures_without_a_key(monkeypatch, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    from src.doctor import main as doctor
    assert doctor([]) == 1
    out = capsys.readouterr().out
    assert "Headless Chromium" in out and "[FAIL] ANTHROPIC_API_KEY" in out and "[ OK ] Benchmark data" in out


def test_per_tier_selection():
    s = select_samples(per_tier=5)
    from collections import Counter
    assert Counter(x.tier for x in s) == {"simple": 5, "medium": 5, "complex": 5}
    assert [x.id for x in s] == [x.id for x in select_samples(per_tier=5)]        # deterministic
    assert select_samples(per_tier=99) == select_samples("full")                  # capped at tier size
    import pytest
    with pytest.raises(ValueError):
        select_samples(per_tier=0)
