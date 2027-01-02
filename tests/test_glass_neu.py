import os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def src(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()
def test_segmented_track_glass_sidebar_neu_rest():
    css = src("nab_ui", "glassneu.css")
    # sidebar only: 80% transparent glass + blur + inset track + sliding thumb
    assert "rgba(255,255,255,.20)" in css and "blur(24px)" in css
    assert ".rail::before" in css and "#railThumb" in css
    assert "transition:transform .3s" in css
    # rest: neumorphism dual shadows + inset, one accent, bundled fonts
    assert "--raised:" in css and "--inset:" in css and "#0f766e" in css
    assert "Manrope" in css and "IBM Plex Mono" in css
    assert css.count("data:font/woff2;base64,") == 3  # subset fonts embedded (binary cannot snapshot-push)
    # no orange / rainbow / peach field in the new layer
    for bad in ("#ea6a1e", "#f97316", "#ff9a52", "#f472b6", "#f7e8dd"):
        assert bad not in css
    assert "body.slow .rail" in css  # perf flatten
    for page in ("index.html", "overlay.html"):
        html = src("nab_ui", page)
        assert "/s/glassneu.css" in html
        assert html.index("warm.css") < html.index("glassneu.css")  # loaded last
    html = src("nab_ui", "index.html")
    assert 'id="railThumb"' in html
    rail = html.split('id="rail"')[1].split("</nav>")[0]
    assert rail.count('class="ric"') == 11 and "<span>" not in rail  # SVG icons, no emoji
    js = src("nab_ui", "main.js")
    assert "moveRailThumb" in js

def test_tab_buttons_no_tan():
    css = src("nab_ui", "glassneu.css")
    tail = css.split("v3.1.10: tab buttons")[1]
    for sel in (".ps-tab", ".tk-tabs button", ".tabs-s button", ".tb.active", ".btn", ".chip"):
        assert sel in tail
    assert "background-image:none!important" in tail
    assert "var(--inset)!important" in tail and "var(--raised-sm)!important" in tail
    pdf = src("nab_ui", "pdfmaker.html")
    assert 'id="neuTabs"' in pdf and "#tabs button.on" in pdf.split('id="neuTabs"')[1]
