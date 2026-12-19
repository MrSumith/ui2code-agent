"""Setup check:  python -m src.doctor [--api]

Verifies Python, headless Chromium, the benchmark files, and your API key. With --api it makes one tiny
paid call (fractions of a cent, using the cheapest model) to confirm the key and model access work.
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path


def check(name: str, fn) -> bool:
    try:
        detail = fn()
        print(f"  [ OK ] {name}{': ' + detail if detail else ''}")
        return True
    except Exception as e:  # noqa: BLE001 - this is a diagnostics tool
        print(f"  [FAIL] {name}: {e}")
        return False


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", action="store_true", help="also make one tiny real API call")
    args = ap.parse_args(argv)
    results = []

    results.append(check("Python >= 3.10", lambda: (sys.version.split()[0] if sys.version_info >= (3, 10) else (_ for _ in ()).throw(RuntimeError(sys.version)))))

    def chromium():
        from .renderer import Renderer
        with Renderer() as r, tempfile.TemporaryDirectory() as d:
            p = r.render_html("<h1>ok</h1>", Path(d) / "t.png")
            return f"rendered {p.stat().st_size} bytes"
    results.append(check("Headless Chromium", chromium))

    def bench():
        from .dataset import load_benchmark
        s = load_benchmark()
        missing = [x.id for x in s if not x.mockup_path.exists()]
        if missing:
            raise RuntimeError(f"{len(missing)} mockup files missing")
        return f"{len(s)} mockups"
    results.append(check("Benchmark data", bench))

    def key():
        if not os.getenv("ANTHROPIC_API_KEY"):
            raise RuntimeError("ANTHROPIC_API_KEY not set (copy .env.example to .env)")
        return "set"
    ok_key = check("ANTHROPIC_API_KEY", key)
    results.append(ok_key)

    if args.api and ok_key:
        def api():
            from .config import get_settings
            from .llm import make_client
            s = get_settings()
            r = make_client(s).complete(model="claude-haiku-5-5", system="Reply with one word.", max_tokens=20,
                                        content=[{"type": "text", "text": "Say OK."}], temperature=s.temperature)
            return f"claude-haiku-5-5 replied {r.text.strip()[:20]!r} ({r.usage.input_tokens} in / {r.usage.output_tokens} out tokens)"
        results.append(check("Anthropic API call", api))
    print("\nAll checks passed." if all(results) else "\nSome checks failed; fix them before running the agent.")
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
