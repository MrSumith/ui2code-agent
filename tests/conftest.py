import pytest

from src.config import get_settings
from src.dataset import load_benchmark
from src.renderer import Renderer


@pytest.fixture
def renderer():
    # Function-scoped on purpose: a long-lived sync Playwright keeps an event loop alive, which would
    # block tests that start their own Renderer (benchmark runner, app worker thread).
    with Renderer() as r:
        yield r


@pytest.fixture(scope="session")
def sample():
    return load_benchmark("simple")[0]


@pytest.fixture(scope="session")
def gt_html(sample):
    return sample.ground_truth_html.read_text(encoding="utf-8")


@pytest.fixture
def settings():
    return get_settings(plateau_patience=2, max_iterations=5, max_cost_usd_per_sample=5.0)
