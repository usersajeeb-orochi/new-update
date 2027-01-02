import os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def src(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()
def test_warm_glass_whole_app():
    css = src("nab_ui", "warm.css")
    assert "#f7e8dd" in css and "#241419" in css          # warm light + warm plum dark
    assert ".rail{backdrop-filter" not in css.replace(" ","")  # sidebar blur lives in glassneu.css, flattened on slow PCs
    assert "border-radius:999px" in css and "#17120f" in css  # pill rows + black CTA
    assert "body.slow" in css                              # perf flatten
    for page in ("index.html", "overlay.html"):
        assert "/s/warm.css" in src("nab_ui", page)
    assert 'data-theme="light"' in src("nab_ui", "index.html")
    assert "nab-theme" in src("nab_ui", "tool_pdf.js")     # PDF tab follows NAB mode
    assert "nab-theme" in src("nab_ui", "pdfmaker.html")

def test_sidebar_rail_clean():
    html = src("nab_ui", "index.html"); css = src("nab_ui", "warm.css")
    rail = html.split('id="rail"')[1].split("</nav>")[0]
    assert rail.count('class="ric"') == 11          # one SVG icon set
    assert "<span>" not in rail                     # no emoji/glyph spans
    assert ".rb{height:54px" in css and ".rb.active .ric{color:#ea6a1e}" in css
    assert "body.depth .rail .rb,body.depth .rail .rb.active{transform:none" in css
