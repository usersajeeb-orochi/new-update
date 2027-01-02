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
        im = Image.new("RGB", (600, 800), "white")
        dr = ImageDraw.Draw(im)
        for i in range(20):
            dr.text((20, 20 + i * 35), f"{text} headline line {i} newspaper text", fill="black")
        if blur:
            im = im.filter(ImageFilter.GaussianBlur(6))
        im.save(path, quality=90)
    img(d / "Beximco/Bank/Daily Star, Page-01.jpg", "bank star")
    img(d / "Beximco/Bank/TBS, Page-01.jpg", "bank tbs")
    shutil.copy(d / "Beximco/Bank/TBS, Page-01.jpg", d / "Beximco/Economy/TBS copy.jpg")
    img(d / "Mineral/LPG/TBS, Page-02.jpg", "lpg", blur=True)
    img(d / "Mineral/Power/TBS, Page-03.jpg", "power")
    return str(d)

def test_plan_combined_and_group_only(day):
    plan = P.build_plan(day, P.DEFAULT_CONFIG)
    names = [t["name"] for t in plan]
    assert any("Banking & Finance" in n for n in names)
    assert any("Power, Energy" in n for n in names)
    assert not any(n.startswith("Economy news") for n in names)  # group-only
    assert any(n.startswith("Bank news") for n in names)

def test_newspaper_order(day):
    plan, items = P.scan_items(day, P.DEFAULT_CONFIG)
    bank = [t for t in plan if t["name"].startswith("Bank news")][0]
    assert "Daily Star" in bank["files"][0]

def test_duplicate_and_blur(day):
    plan, items = P.scan_items(day, P.DEFAULT_CONFIG)
    dups = P.find_duplicates(items)
    assert dups and any("TBS copy" in r for g in dups for r in g["items"])
    lpg = [i for i in items if "LPG" in i["rel"]][0]
    assert P.blur_level(P.fingerprint(lpg["path"])["blur"]) in ("blurry", "soft")

def test_order_exclude_and_render(day):
    cfg = dict(P.DEFAULT_CONFIG)
    plan, items = P.scan_items(day, cfg)
    order = [items[-1]["rel"]] + [i["rel"] for i in items[:-1]]
    tasks = P.build_tasks(day, cfg, order=order, exclude=[items[0]["rel"]])
    assert tasks
    ok, msg, pages = P.render_pdf(tasks[0])[:3]
    assert ok and pages >= 1 and os.path.exists(tasks[0][1])

def test_scan_api(day):
    class E: pass
    r = P.Tool(E()).api_scan({"path": day})
    assert r["ok"] and r["items"] and r["pdfs"]
    assert any(i["duplicate"] for i in r["items"])
