"""Streamlit demo:  streamlit run app.py

Upload a mockup (or pick a benchmark page), watch the agent render, compare, and refine it live.
The agent runs in a worker thread (own event loop, which Playwright needs on Windows) and streams
each attempt back through a queue.
"""
from __future__ import annotations

import asyncio
import queue
import sys
import tempfile
import threading
import time
from pathlib import Path

import streamlit as st

from src import llm
from src.config import get_settings
from src.dataset import load_benchmark
from src.errors import LLMAuthError
from src.pipeline import run_sample
from src.renderer import Renderer

st.set_page_config(page_title="UI-to-Code Agent", layout="wide")
st.title("UI-to-Code Visual-Parity Agent")
st.caption("Generates HTML from a screenshot, renders it headlessly, compares it, and refines until a Vision-LLM confirms parity.")

MODELS = ["claude-sonnet-5-5", "claude-haiku-5-5"]

with st.sidebar:
    st.header("Settings")
    gen_model = st.selectbox("Generator model", MODELS, index=0)
    judge_model = st.selectbox("Judge model", MODELS, index=0)
    max_iter = st.slider("Max attempts", 1, 8, 5)
    budget = st.number_input("Cost cap for this run (USD)", 0.05, 20.0, 1.0, 0.05)
    feedback = st.radio("Feedback", ["judge", "metrics"], help="judge = full agent; metrics = SSIM + diff map only (ablation)")

source = st.radio("Mockup source", ["Benchmark sample", "Upload image"], horizontal=True)
mockup_path: str | None = None
if source == "Upload image":
    up = st.file_uploader("Screenshot", type=["png", "jpg", "jpeg"])
    if up:
        tmp = Path(tempfile.mkdtemp()) / "upload.png"
        from PIL import Image
        Image.open(up).convert("RGB").save(tmp)
        mockup_path = str(tmp)
else:
    samples = {s.id: s for s in load_benchmark()}
    choice = st.selectbox("Page", list(samples))
    mockup_path = str(samples[choice].mockup_path)

if mockup_path:
    st.image(mockup_path, caption="Target mockup", width=420)


def worker(mockup: str, out_dir: str, settings, mode: str, max_attempts: int, cap: float, q: queue.Queue) -> None:
    try:
        if sys.platform == "win32":
            asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
        client = llm.make_client(settings)
        with Renderer() as r:
            res = run_sample(mockup, out_dir, client, r, settings, feedback_mode=mode, max_iterations=max_attempts,
                             budget_usd=cap, on_attempt=lambda a: q.put(("attempt", a)))
        q.put(("done", res))
    except LLMAuthError as e:
        q.put(("fatal", str(e)))
    except Exception as e:  # noqa: BLE001 - surface anything to the UI instead of a dead spinner
        q.put(("fatal", f"{type(e).__name__}: {e}"))


if st.button("Run agent", type="primary", disabled=mockup_path is None):
    settings = get_settings(generator_model=gen_model, judge_model=judge_model)
    out_dir = tempfile.mkdtemp(prefix="ui2code_")
    q: queue.Queue = queue.Queue()
    t = threading.Thread(target=worker, args=(mockup_path, out_dir, settings, feedback, max_iter, budget, q), daemon=True)
    t.start()
    status = st.status("Running...", expanded=True)
    result, error = None, None
    while result is None and error is None:
        try:
            kind, payload = q.get(timeout=0.25)
        except queue.Empty:
            if not t.is_alive():
                error = "worker stopped unexpectedly"
            continue
        if kind == "attempt":
            a = payload
            with status:
                st.markdown(f"**Attempt {a['iteration'] + 1}**: SSIM {a['ssim']:.3f}"
                            + (f", judge {a['judge']['overall']}/10, parity: {a['judge']['parity']}" if a["judge"] else "")
                            + f", cost so far ${a['cost_usd']:.3f}")
                c1, c2 = st.columns(2)
                c1.image(str(Path(out_dir) / a["png"]), caption="Render")
                c2.image(str(Path(out_dir) / a["diff"]), caption="Difference (red = mismatch)")
                if a["judge"] and a["judge"]["fixes"]:
                    st.markdown("Fixes requested:\n" + "\n".join(f"- {f}" for f in a["judge"]["fixes"]))
        elif kind == "done":
            result = payload
        else:
            error = payload
    if error:
        status.update(label="Failed", state="error")
        st.error(error)
    else:
        ok = result.success
        status.update(label="Visual parity reached" if ok else f"Stopped: {result.stop_reason}", state="complete")
        (st.success if ok else st.warning)(
            f"{'Parity reached' if ok else 'Stopped (' + result.stop_reason + ')'} after {result.attempts} attempt(s); "
            f"cost ${result.cost_usd:.3f}, {result.seconds:.0f}s")
        if result.best:
            st.image(str(Path(out_dir) / "final.png"), caption="Best render", width=700)
            html = (Path(out_dir) / "final.html").read_text(encoding="utf-8")
            st.download_button("Download final.html", html, file_name="final.html", mime="text/html")
            with st.expander("Generated code"):
                st.code(html, language="html")
