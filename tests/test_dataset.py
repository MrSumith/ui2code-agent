import json
from collections import Counter
from PIL import Image
from src.config import BENCHMARK_INDEX, RENDER
from src.dataset import load_benchmark


def test_counts_per_tier():
    c = Counter(s.tier for s in load_benchmark())
    assert c == {"simple": 15, "medium": 20, "complex": 15}


def test_ids_unique_and_files_exist():
    samples = load_benchmark()
    assert len({s.id for s in samples}) == 50
    for s in samples:
        assert s.mockup_path.exists(), s.mockup_path
        assert s.ground_truth_html.exists(), s.ground_truth_html


def test_image_sizes_match_metadata():
    for s in load_benchmark():
        assert Image.open(s.mockup_path).size == s.image_size
        assert s.image_size[0] == RENDER.width


def test_tier_filter_and_limit():
    assert len(load_benchmark("simple")) == 15
    assert len(load_benchmark(limit=3)) == 3


def test_complex_pages_are_taller_than_simple_on_average():
    avg = lambda t: sum(s.image_size[1] for s in load_benchmark(t)) / 15
    assert avg("complex") > avg("simple")


def test_index_is_valid_json():
    assert json.loads(BENCHMARK_INDEX.read_text())["total"] == 50
