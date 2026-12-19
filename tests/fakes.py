"""Deterministic stand-in for the Anthropic client, so the whole loop is testable offline and for free."""
from __future__ import annotations

from src.cost import Usage
from src.llm import LLMResponse

BAD_HTML = "<!DOCTYPE html><html><body style='margin:0'><h1>wrong page</h1></body></html>"


def verdict(overall=9, parity=None, fixes=None, **dims):
    base = {d: overall for d in ("layout", "spacing", "color", "typography", "content")}
    base.update(dims)
    return {**base, "overall": overall, "parity": (overall >= 8) if parity is None else parity,
            "fixes": fixes if fixes is not None else []}


class ScriptedClient:
    """gen: list of HTML strings (last one repeats). judge: list of verdict dicts (last one repeats)."""

    def __init__(self, gen, judge_outputs=None, stop_reason="end_turn", gen_usage=(2000, 3000), judge_usage=(6000, 300)):
        self.gen, self.judge_outputs = list(gen), list(judge_outputs or [])
        self.stop_reason, self.gen_usage, self.judge_usage = stop_reason, gen_usage, judge_usage
        self.calls: list[dict] = []
        self._g = self._j = 0

    def complete(self, *, model, system, content, max_tokens, temperature=None, tool=None):
        self.calls.append(dict(model=model, system=system, content=content, tool=tool, max_tokens=max_tokens))
        if tool is not None:
            out = self.judge_outputs[min(self._j, len(self.judge_outputs) - 1)]
            self._j += 1
            return LLMResponse("", out, Usage(*self.judge_usage), model, "tool_use")
        html = self.gen[min(self._g, len(self.gen) - 1)]
        self._g += 1
        return LLMResponse(f"```html\n{html}\n```", None, Usage(*self.gen_usage), model, self.stop_reason)

    @property
    def n_gen(self):
        return sum(1 for c in self.calls if c["tool"] is None)

    @property
    def n_judge(self):
        return sum(1 for c in self.calls if c["tool"] is not None)
