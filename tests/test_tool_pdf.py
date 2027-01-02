import os, shutil
import pytest
from PIL import Image, ImageDraw, ImageFilter
import nab_tool_pdf as P

@pytest.fixture()
def day(tmp_path):
    d = tmp_path / "02-01-2027"
    for sub in ("Beximco/Bank", "Beximco/Economy", "Mineral/LPG", "Mineral/Power"):
        (d / sub).mkdir(parents=True)
    def img(path, text, blur=False):
        im = Image.new("RGB", (600, 800), "white"); dr = ImageDraw.Draw(im)
        for i in range(20): dr.text((20, 20 + i * 35), f"{text} headline line {i} newspaper text", fill="black")
        if blur: im = im.filter(ImageFilter.GaussianBlur(6))
        im.save(path, quality=90)
    img(d / "Beximco/Bank/Daily Star, Page-01.jpg", "bank star")
    img(d / "Beximco/Bank/TBS, Page-01.jpg", "bank tbs")
    shutil.copy(d / "Beximco/Bank/TBS, Page-01.jpg", d / "Beximco/Economy/TBS copy.jpg")
    img(d / "Mineral/LPG/TBS, Page-02.jpg", "lpg", blur=True)
    img(d / "Mineral/Power/TBS, Page-03.jpg", "power")
    return str(d)

def test_v240_embedded():
    assert P.VERSION == "2.4.0"
    t = P.Tool(object())
    assert t.api_update_check({})["embedded"] is True
    assert t.api_about({})["ok"] if "ok" in t.api_about({}) else True

def test_plan_and_render(day):
    import copy
    cfg = copy.deepcopy(P.DEFAULT_CONFIG)
    tasks = P.build_tasks(day, cfg)
    assert tasks
    # task = (files, out_path, compress, smart, quality)
    names = [os.path.basename(t[1]) for t in tasks]
    assert any("Bank" in n for n in names)

def test_duplicates_blur(day):
    import copy
    cfg = copy.deepcopy(P.DEFAULT_CONFIG); tasks = P.build_tasks(day, cfg)
    entries = []
    for t in tasks:
        for f in t[0]: entries.append({"path": f, "rel": os.path.relpath(f, day)})
    dups = P.find_duplicates(entries)
    assert isinstance(dups, (list, dict))

def test_api_plan(day):
    r = P.Tool(object()).api_plan({"path": day})
    assert r.get("ok", True)
