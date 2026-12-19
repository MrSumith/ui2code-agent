"""Playwright wrapper: HTML string/file -> PNG, with stable (deterministic) output.

Generated HTML is untrusted: JavaScript is disabled and every http(s) request is blocked, so a page
cannot run code, phone home, or render differently depending on the network.
"""
from __future__ import annotations

from pathlib import Path
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

from .config import RENDER, RenderConfig
from .errors import RenderError

# Kill animations/transitions/carets so two renders of the same HTML are identical.
FREEZE_CSS = """
*, *::before, *::after {
  animation: none !important;
  transition: none !important;
  caret-color: transparent !important;
  scroll-behavior: auto !important;
}
html { -webkit-font-smoothing: antialiased; }
"""


class Renderer:
    """Reuses one browser across many renders (much faster than launching per call).

    Usage:
        with Renderer() as r:
            r.render_html("<h1>Hi</h1>", "out.png")
    """

    def __init__(self, cfg: RenderConfig = RENDER):
        self.cfg = cfg
        self._pw = None
        self._browser = None

    def __enter__(self) -> "Renderer":
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch()
        return self

    def __exit__(self, *exc) -> None:
        if self._browser:
            self._browser.close()
        if self._pw:
            self._pw.stop()

    def render_html(self, html: str, out_path: str | Path) -> Path:
        """Render an HTML string and save a PNG. Returns the PNG path."""
        out_path = Path(out_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        ctx = self._browser.new_context(
            viewport={"width": self.cfg.width, "height": self.cfg.height},
            device_scale_factor=1,
            java_script_enabled=False,
        )
        try:
            page = ctx.new_page()
            page.set_default_timeout(self.cfg.timeout_ms)
            page.route("**/*", lambda route: route.abort() if route.request.url.startswith(("http://", "https://", "ftp://")) else route.continue_())
            # Injected into the markup (not via add_style_tag, which needs JavaScript). Trailing <style> is parsed into <body>.
            page.set_content(html + f"\n<style>{FREEZE_CSS}</style>", wait_until="load")
            clip = None
            if self.cfg.full_page:
                height = page.evaluate("document.documentElement.scrollHeight")
                height = max(self.cfg.height, min(int(height), self.cfg.max_height))
                clip = {"x": 0, "y": 0, "width": self.cfg.width, "height": height}
            page.screenshot(path=str(out_path), full_page=self.cfg.full_page, clip=clip)
        except PlaywrightError as e:
            raise RenderError(f"render failed: {e}") from e
        finally:
            ctx.close()
        return out_path

    def render_file(self, html_path: str | Path, out_path: str | Path) -> Path:
        return self.render_html(Path(html_path).read_text(encoding="utf-8"), out_path)
