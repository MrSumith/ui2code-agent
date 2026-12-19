"""run_sample(): one mockup in, one result out (final HTML/PNG, per-attempt history, cost, stop reason)."""
from __future__ import annotations

import json
import shutil
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

from .config import Settings, get_settings
from .cost import CostTracker
from .errors import LLMAuthError, PipelineError
from .graph import Deps, build_graph
from .judge import judge
from .llm import LLMClient
from .renderer import Renderer


@dataclass
class RunResult:
    mockup: str
    feedback_mode: str
    success: bool                      # parity reached
    stop_reason: str
    attempts: int
    best: dict | None                  # best attempt record (None if the first generation failed)
    final_judge: dict | None           # judge verdict on the best render (judged once at the end in metrics mode)
    history: list = field(default_factory=list)
    cost_usd: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0
    generator_model: str = ""
    judge_model: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def run_sample(mockup_path: str | Path, out_dir: str | Path, client: LLMClient, renderer: Renderer,
               settings: Settings | None = None, feedback_mode: str = "judge", max_iterations: int | None = None,
               budget_usd: float | None = None, on_attempt: Callable[[dict], None] | None = None) -> RunResult:
    s = settings or get_settings()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tracker = CostTracker(budget_usd=budget_usd if budget_usd is not None else s.max_cost_usd_per_sample)
    deps = Deps(client=client, renderer=renderer, tracker=tracker, settings=s, workdir=out_dir,
                feedback_mode=feedback_mode, max_iterations=max_iterations, on_attempt=on_attempt)
    graph, max_it = build_graph(deps)
    t0 = time.perf_counter()
    state = graph.invoke({"mockup": str(mockup_path)}, config={"recursion_limit": 10 + 6 * max_it})

    best = state.get("best")
    history = state.get("history", [])
    stop = state.get("stop_reason") or "max_iterations"
    final_judge = None
    if best is not None:
        if feedback_mode == "judge":
            final_judge = best["judge"]
        else:  # metrics-only ablation: score the final render with the same judge so modes are comparable
            try:
                final_judge = judge(client, tracker, s, str(mockup_path), str(out_dir / best["png"])).to_dict()
            except LLMAuthError:
                raise
            except PipelineError:
                final_judge = None
        shutil.copyfile(out_dir / best["html"], out_dir / "final.html")
        shutil.copyfile(out_dir / best["png"], out_dir / "final.png")
    result = RunResult(
        mockup=str(mockup_path), feedback_mode=feedback_mode, success=stop == "parity", stop_reason=stop,
        attempts=len(history), best=best, final_judge=final_judge, history=history,
        cost_usd=round(tracker.total_usd, 5), input_tokens=tracker.input_tokens, output_tokens=tracker.output_tokens,
        seconds=round(time.perf_counter() - t0, 2), generator_model=s.generator_model, judge_model=s.judge_model)
    (out_dir / "result.json").write_text(json.dumps(result.to_dict(), indent=2), encoding="utf-8")
    return result
