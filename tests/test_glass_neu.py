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

def test_every_page_glass_neu_audit():
    css = src("nab_ui", "glassneu.css")
    tail = css.split("v3.1.13: every page audit")[1]
    # tool-page components that were still flat/bordered
    for sel in (".stat", ".grid-wrap", ".hn-g", ".sh-it", ".cal-c", ".pd-cell",
                ".sh-log", ".chips", ".tree", ".ml-row", ".drop", ".dep", ".ov-cat"):
        assert sel in tail, sel
    assert "#0a0d14" not in tail  # no black terminal log
    # other themes: neu surfaces, own accent, dark-mode rail
    for th in ("snow", "blue", "shadow", "neon", "nebula"):
        assert f"[data-theme={th}]" in tail
    assert "[data-mode=dark] .rail" in tail
    # intro is a dark cinematic stage again (additive 3D light was invisible on the
    # light neu field; see tests/test_intro.py), pet page in the glass/neu style
    intro = src("nab_ui", "intro.html")
    for bad in ("#ea6a1e", "#a855f7", "#22d3ee", "#f7e8dd", "#ff9a52"):
        assert bad not in intro, bad
    assert "--bg:#0b0c13" in intro and "#2dd4bf" in intro
    pet = src("nab_ui", "pet.html")
    assert "backdrop-filter:blur(12px)" in pet
    # PDF tab already neu field + glass sidebar
    pdf = src("nab_ui", "pdfmaker.html")
    assert "--bg:#e7eaef!important" in pdf and "blur(24px)" in pdf
