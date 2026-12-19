"""The agent loop as a LangGraph state machine.

   generate -> render -> evaluate -> decide --(continue)--> refine -> render -> ...
                                        \\--(stop)--> END

Stop conditions, checked in this order: parity reached, cost budget hit, max attempts, plateau.
The best-scoring attempt is returned, which is not necessarily the last one.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, TypedDict

from langgraph.graph import END, START, StateGraph

from .config import Settings
from .cost import CostTracker
from .errors import BudgetExceeded, LLMAuthError, PipelineError
from .generator import Feedback, generate, refine
from .judge import judge
from .llm import LLMClient
from .metrics import compute_metrics
from .renderer import Renderer

log = logging.getLogger(__name__)


class LoopState(TypedDict, total=False):
    mockup: str
    code: str
    render: str
    metrics: dict
    verdict: dict | None
    diff: str | None
    iteration: int
    history: list
    best: dict | None
    since_improve: int
    stop_reason: str | None
    t0: float


@dataclass
class Deps:
    client: LLMClient
    renderer: Renderer
    tracker: CostTracker
    settings: Settings
    workdir: Path
    feedback_mode: str = "judge"          # "judge" (full agent) | "metrics" (ablation: SSIM + diff map only)
    max_iterations: int | None = None
    on_attempt: Callable[[dict], None] | None = None


def attempt_score(feedback_mode: str, metrics: dict, verdict: dict | None) -> float:
    """0-10 scale. Judge mode: overall dominates, SSIM breaks ties. Metrics mode: SSIM only."""
    if feedback_mode == "judge" and verdict:
        return verdict["overall"] + 0.5 * metrics["ssim"]
    return 10.0 * metrics["ssim"]


def build_graph(d: Deps):
    s = d.settings
    max_it = d.max_iterations or s.max_iterations
    d.workdir.mkdir(parents=True, exist_ok=True)

    def guarded(fn):
        def run(state: LoopState) -> dict:
            try:
                return fn(state)
            except LLMAuthError:
                raise
            except BudgetExceeded:
                return {"stop_reason": "budget"}
            except PipelineError as e:
                log.warning("stopping on error: %s: %s", type(e).__name__, e)
                return {"stop_reason": f"error: {type(e).__name__}: {e}"}
        return run

    def generate_node(state: LoopState) -> dict:
        code = generate(d.client, d.tracker, s, state["mockup"])
        return {"code": code, "iteration": 0, "history": [], "best": None, "since_improve": 0, "t0": time.perf_counter()}

    def render_node(state: LoopState) -> dict:
        i = state["iteration"]
        (d.workdir / f"iter_{i:02d}.html").write_text(state["code"], encoding="utf-8")
        png = d.renderer.render_html(state["code"], d.workdir / f"iter_{i:02d}.png")
        return {"render": str(png)}

    def evaluate_node(state: LoopState) -> dict:
        i = state["iteration"]
        diff = d.workdir / f"iter_{i:02d}_diff.png"
        metrics = compute_metrics(state["mockup"], state["render"], diff)
        verdict = None
        if d.feedback_mode == "judge":
            verdict = judge(d.client, d.tracker, s, state["mockup"], state["render"]).to_dict()
        return {"metrics": metrics, "verdict": verdict, "diff": str(diff)}

    def decide_node(state: LoopState) -> dict:
        i, m, v = state["iteration"], state["metrics"], state["verdict"]
        score = attempt_score(d.feedback_mode, m, v)
        if d.feedback_mode == "judge":
            reached = bool(v) and _passed(v, s) and m["ssim"] >= s.ssim_min
        else:
            reached = m["ssim"] >= s.ssim_target
        attempt = {
            "iteration": i, "score": round(score, 3), "ssim": m["ssim"], "mad": m["mad"],
            "height_ratio": m["height_ratio"], "judge": v, "passed": reached,
            "cost_usd": round(d.tracker.total_usd, 5), "elapsed_s": round(time.perf_counter() - state["t0"], 2),
            "html": f"iter_{i:02d}.html", "png": f"iter_{i:02d}.png", "diff": f"iter_{i:02d}_diff.png",
        }
        history = [*state["history"], attempt]
        prev_best = state["best"]["score"] if state["best"] else None
        best = attempt if (prev_best is None or score > prev_best) else state["best"]
        improved = prev_best is None or score >= prev_best + s.plateau_min_delta
        since = 0 if improved else state["since_improve"] + 1

        stop = None
        if reached:
            stop = "parity"
        elif d.tracker.over_budget:
            stop = "budget"
        elif i + 1 >= max_it:
            stop = "max_iterations"
        elif since >= s.plateau_patience:
            stop = "plateau"
        log.info("attempt %d: score=%.2f ssim=%.3f passed=%s stop=%s", i, score, m["ssim"], reached, stop)
        if d.on_attempt:
            d.on_attempt(attempt)
        return {"history": history, "best": best, "since_improve": since, "stop_reason": stop}

    def refine_node(state: LoopState) -> dict:
        fb = Feedback(mode=d.feedback_mode, metrics=state["metrics"], verdict=state["verdict"], diff_path=state["diff"])
        code = refine(d.client, d.tracker, s, state["mockup"], state["code"], state["render"], fb)
        return {"code": code, "iteration": state["iteration"] + 1}

    def route(next_node: str):
        return lambda state: END if state.get("stop_reason") else next_node

    g = StateGraph(LoopState)
    for name, fn in [("generate", generate_node), ("render", render_node), ("evaluate", evaluate_node),
                     ("decide", decide_node), ("refine", refine_node)]:
        g.add_node(name, guarded(fn))
    g.add_edge(START, "generate")
    for src, dst in [("generate", "render"), ("render", "evaluate"), ("evaluate", "decide"), ("decide", "refine"), ("refine", "render")]:
        g.add_conditional_edges(src, route(dst), {END: END, dst: dst})
    return g.compile(), max_it


def _passed(verdict: dict, s: Settings) -> bool:
    from .judge import verdict_passed
    return verdict_passed(verdict, s)
