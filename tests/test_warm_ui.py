import os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def src(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()
def test_warm_glass_whole_app():
    css = src("nab_ui", "warm.css")
    assert "#f7e8dd" in css and "#241419" in css          # warm light + warm plum dark
    assert "backdrop-filter" not in css                    # flicker / weak-PC guard
    assert "border-radius:999px" in css and "#17120f" in css  # pill rows + black CTA
    assert "body.slow" in css                              # perf flatten
    for page in ("index.html", "overlay.html"):
        assert "/s/warm.css" in src("nab_ui", page)
    assert 'data-theme="light"' in src("nab_ui", "index.html")
    assert "nab-theme" in src("nab_ui", "tool_pdf.js")     # PDF tab follows NAB mode
    assert "nab-theme" in src("nab_ui", "pdfmaker.html")
