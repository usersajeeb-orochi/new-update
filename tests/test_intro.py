import os, re
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def src(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()

def _lum(hexcol):
    h = hexcol.lstrip("#")
    r, g, b = (int(h[i:i+2], 16) / 255 for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b

def test_intro_stage_is_dark_in_every_theme():
    # the three.js scenes are additive-blended light: on a light field they wash out
    # to invisible (that is how the intro "disappeared" in the glass/neu recolour)
    intro = src("nab_ui", "intro.html")
    root_bg = re.search(r":root\{--bg:(#[0-9a-fA-F]{6})", intro).group(1)
    assert _lum(root_bg) < 0.2, root_bg
    for bg in re.findall(r'"--bg":"(#[0-9a-fA-F]{6})"', intro):
        assert _lum(bg) < 0.2, bg
    # all three styles + the 3D bundle hook are still wired up
    for style in ("particles", "tunnel", "aurora"):
        assert style in intro
    assert '<script id="n3d" src="/s/intro_3d.js"></script>' in intro
    assert os.path.getsize(os.path.join(ROOT, "nab_ui", "intro_3d.js")) > 100_000

def test_intro_holds_for_launcher_then_plays():
    intro = src("nab_ui", "intro.html")
    # host page (Python-injected) waits for NABSTART so the opening is not hidden
    # behind the launcher cover, but always falls back to playing on its own
    assert "window.NAB_DEFER!==undefined" in intro
    assert "window.NABSTART=function(){start(true);return true}" in intro
    assert "if(hostPage)setTimeout(function(){start(true)},2600)" in intro
    main = src("nab_main.py")
    # Python retries until the page confirms the start / the 3D bundle landed
    assert 'evaluate_js("window.NABSTART ? window.NABSTART() : false")' in main
    assert "return !!window.NAB3D" in main
    assert '_early_ui("intro", True)' in main  # on by default

def test_launcher_draws_animated_splash():
    cs = src("NABLauncher.cs")
    # artwork + mascot strip are loaded from the embedded resources and drawn,
    # with the spinner: the cover must not be a blank dark screen again
    assert 'GetManifestResourceStream("splash.png")' in cs
    assert 'GetManifestResourceStream("mascot.png")' in cs
    assert "g.DrawImage(art" in cs and "g.DrawImage(strip" in cs
    assert "DrawSpinner(g," in cs
    build = src("BUILD.bat")
    assert "nab_ui\\intro.html" in build and "nab_ui\\intro_3d.js" in build
    assert "/resource:splash_launcher.png,splash.png" in build
    assert "/resource:splash_mascot.png,mascot.png" in build
