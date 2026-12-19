from pathlib import Path

from streamlit.testing.v1 import AppTest

from src import llm
from tests.fakes import BAD_HTML, ScriptedClient, verdict

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def test_app_loads_and_lists_benchmark():
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert any(b.label == "Run agent" for b in at.button)


def test_app_runs_agent_end_to_end_with_fake_client(monkeypatch, gt_html):
    monkeypatch.setattr(llm, "make_client", lambda settings=None: ScriptedClient([BAD_HTML, gt_html], [verdict(4, fixes=["fix nav"]), verdict(9)]))
    at = AppTest.from_file(APP, default_timeout=120).run()
    [b for b in at.button if b.label == "Run agent"][0].click().run()
    assert not at.exception
    assert any("Parity reached after 2 attempt" in m.value for m in at.success), [m.value for m in at.error + at.warning]


def test_app_reports_missing_key_instead_of_hanging(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    at = AppTest.from_file(APP, default_timeout=60).run()
    [b for b in at.button if b.label == "Run agent"][0].click().run()
    assert any("ANTHROPIC_API_KEY" in e.value for e in at.error)
