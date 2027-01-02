"""Hardening regressions: single-instance, atomic/no-overwrite save + restore,
category/logo path traversal, settings-JSON bricking, --classic/--tool crashes."""
import datetime
import importlib.util
import io
import json
import os
import threading
import uuid
from pathlib import Path

import pytest
from PIL import Image

import nab_core
import nab_engine
import nab_main
import nab_winutil as W
from nab_engine import EngineBase, Hub


def make_engine(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    e = EngineBase.__new__(EngineBase)
    e.hub = Hub()
    e.lock = threading.RLock()
    e.doc = nab_core.Document()
    e.base_root = str(tmp_path / "Monitoring")
    e.current_date = datetime.datetime(2027, 1, 2)
    e.paper = "\U0001f4f0 Daily Star"
    e.paper_list = ["\U0001f4f0 Daily Star", "\U0001f4ca TBS"]
    e.categories = {"Telecom": ["GP"], "Good": [], "BadCat": []}
    e.logo_dir = str(tmp_path / "Logos")
    e.logo_dir_bundled = str(tmp_path / "no-logos")
    e._logo_cache = {}
    e._preview_cache = None
    e.session_history = []
    e._last_save = None
    e._reg = {}
    e._reg_lock = threading.Lock()
    e.extra_settings = {"smart_fit": True, "fit_target_kb": 500, "fit_big_kb": 780,
                        "min_file_size_kb": 0, "max_file_size_kb": 5000}
    e.logo_scale, e.text_scale, e.quality = 0.8, 1.0, 90
    e.hd_mode = e.auto_snatch = e.auto_polish = False
    e.show_header = True
    e.brand = False                       # stitched canvas only: no logo needed
    e.quick_saves, e.universal_hotkeys = {}, {}
    e.daily_goal = e.current_streak = 0
    e.last_active_date = e.group_chat_id = ""
    e.url_mappings = {}
    e.ui_state = {}
    e.settings_file = str(tmp_path / "news_clipper_settings.json")
    e.mappings_file = str(tmp_path / "news_clipper_mappings.json")
    e.sources_file = str(tmp_path / "news_clipper_sources.json")
    e.config_file = str(tmp_path / "news_clipper_cats.json")
    e.status_label = nab_engine._StatusShim(e)
    e.paper_opts = lambda: {}
    e.set_draft = lambda *a, **k: None
    e._check_goal = lambda: None
    e._archive_saved = lambda saved: None
    monkeypatch.setattr("nab_tool_wa.auto_enabled", lambda: False)
    return e


def add_clip(e, colour=(200, 30, 30)):
    return e.doc.add(Image.new("RGB", (80, 50), colour), "Clip", checkpoint=False)


def wait_event(q, types, timeout=10):
    import queue as queue_mod
    seen = []
    while True:
        try:
            ev = q.get(timeout=timeout)
        except queue_mod.Empty:
            raise AssertionError(f"no {types} event; saw {[s['type'] for s in seen]}")
        seen.append(ev)
        if ev["type"] in types:
            return ev


# ── save: no overwrite, no _99 ceiling, atomic ───────────────────────────────

def test_save_beyond_99_does_not_overwrite(tmp_path, monkeypatch):
    e = make_engine(tmp_path, monkeypatch)
    folder = e._dest_folder(["Good"])
    os.makedirs(folder)
    for n in range(1, 100):
        name = e._clip_filename("Daily Star", "01", "1-3", "4x6", "02-01-2027", n)
        with open(os.path.join(folder, name), "wb") as f:
            f.write(b"original-%d" % n)
    assert e._unique_name(folder, "Daily Star", "01", "1-3", "4x6", "02-01-2027")[0].endswith("_100.jpg")

    add_clip(e)
    q = e.hub.subscribe()
    assert e.save(["Good"], "01 1-3 4x6")["ok"]
    ev = wait_event(q, {"saved", "save_failed"})
    assert ev["type"] == "saved" and ev["files"][0]["name"].endswith("_100.jpg")
    with open(os.path.join(folder, e._clip_filename("Daily Star", "01", "1-3", "4x6", "02-01-2027", 99)), "rb") as f:
        assert f.read() == b"original-99"          # the old _99 cap overwrote this file
    assert not [f for f in os.listdir(folder) if f.endswith(".tmp")]


def test_concurrent_writers_never_share_or_truncate_a_name(tmp_path):
    folder = str(tmp_path / "cat")
    results, errors = [], []

    def write(i):
        try:
            results.append(nab_engine._write_bytes_no_overwrite(
                folder, lambda n: "clip.jpg" if n == 1 else f"clip_{n}.jpg", b"data-%d" % i))
        except Exception as ex:                     # noqa: BLE001
            errors.append(ex)

    threads = [threading.Thread(target=write, args=(i,)) for i in range(16)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    assert len({r[1] for r in results}) == 16
    contents = {Path(r[0]).read_bytes() for r in results}
    assert contents == {b"data-%d" % i for i in range(16)}
    assert not [f for f in os.listdir(folder) if f.endswith(".tmp")]


def test_no_overwrite_fallback_without_hard_links(tmp_path, monkeypatch):
    def no_link(a, b):
        raise OSError(1, "operation not permitted")
    monkeypatch.setattr(os, "link", no_link)
    folder = str(tmp_path / "cat")
    os.makedirs(folder)
    Path(folder, "clip.jpg").write_bytes(b"keep me")
    path, name, dup = nab_engine._write_bytes_no_overwrite(
        folder, lambda n: "clip.jpg" if n == 1 else f"clip_{n}.jpg", b"new")
    assert (name, dup) == ("clip_2.jpg", True)
    assert Path(folder, "clip.jpg").read_bytes() == b"keep me"
    assert Path(path).read_bytes() == b"new"


def test_duplicate_category_saves_one_file(tmp_path, monkeypatch):
    e = make_engine(tmp_path, monkeypatch)
    add_clip(e)
    q = e.hub.subscribe()
    assert e.save(["Good", "Good"], "01 1-3 4x6")["ok"]
    ev = wait_event(q, {"saved", "save_failed"})
    assert ev["type"] == "saved" and len(ev["files"]) == 1


# ── save: restore on failure, without clobbering newer work ──────────────────

def _worker_ctx(e):
    return {"paper": "Daily Star", "q": 90, "logo_scale": 0.8, "text_scale": 1.0,
            "show_header": True, "date": e.current_date, "page": "01", "cols": "1-3",
            "size": "4x6", "hd": False, "out_w": 0, "target_kb": 500}


def _blocked_category(e, cat="BadCat"):
    folder = e._dest_folder([cat])
    os.makedirs(os.path.dirname(folder), exist_ok=True)
    with open(folder, "w") as f:                    # a file where the folder must go
        f.write("blocked")


def test_failed_save_restores_clips_and_keeps_newer_work(tmp_path, monkeypatch):
    e = make_engine(tmp_path, monkeypatch)
    _blocked_category(e)
    old = add_clip(e)
    snapshot, frozen = e.doc._snap(), e.doc.frozen_copy()
    e.doc.clear(checkpoint=False)
    newer = add_clip(e, (30, 30, 200))              # pasted while the save was running
    q = e.hub.subscribe()
    e._save_worker(1, frozen, ["BadCat"], _worker_ctx(e), snapshot)
    ev = wait_event(q, {"save_failed"})
    assert ev["restored"] is True
    assert [l.id for l in e.doc.layers] == [old.id, newer.id]


def test_partial_save_restores_clips_for_retry(tmp_path, monkeypatch):
    e = make_engine(tmp_path, monkeypatch)
    _blocked_category(e)
    old = add_clip(e)
    snapshot, frozen = e.doc._snap(), e.doc.frozen_copy()
    e.doc.clear(checkpoint=False)
    q = e.hub.subscribe()
    e._save_worker(2, frozen, ["Good", "BadCat"], _worker_ctx(e), snapshot)
    ev = wait_event(q, {"save_partial"})
    assert ev["restored"] is True and len(e.session_history) == 1
    assert [l.id for l in e.doc.layers] == [old.id]
    assert os.path.isfile(e.session_history[0]["path"])


# ── path traversal: category ─────────────────────────────────────────────────

@pytest.mark.parametrize("cat", ["../../evil", "Telecom/../../evil", "..", "/abs/path",
                                 "C:\\evil", "Telecom/..", "CON", "a/b/c/d/e", ""])
def test_traversal_category_rejected_before_doc_is_cleared(tmp_path, monkeypatch, cat):
    e = make_engine(tmp_path, monkeypatch)
    add_clip(e)
    r = e.save([cat], "01 1-3 4x6")
    assert r["ok"] is False
    assert len(e.doc.layers) == 1                   # clip not eaten by the bad category
    assert not (tmp_path / "evil").exists()


def test_symlinked_category_folder_cannot_escape(tmp_path, monkeypatch):
    e = make_engine(tmp_path, monkeypatch)
    outside = tmp_path / "outside"
    outside.mkdir()
    folder = e._dest_folder(["Good"])
    os.makedirs(os.path.dirname(folder))
    try:
        os.symlink(outside, folder, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable")
    with pytest.raises(ValueError):
        e._dest_folder(["Good"])


def test_save_categories_refuses_traversal_only_tree(tmp_path, monkeypatch):
    e = make_engine(tmp_path, monkeypatch)
    with pytest.raises(ValueError):
        e.save_categories({"../../evil": ["x"]})
    assert not os.path.exists(e.config_file)
    assert e.save_categories({"Telecom": ["GP", "../evil", "GP"], "../bad": []})
    assert e.categories == {"Telecom": ["GP"]}


# ── path traversal: logo / paper ─────────────────────────────────────────────

def _png_bytes():
    buf = io.BytesIO()
    Image.new("RGBA", (10, 10), (255, 0, 0, 255)).save(buf, "PNG")
    return buf.getvalue()


def test_logo_traversal_cannot_write_or_delete_outside(tmp_path, monkeypatch):
    e = make_engine(tmp_path, monkeypatch)
    victim = tmp_path / "victim.png"
    victim.write_bytes(b"precious")
    with pytest.raises(ValueError):
        e.logo_save("../../evil", _png_bytes())
    assert not (tmp_path / "evil.png").exists()
    assert e.logo_delete("../victim") is False
    assert victim.read_bytes() == b"precious"
    assert e.logo_path("../victim") == ""
    assert e.paper_add("../../evil")[0] is False
    assert e.paper_rename("\U0001f4f0 Daily Star", "../../evil")[0] is False


def test_logo_save_replaces_symlink_not_its_target(tmp_path, monkeypatch):
    e = make_engine(tmp_path, monkeypatch)
    victim = tmp_path / "victim.png"
    victim.write_bytes(b"precious")
    logo_dir = tmp_path / "local" / "NAB" / "Logos"
    logo_dir.mkdir(parents=True)
    try:
        os.symlink(victim, logo_dir / "Daily Star.png")
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable")
    assert e.logo_save("Daily Star", _png_bytes())
    assert victim.read_bytes() == b"precious"
    assert not os.path.islink(logo_dir / "Daily Star.png")


# ── settings JSON cannot brick startup ───────────────────────────────────────

def test_wrong_typed_settings_fall_back_to_defaults(tmp_path, monkeypatch):
    e = make_engine(tmp_path, monkeypatch)
    with open(e.settings_file, "w") as f:
        json.dump({"logo_scale": "big", "text_scale": None, "quality": [40],
                   "hd_mode": "yes", "quick_saves": {"1": "../../evil", "2": "Telecom/GP", "3": 5},
                   "hotkeys": {"paste": 3, "undo": "<Control-z>"},
                   "extra_settings": {"fit_target_kb": "lots", "smart_fit": "no", "new_key": 1},
                   "daily_goal": "many", "current_streak": None, "group_chat_id": ["x"],
                   "base_root": 42, "last_active_date": 20270102}, f)
    with open(e.mappings_file, "w") as f:
        json.dump(["not", "a", "dict"], f)
    e.load_settings()                               # must not raise
    assert (e.logo_scale, e.text_scale, e.quality) == (0.8, 1.0, 40)
    assert e.hd_mode is False
    assert e.quick_saves == {"2": "Telecom/GP"}
    assert e.universal_hotkeys["undo"] == "<Control-z>"
    assert e.extra_settings["fit_target_kb"] == 500 and e.extra_settings["smart_fit"] is True
    assert e.daily_goal == e.current_streak == 0 and e.group_chat_id == ""


def test_wrong_shaped_sources_and_categories(tmp_path, monkeypatch):
    e = make_engine(tmp_path, monkeypatch)
    with open(e.sources_file, "w") as f:
        json.dump([{"paper": "x"}, "\U0001f4f0 Daily Star", "", 7, "\U0001f4f0 Daily Star"], f)
    e.load_sources()
    assert e.paper_list == ["\U0001f4f0 Daily Star"]
    with open(e.config_file, "w") as f:
        json.dump({"../evil": ["x"], "Telecom": "GP", "Bad": 123, "Good": ["GP", "../x", 5]}, f)
    e.load_categories()                             # list(123) used to raise here
    assert e.categories == {"Telecom": ["GP"], "Bad": [], "Good": ["GP"]}


def test_wrong_shaped_main_file_uses_backup(tmp_path, monkeypatch):
    e = make_engine(tmp_path, monkeypatch)
    with open(e.settings_file, "w") as f:
        json.dump(["valid json, wrong shape"], f)
    with open(e.settings_file + ".bak", "w") as f:
        json.dump({"quality": 77}, f)
    e.load_settings()
    assert e.quality == 77


def test_corrupt_main_never_overwrites_good_backup(tmp_path):
    path = str(tmp_path / "settings.json")
    with open(path, "w") as f:
        f.write("{corrupt")
    with open(path + ".bak", "w") as f:
        json.dump({"quality": 77}, f)
    nab_engine._write_json(path, {"quality": 40})
    assert json.loads(Path(path).read_text()) == {"quality": 40}
    assert json.loads(Path(path + ".bak").read_text()) == {"quality": 77}   # recovery copy survived


def test_concurrent_settings_writes_stay_parseable(tmp_path):
    path = str(tmp_path / "settings.json")
    threads = [threading.Thread(target=nab_engine._write_json, args=(path, {"writer": i}))
               for i in range(12)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert json.loads(Path(path).read_text())["writer"] in range(12)
    assert not [f for f in os.listdir(tmp_path) if f.endswith(".tmp")]


def test_papers_wrong_shape(tmp_path, monkeypatch):
    monkeypatch.setattr(nab_engine, "DOC_DIR", str(tmp_path))
    with open(tmp_path / "news_clipper_sources.json", "w") as f:
        json.dump({"Daily Star": True}, f)
    assert nab_main._papers() == []


# ── single instance ──────────────────────────────────────────────────────────

def test_single_instance_lock(tmp_path):
    name = "Local\\NAB_Test_" + uuid.uuid4().hex
    lock_path = str(tmp_path / "nab.lock")
    first = W.try_single_instance(name=name, lock_path=lock_path)
    assert first is not None
    try:
        assert W.try_single_instance(name=name, lock_path=lock_path) is None
    finally:
        first.release()
    again = W.try_single_instance(name=name, lock_path=lock_path)
    assert again is not None
    again.release()


def test_second_launch_activates_existing_window(monkeypatch):
    monkeypatch.setattr(W, "try_single_instance", lambda: None)
    monkeypatch.setattr(W, "find_window", lambda title: 4242)
    activated = []
    monkeypatch.setattr(W, "activate", lambda h: activated.append(h) or True)
    assert nab_main._claim_single_instance(wait_s=0.1) is False
    assert activated == [4242]


def test_restart_overlap_claims_slot_when_old_copy_exits(monkeypatch):
    sentinel = object()
    calls = iter([None, None, sentinel])
    monkeypatch.setattr(W, "try_single_instance", lambda: next(calls))
    monkeypatch.setattr(nab_main, "_instance_lock", None)
    assert nab_main._claim_single_instance(wait_s=5) is True
    assert nab_main._instance_lock is sentinel


# ── --classic / --tool ───────────────────────────────────────────────────────

def _entry():
    from importlib.machinery import SourceFileLoader
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "NAB_entry.pyw")
    loader = SourceFileLoader("nab_entry", path)
    spec = importlib.util.spec_from_loader("nab_entry", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def test_tool_without_name_is_usage_error_not_crash():
    entry = _entry()
    assert entry.dispatch(["NAB.exe", "--tool"]) == 2
    assert entry.dispatch(["NAB.exe", "--tool", "--classic"]) == 2


def test_unknown_tool_rejected_without_tk():
    assert nab_main.run_tool("bogus") == 2
    assert nab_main.run_tool("") == 2
    assert nab_main.run_tool(None) == 2
    assert _entry().dispatch(["NAB.exe", "--tool", "bogus"]) == 2


def test_classic_opens_current_ui(monkeypatch):
    monkeypatch.setattr(nab_main, "main", lambda: 0)
    assert _entry().dispatch(["NAB.exe", "--classic"]) == 0
