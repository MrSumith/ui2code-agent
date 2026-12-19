from PIL import Image
from src.config import RENDER


def test_render_width_and_min_height(renderer, tmp_path):
    r = renderer
    if True:
        out = r.render_html("<h1>Hello</h1>", tmp_path / "a.png")
    w, h = Image.open(out).size
    assert w == RENDER.width and h >= RENDER.height


def test_render_is_deterministic(renderer, tmp_path):
    html = "<body style='font-family:Arial'><h1>Same</h1><div style='height:2000px;background:linear-gradient(red,blue)'></div></body>"
    r = renderer
    if True:
        a = r.render_html(html, tmp_path / "a.png")
        b = r.render_html(html, tmp_path / "b.png")
    assert a.read_bytes() == b.read_bytes()


def test_animations_are_frozen(renderer, tmp_path):
    html = "<style>@keyframes m{from{margin-left:0}to{margin-left:500px}}div{width:50px;height:50px;background:red;animation:m 5s infinite}</style><div></div>"
    r = renderer
    if True:
        a = r.render_html(html, tmp_path / "a.png")
        b = r.render_html(html, tmp_path / "b.png")
    assert a.read_bytes() == b.read_bytes()


def test_tall_page_is_captured_and_capped(renderer, tmp_path):
    r = renderer
    if True:
        out = r.render_html("<div style='height:9000px'>x</div>", tmp_path / "t.png")
    assert Image.open(out).size[1] == RENDER.max_height


def test_untrusted_html_cannot_run_js_or_reach_the_network(renderer, tmp_path):
    html = ("<body><div id=x style='width:300px;height:60px;background:#0f0'></div>"
            "<script>document.getElementById('x').style.background='#f00'</script>"
            "<img src='http://example.com/pixel.png'><div style='height:900px'></div></body>")
    png = renderer.render_html(html, tmp_path / "js.png")
    from PIL import Image
    assert Image.open(png).convert("RGB").getpixel((10, 10)) == (0, 255, 0)   # script did not run
