"""Phase 0 check: open HTML in headless Chromium and save a screenshot.
Run from the repo root:  python -m scripts.smoke_test
"""
from pathlib import Path
from src.renderer import Renderer
from src.config import OUTPUT_DIR

HTML = "<html><body style='font-family:sans-serif;padding:40px'><h1>Phase 0 OK</h1><p>Headless Chromium is working.</p></body></html>"

if __name__ == "__main__":
    with Renderer() as r:
        out = r.render_html(HTML, OUTPUT_DIR / "smoke.png")
    print(f"Saved {out} ({Path(out).stat().st_size} bytes)")
