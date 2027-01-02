#!/usr/bin/env python3
# nab_tool_pdf.py — PDF Maker v2.4.0 (standalone, warm glass) ported into NAB as PDF tab.
# Backend + Tool.api_* verbatim from pdfmaker-standalone v2.4.0; UI in nab_ui/pdfmaker.html.
# Builds "news media monitoring report" PDFs from a day folder of newspaper
# clipping images. Simple flow: pick a day, pick a PDF, review/reorder its
# pages (built-in newspaper order by default), then Save PDF builds that one
# PDF in the order on screen. The order itself is never saved.
#
# Runs a tiny local web server on 127.0.0.1 and shows the UI in its own
# native desktop window (pywebview / WebView2 on Windows) -- no browser.
# If the native window is unavailable it logs why and ASKS before using a browser;
# --browser forces browser mode, --no-window serves headless (testing).
# Dependencies: Pillow + reportlab + pywebview. Package to PDFMaker.exe with
# build.bat (PyInstaller --onefile); the UI is embedded below, so the exe
# needs no extra data files.
import os
import re
import io
import sys
import json
import time
import logging
import threading
import datetime as _dt
import base64
import hashlib
import subprocess
import tempfile
import urllib.request
import urllib.error
import concurrent.futures

# Import Pillow at top level (not lazily inside functions) so PyInstaller
# bundles PIL._imaging and friends into the onefile EXE. Lazy imports led
# to "cannot import name '_imaging' from 'PIL'" in the frozen build.
try:
    from PIL import Image as _PILImage, ImageOps as _PILImageOps  # noqa: F401
    import PIL._imaging  # noqa: F401
except Exception:
    pass

def _config_dir():
    """Per-user config folder. PDFMAKER_CONFIG_DIR env var overrides (testing)."""
    override = os.environ.get("PDFMAKER_CONFIG_DIR")
    if override:
        return override
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, "PDFMaker")
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support/PDFMaker")
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "pdfmaker")


def _documents_dir():
    return os.path.join(os.path.expanduser("~"), "Documents")


def _monitoring_dir():
    return os.path.join(_documents_dir(), "Monitoring")


def _norm_path(path):
    return os.path.normpath(os.path.expanduser(str(path or "").strip().strip('"')))


def _same_path(a, b):
    return os.path.normcase(_norm_path(a)) == os.path.normcase(_norm_path(b))


_MONTH_NAMES = {m.lower() for m in
                ("January February March April May June July August September "
                 "October November December Jan Feb Mar Apr Jun Jul Aug Sep Sept Oct Nov Dec").split()}


def _is_year_name(name):
    return bool(re.fullmatch(r"(?:19|20)\d{2}", name or ""))


def _is_day_name(name):
    return bool(re.fullmatch(r"\d{2}-\d{2}-(?:19|20)\d{2}", name or ""))


def _is_month_name(name):
    n = (name or "").strip().lower()
    return n in _MONTH_NAMES or bool(re.fullmatch(r"0?[1-9]|1[0-2]", n))


def _list_dirs(path):
    try:
        return [os.path.join(path, n) for n in os.listdir(path)
                if os.path.isdir(os.path.join(path, n))]
    except OSError:
        return []


def _has_archive_structure(base):
    """True if base looks like an archive root: year folders, or day
    folders at depth 1-3 (base/DD, base/YYYY/DD, base/YYYY/Month/DD)."""
    if not base or not os.path.isdir(base):
        return False
    for child in _list_dirs(base):
        name = os.path.basename(child)
        if _is_year_name(name) or _is_day_name(name):
            return True
        for grand in _list_dirs(child):
            if _is_day_name(os.path.basename(grand)):
                return True
    return False


def _effective_base_root(base):
    """If base points at a day/year/month folder instead of the archive
    root, walk up to the root. Otherwise return it unchanged."""
    base = _norm_path(base)
    name = os.path.basename(base)
    parent = os.path.dirname(base)
    if _is_day_name(name):
        if _is_month_name(os.path.basename(parent)) and _is_year_name(os.path.basename(os.path.dirname(parent))):
            return os.path.dirname(os.path.dirname(parent))
        if _is_year_name(os.path.basename(parent)):
            return os.path.dirname(parent)
        return parent
    if _is_year_name(name):
        return parent
    if _is_month_name(name) and _is_year_name(os.path.basename(parent)):
        return os.path.dirname(parent)
    return base


def _day_candidates(base, d):
    """Possible locations of day d under archive root base, best first."""
    base = _effective_base_root(base)
    day = d.strftime("%d-%m-%Y")
    return [
        os.path.join(base, d.strftime("%Y"), d.strftime("%B"), day),
        os.path.join(base, d.strftime("%Y"), d.strftime("%b"), day),
        os.path.join(base, d.strftime("%Y"), d.strftime("%m"), day),
        os.path.join(base, d.strftime("%Y"), day),
        os.path.join(base, day),
    ]


def _canonical_day_path(base, d):
    return _day_candidates(base, d)[0]


def _resolve_day_path(base, d):
    """Existing folder for day d under base (any known layout, then a
    shallow scan), or None."""
    base = _effective_base_root(base)
    for cand in _day_candidates(base, d):
        if os.path.isdir(cand):
            return cand
    day = d.strftime("%d-%m-%Y")
    for child in _list_dirs(base):
        cand = os.path.join(child, day)
        if os.path.isdir(cand):
            return cand
        for grand in _list_dirs(child):
            cand = os.path.join(grand, day)
            if os.path.isdir(cand):
                return cand
    return None


def _default_base_root():
    # The user's archive lives in Documents\Monitoring — prefer it
    # whenever it exists, else plain Documents.
    mon = _monitoring_dir()
    if os.path.isdir(mon):
        return mon
    docs = _documents_dir()
    return docs if os.path.isdir(docs) else os.path.expanduser("~")


# To release a new version: bump VERSION here AND the VERSION file in the
# repo root to the same number, then push. Installed EXEs check that file
# on startup and update themselves — users never download a file manually.
VERSION = "2.4.0"
APP_VERSION = VERSION
UPDATE_VERSION_URL = "https://raw.githubusercontent.com/toorturay-blip/PDF-maker/main/VERSION"
UPDATE_EXE_URL = "https://github.com/toorturay-blip/PDF-maker/releases/download/v1.0.0/PDFMaker.exe"
UPDATE_RETRY_DEFER_SECS = 20 * 60  # see _update_worker: build-race guard

# Shown in the About / "What's new" popup (first launch after an update,
# and any time from Settings). Newest first; keep entries short.
CHANGELOG = [
    {"version": "2.4.0", "date": "2027-01-01", "items": [
        "Warm frosted-glass theme: peach ambient glow, translucent 24px panels, white pill rows",
        "Black pill primary actions, glass pill buttons, warm dark variant",
        "Light warm glass is the new default look (theme toggle still works)",
    ]},
    {"version": "2.3.5", "date": "2027-01-01", "items": [
        "QC from real screenshots: Quick PDF label no longer clipped, chip bar stays one row",
        "Type scale capped for scaled Windows displays, rail icons visible in dark mode",
        "Empty state icon aligned, sidebar text no longer clipped by the footer",
    ]},
    {"version": "2.3.1", "date": "2027-01-01", "items": [
        "QC fixes: correct version labels everywhere, dark-mode toggles and inputs readable",
        "Toolbar decluttered, sidebar warning no longer clipped, no duplicate folder toast",
        "Settings cards aligned, empty state clearer, stronger contrast in light and dark",
    ]},
    {"version": "2.3.0", "date": "2026-12-31", "items": [
        "Visual hierarchy: key clip count first, large and clear in the stats strip",
        "8-point grid spacing and a clean 4-size type scale across the app",
        "Layered glass surfaces with a subtle ambient accent glow (off in Performance mode)",
    ]},
    {"version": "2.2.1", "date": "2026-12-31", "items": [
        "Fixed Cannot find win-arm64 window error - WebView2 loader folders self-heal on startup",
    ]},
    {"version": "2.2.0", "date": "2026-12-31", "items": [
        "No more browser popup (127.0.0.1 says) - all confirmations are now in-app",
        "Quick PDF reads the real day plan first and no longer asks with a wrong 0 count",
        "Apple-style polish: cleaner contrast, alignment, smooth animations, icons spread by context",
    ]},
    {"version": "2.1.3", "date": "2026-12-31", "items": [
        "Fixed garbled headings/buttons (boxes between letters) from the icon pass",
    ]},
    {"version": "2.1.2", "date": "2026-12-31", "items": [
        "No emoji anywhere in the app - clean SVG line icons and plain text only",
    ]},
    {"version": "2.1.1", "date": "2026-12-31", "items": [
        "QC pass: proper line icons everywhere (no emoji icons), alignment fixes, duplicate-id bug fixed",
    ]},
    {"version": "2.1.0", "date": "2026-12-31", "items": [
        " Premium redesign — icon rail + panel sidebar, search on top, light & dark navy themes",
        " No more 'Failed to remove temporary directory' warning on close/update; old EXEs auto-cleaned",
        " Settings grouped with unsaved-changes indicator",
    ]},
    {"version": "2.0.2", "date": "2026-12-31", "items": [
        " Fixed the app hanging (\"Not Responding\") when closing — "
        "the close-confirm popup no longer freezes the window",
    ]},
    {"version": "2.0.1", "date": "2026-12-31", "items": [
        " Always opens in its own app window — no more silent jump to Chrome/localhost",
        " If the window cannot open, you now see why (and a log file is saved)",
    ]},
    {"version": "2.0.0", "date": "2026-12-31", "items": [
        " Premium redesign — design tokens, typography + spacing system",
        " Cleaner sidebar, toolbar, cards, buttons and dark theme",
        " Dashboard stats strip with real clip/PDF counts",
        " Breadcrumb no longer shows a misleading 0 pages",
    ]},
    {"version": "1.9.0", "date": "2026-12-31", "items": [
        "◫ Split view — two PDFs side by side with synced scrolling",
        " Share menu — Email / Google Drive / WhatsApp in one place "
        "(opens compose only, nothing auto-sends)",
        " Plugin / MCP status panel with copy-ready commands",
        " Performance mode — animations off, maximum speed",
        " Gestures — pinch to zoom, swipe to change page in the editor",
        " Calendar view of day folders (PDF counts, click to open)",
        "Favourite tools bar — pin editor tools (right-click to pin)",
        " Check-for-updates button in Settings + this What's-new popup",
    ]},
    {"version": "1.8.1", "date": "2026-12-31", "items": [
        "Page scrubber rail, category colour dots, build-time estimate",
        "Focus mode (F), Undo button inside toasts, auto dark following Windows",
        "Font-size slider, thumbnail quality Fast/Sharp toggle",
    ]},
    {"version": "1.8.0", "date": "2026-12-31", "items": [
        "Batch rename with pattern + preview, filter chips",
        "Editor compare before/after, history panel, session restore",
        "Drag images from Explorer, right-click page menu, compact list",
        "Live stats bar, update-ready badge, onboarding tour",
    ]},
    {"version": "1.7.0", "date": "2026-12-31", "items": [
        "Photoshop tools in the editor (select, brush, clone, text, redact…)",
        " Quick PDF — All Ready one-click build",
    ]},
    {"version": "1.5.0", "date": "2026-12-30", "items": [
        "Duplicate / blur / cut-off detection, one-click report",
        "Edit built PDFs, importance sorting, MCP 24 tools",
    ]},
]
CONFIG_FILE = os.path.join(_config_dir(), "pdfmaker_config.json")

IMAGE_EXTS = (".jpg", ".jpeg", ".png")

DEFAULT_CONFIG = {
    "sort_order": ["Daily Star", "TBS", "Financial Express", "Daily Observer", "Dhaka Tribune", "New Age", "Daily Sun",
                   "New Nation", "Asian Age", "Bangladesh Today", "TOB", "Prothom Alo", "Samakal", "Ittefaq", "Jugantor",
                   "Kaler Kantha", "Janakantha", "Naya Diganta", "Daily Inqilab", "Bonik Barta", "Bangladesh Pratidin",
                   "Sangbad", "Jaijaidin", "Manabzamin", "Amader Shomoy", "Sharebiz", "Ajker Patrika",
                   "Protidiner Bangladesh", "Shomoyer Alo", "Pratidiner Sangbad", "Desh Rupantor", "Kalbela",
                   "Rupali Bangladesh", "Khoborer Kagoj", "Amardesh", "Alokito Bangladesh"],
    "custom_names": {
        "Bank": "Bank news media monitoring report on {date}",
        "Economy": "Economy news media monitoring report on {date}",
        "Finance": "Finance news media monitoring report on {date}",
        "LPG": "LPG news media monitoring report on {date}",
        "LNG": "LNG news media monitoring report on {date}",
        "Power": "Power news media monitoring report on {date}",
    },
    "combined_groups": {
        "Banking & Finance news media monitoring report on {date}": ["Bank", "Economy", "Finance"],
        "Power, Energy & Mineral news media monitoring report on {date}": ["LPG", "LNG", "Power"],
    },
    "categories_to_process": ["Beximco", "Mineral", "Pride Group", "United Group"],
    "generic_pattern": "{folder} news media monitoring report on {date}.pdf",
    "blacklist": ["Old_Data", "Temp", "Backup", "OutputPDF"],
    "group_only": ["Economy", "Finance", "LPG"],
    "auto_open": True,
    "compress_enabled": True,
    "smart_compression": True,
    "manual_quality": 65,
    "base_root": "",  # archive root; "" = Documents\Monitoring if present, else Documents
    "ui_state": {},   # PDF / tab / zoom / mode; day always defaults to today
    "update_state": {},  # last auto-update attempt {version, time} (loop guard)
}


def load_config():
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    try:
        if os.path.exists(CONFIG_FILE):
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                cfg.update({k: v for k, v in saved.items() if v is not None})
    except Exception as e:
        logging.error(f"pdfmaker.load_config: {e}")
    saved_base = cfg.get("base_root") or ""
    base = _norm_path(saved_base) if saved_base else _default_base_root()
    # Correct a pointer at a day/year/month folder up to the archive root.
    base = _effective_base_root(base)
    # One-time migration: earlier versions defaulted to plain Documents,
    # but the archive actually lives in Documents\Monitoring, so today
    # was looked up under Documents\YYYY\... and never found. Switch
    # only when the saved root is that old default (Documents/home/empty
    # or missing) and Monitoring holds the archive. A deliberately
    # custom root that contains day folders is never overridden.
    mon = _monitoring_dir()
    old_default = (not saved_base or _same_path(base, _documents_dir())
                   or _same_path(base, os.path.expanduser("~"))
                   or not os.path.isdir(base))
    if old_default and not _same_path(base, mon) and os.path.isdir(mon):
        today = _dt.date.today()
        if (_resolve_day_path(mon, today)
                or _has_archive_structure(mon)
                or not _has_archive_structure(base)):
            base = mon
    cfg["base_root"] = base
    if not _same_path(base, saved_base):
        # Persist the corrected root so Settings shows the real archive.
        try:
            save_config(cfg)
        except Exception:
            pass
    return cfg


def save_config(cfg):
    try:
        os.makedirs(os.path.dirname(CONFIG_FILE), exist_ok=True)
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=4, ensure_ascii=False)
        return True
    except Exception as e:
        logging.error(f"pdfmaker.save_config: {e}")
        return False


def detect_date(folder):
    m = re.search(r"\d{2}-\d{2}-\d{4}", folder)
    if not m:
        return folder
    try:
        return _dt.datetime.strptime(m.group(0), "%d-%m-%Y").strftime("%B %d, %Y")
    except Exception:
        return m.group(0)


def make_sorter(sort_order):
    ranked = sorted(((n.lower().replace("_", " ").replace("-", " "), i) for i, n in enumerate(sort_order) if n.strip()),
                    key=lambda t: len(t[0]), reverse=True)

    def get_sort(path):
        base = os.path.basename(path).lower().replace("_", " ").replace("-", " ")
        for name, idx in ranked:
            if name in base:
                return (idx, os.path.basename(path).lower())
        return (999, os.path.basename(path).lower())
    return get_sort


def _images_in(folder):
    try:
        return [os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith(IMAGE_EXTS)]
    except OSError:
        return []


def _rel(day_folder, path):
    """Path relative to the day folder, forward slashes (stable in JSON)."""
    return os.path.relpath(path, day_folder).replace(os.sep, "/")



def _inside(day_folder, rel):
    """Absolute path for `rel` if it stays inside the day folder, else None."""
    if not rel or os.path.isabs(str(rel)):
        return None
    base = os.path.realpath(day_folder)
    full = os.path.realpath(os.path.join(base, str(rel).replace("/", os.sep)))
    try:
        if os.path.commonpath([base, full]) != base:
            return None
    except ValueError:
        return None
    return full


def build_tasks(day_folder, cfg, create_out=True):
    date_str = detect_date(os.path.basename(os.path.normpath(day_folder)))
    out_dir = os.path.join(day_folder, "OutputPDF")
    comp = cfg.get("compress_enabled", True)
    smart = cfg.get("smart_compression", True)
    qual = int(cfg.get("manual_quality", 65) or 65)
    black = {b.lower() for b in cfg.get("blacklist", [])}
    gonly = {g.lower() for g in cfg.get("group_only", [])}
    key = make_sorter(cfg.get("sort_order", []))
    tasks = []
    for cat in cfg.get("categories_to_process", []):
        if cat.lower() in black:
            continue
        cp = os.path.join(day_folder, cat)
        if not os.path.isdir(cp):
            continue
        j = _images_in(cp)
        if j:
            j.sort(key=key)
            name = f"{cat} news media monitoring report on {date_str}.pdf"
            tasks.append((j, os.path.join(out_dir, name), comp, smart, qual))
        for pattern, groups in cfg.get("combined_groups", {}).items():
            cj = []
            for g in groups:
                if g.lower() in black:
                    continue
                p = os.path.join(cp, g)
                if os.path.isdir(p):
                    cj.extend(_images_in(p))
            if cj:
                cj.sort(key=key)
                try:
                    name = pattern.format(date=date_str)
                except (KeyError, IndexError, ValueError):
                    name = pattern
                if not name.lower().endswith(".pdf"):
                    name += ".pdf"
                tasks.append((cj, os.path.join(out_dir, name), comp, smart, qual))
        try:
            subs = sorted(d for d in os.listdir(cp) if os.path.isdir(os.path.join(cp, d)) and d.lower() not in black)
        except OSError:
            subs = []
        for sf in subs:
            if sf.lower() in gonly:
                continue
            j = _images_in(os.path.join(cp, sf))
            if not j:
                continue
            j.sort(key=key)
            pat = cfg.get("custom_names", {}).get(sf, cfg.get("generic_pattern", "{folder} {date}.pdf"))
            try:
                name = pat.format(folder=sf, date=date_str)
            except (KeyError, IndexError, ValueError):
                name = f"{sf} {date_str}"
            if not name.lower().endswith(".pdf"):
                name += ".pdf"
            tasks.append((j, os.path.join(out_dir, name), comp, smart, qual))
    if tasks and create_out:
        os.makedirs(out_dir, exist_ok=True)
    return tasks


_FILTERS = ("none","grayscale","sepia","invert","posterize","solarize",
            "autocontrast","equalize","edges","emboss","detail","smooth")
def _clamp(v, lo, hi, d=0.0):
    try: return max(lo, min(hi, float(v)))
    except (TypeError, ValueError): return d

def normalize_edit(edit):
    """Validate per-page edit: crop/pad + Photoshop-style ops.
    adj {brightness,contrast,saturation,sharpness -100..100, blur 0..20,
    gamma 0.2..3, levels [lo,hi]}, tf {rotate deg, flip_h, flip_v,
    scale %}, filter name, ann [annotations in 0..1 coords].
    Returns clean dict or None. Originals never touched."""
    if not isinstance(edit, dict):
        return None
    try:
        crop = [float(v) for v in (edit.get("crop") or [0, 0, 1, 1])]
        pad = [float(v) for v in (edit.get("pad") or [0, 0, 0, 0])]
    except (TypeError, ValueError):
        return None
    if len(crop) != 4 or len(pad) != 4:
        return None
    x0, y0, x1, y1 = crop
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        return None
    if (x1 - x0) < 0.02 or (y1 - y0) < 0.02:
        return None
    if any(v < 0 or v > 0.5 for v in pad):
        return None
    out = {"crop": [round(v, 4) for v in crop],
           "pad": [round(v, 4) for v in pad]}
    a = edit.get("adj") or {}
    if isinstance(a, dict):
        adj = {}
        for k in ("brightness","contrast","saturation","sharpness"):
            v = _clamp(a.get(k), -100, 100)
            if v: adj[k] = round(v, 1)
        if _clamp(a.get("blur"), 0, 20): adj["blur"] = round(_clamp(a.get("blur"),0,20),1)
        g = _clamp(a.get("gamma"), 0.2, 3, 1.0)
        if abs(g - 1.0) > 0.01: adj["gamma"] = round(g, 2)
        lv = a.get("levels")
        if isinstance(lv, (list, tuple)) and len(lv) == 2:
            lo, hi = _clamp(lv[0],0,254), _clamp(lv[1],1,255,255)
            if hi > lo and (lo > 0 or hi < 255): adj["levels"] = [lo, hi]
        if adj: out["adj"] = adj
    t = edit.get("tf") or {}
    if isinstance(t, dict):
        tf = {}
        r = _clamp(t.get("rotate"), -180, 180)
        if r: tf["rotate"] = round(r, 1)
        if t.get("flip_h"): tf["flip_h"] = 1
        if t.get("flip_v"): tf["flip_v"] = 1
        sc = _clamp(t.get("scale"), 10, 400, 100)
        if abs(sc - 100) > 0.5: tf["scale"] = round(sc, 1)
        if tf: out["tf"] = tf
    f = edit.get("filter")
    if f in _FILTERS and f != "none": out["filter"] = f
    ann = edit.get("ann")
    if isinstance(ann, list) and ann:
        clean = []
        for it in ann[:400]:
            if not isinstance(it, dict): continue
            k = it.get("k")
            if k not in ("draw","erase","highlight","redact","rect","ellipse",
                         "line","text","clone","sel_erase","sel_highlight",
                         "sel_redact","wand_erase"):
                continue
            c = {"k": k}
            pts = it.get("pts")
            if isinstance(pts, list):
                c["pts"] = [[round(_clamp(q[0],-0.2,1.2),4),
                             round(_clamp(q[1],-0.2,1.2),4)]
                            for q in pts[:2000]
                            if isinstance(q,(list,tuple)) and len(q)==2]
            for key in ("x","y","x2","y2","sx","sy"):
                if key in it: c[key] = round(_clamp(it[key],-0.2,1.2),4)
            if it.get("shape") in ("rect","ellipse","lasso"): c["shape"]=it["shape"]
            col = str(it.get("color") or "#e03131")
            c["color"] = col if re.fullmatch(r"#[0-9a-fA-F]{6}", col) else "#e03131"
            c["size"] = round(_clamp(it.get("size"), 1, 80, 6), 1)
            if k == "text":
                c["text"] = str(it.get("text") or "")[:200]
                if not c["text"]: continue
            clean.append(c)
        if clean: out["ann"] = clean
    if (out["crop"] == [0,0,1,1] and out["pad"] == [0,0,0,0]
            and len(out) == 2):
        return None
    return out


def _apply_filter(im, name):
    from PIL import Image, ImageFilter, ImageOps
    if name == "grayscale": return ImageOps.grayscale(im).convert("RGB")
    if name == "sepia":
        g = ImageOps.grayscale(im)
        return Image.merge("RGB", (g.point(lambda v: min(255,int(v*1.07))),
            g.point(lambda v: min(255,int(v*0.88))),
            g.point(lambda v: min(255,int(v*0.68)))))
    if name == "invert": return ImageOps.invert(im)
    if name == "posterize": return ImageOps.posterize(im, 3)
    if name == "solarize": return ImageOps.solarize(im, 128)
    if name == "autocontrast": return ImageOps.autocontrast(im)
    if name == "equalize": return ImageOps.equalize(im)
    if name == "edges": return im.filter(ImageFilter.FIND_EDGES)
    if name == "emboss": return im.filter(ImageFilter.EMBOSS)
    if name == "detail": return im.filter(ImageFilter.DETAIL)
    if name == "smooth": return im.filter(ImageFilter.SMOOTH_MORE)
    return im


def _apply_ann(im, ann):
    from PIL import Image, ImageDraw, ImageFont
    W, H = im.size
    def P(x, y): return (x * W, y * H)
    def font(px):
        for fp in ("C:/Windows/Fonts/arialbd.ttf","C:/Windows/Fonts/arial.ttf",
                   "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
            try: return ImageFont.truetype(fp, max(8, int(px)))
            except Exception: pass
        return ImageFont.load_default()
    for it in ann:
        k, col = it["k"], it.get("color", "#e03131")
        size = max(1.0, it.get("size", 6) / 1000.0 * W)
        pts = [P(q[0], q[1]) for q in it.get("pts") or []]
        if k in ("draw","erase","clone") and pts:
            if k == "clone":
                src = im.copy(); dx = (it.get("sx",0)-pts[0][0]/W)*W
                dy = (it.get("sy",0)-pts[0][1]/H)*H; r = size/2
                for (x,y) in pts:
                    box = (int(x+dx-r),int(y+dy-r),int(x+dx+r),int(y+dy+r))
                    patch = src.crop(box)
                    mask = Image.new("L", patch.size, 0)
                    ImageDraw.Draw(mask).ellipse([0,0,patch.size[0],patch.size[1]], fill=255)
                    im.paste(patch, (int(x-r),int(y-r)), mask)
            else:
                d = ImageDraw.Draw(im)
                c = "#ffffff" if k == "erase" else col
                if len(pts) == 1: pts = pts * 2
                d.line(pts, fill=c, width=int(size), joint="curve")
                r = size/2
                for (x,y) in (pts[0], pts[-1]):
                    d.ellipse([x-r,y-r,x+r,y+r], fill=c)
        elif k in ("highlight","redact","rect","ellipse","line",
                   "sel_erase","sel_highlight","sel_redact"):
            shape = it.get("shape") or ("ellipse" if k=="ellipse" else "rect")
            fill = {"highlight":"#ffe600","sel_highlight":"#ffe600",
                    "redact":"#000000","sel_redact":"#000000",
                    "sel_erase":"#ffffff"}.get(k)
            if k in ("highlight","sel_highlight"):
                ov = Image.new("RGB", im.size, (255,230,0))
                mask = Image.new("L", im.size, 0); md = ImageDraw.Draw(mask)
                if shape == "lasso" and len(pts) > 2: md.polygon(pts, fill=110)
                elif shape == "ellipse":
                    md.ellipse([P(it.get("x",0),it.get("y",0)),
                                P(it.get("x2",0),it.get("y2",0))], fill=110)
                else:
                    md.rectangle([P(it.get("x",0),it.get("y",0)),
                                  P(it.get("x2",0),it.get("y2",0))], fill=110)
                im.paste(ov, (0,0), mask); continue
            d = ImageDraw.Draw(im)
            box = [P(it.get("x",0),it.get("y",0)), P(it.get("x2",0),it.get("y2",0))]
            if shape == "lasso" and len(pts) > 2:
                d.polygon(pts, fill=fill, outline=None if fill else col)
            elif shape == "ellipse" or k == "ellipse":
                d.ellipse(box, fill=fill, outline=None if fill else col,
                          width=int(size))
            elif k == "line":
                d.line(box, fill=col, width=int(size))
            else:
                d.rectangle(box, fill=fill, outline=None if fill else col,
                            width=int(size))
        elif k == "text":
            d = ImageDraw.Draw(im)
            d.text(P(it.get("x",0), it.get("y",0)), it.get("text",""),
                   fill=col, font=font(size * 4))
        elif k == "wand_erase":
            try:
                from PIL import ImageDraw as _ID
                _ID.floodfill(im, (int(it.get("x",0)*W), int(it.get("y",0)*H)),
                              (255,255,255), thresh=int(it.get("size",30)))
            except Exception:
                pass
    return im


def apply_edit(im, edit):
    """Crop -> transform -> adjust/filter -> annotations -> white pad."""
    from PIL import Image, ImageEnhance, ImageFilter, ImageOps
    if not edit:
        return im
    edit = normalize_edit(edit) or edit
    w, h = im.size
    x0, y0, x1, y1 = edit["crop"]
    box = (int(round(x0 * w)), int(round(y0 * h)),
           max(int(round(x0 * w)) + 1, int(round(x1 * w))),
           max(int(round(y0 * h)) + 1, int(round(y1 * h))))
    im = im.crop(box)
    tf = edit.get("tf") or {}
    if tf.get("flip_h"): im = ImageOps.mirror(im)
    if tf.get("flip_v"): im = ImageOps.flip(im)
    if tf.get("rotate"):
        im = im.rotate(-tf["rotate"], expand=True, fillcolor=(255,255,255),
                       resample=Image.Resampling.BICUBIC)
    if tf.get("scale"):
        f = tf["scale"] / 100.0
        im = im.resize((max(1,int(im.size[0]*f)), max(1,int(im.size[1]*f))),
                       Image.Resampling.LANCZOS)
    a = edit.get("adj") or {}
    if a.get("levels"):
        lo, hi = a["levels"]; span = max(1.0, hi - lo)
        lut = [max(0, min(255, int((i - lo) * 255 / span))) for i in range(256)]
        im = im.point(lut * 3)
    if a.get("gamma"):
        g = a["gamma"]
        lut = [max(0, min(255, int(255 * (i / 255.0) ** (1.0 / g))))
               for i in range(256)]
        im = im.point(lut * 3)
    for key, cls in (("brightness",ImageEnhance.Brightness),
                     ("contrast",ImageEnhance.Contrast),
                     ("saturation",ImageEnhance.Color),
                     ("sharpness",ImageEnhance.Sharpness)):
        if a.get(key):
            im = cls(im).enhance(max(0.0, 1 + a[key] / 100.0))
    if a.get("blur"):
        im = im.filter(ImageFilter.GaussianBlur(a["blur"] / 4.0))
    if edit.get("filter"):
        im = _apply_filter(im, edit["filter"])
    if edit.get("ann"):
        im = _apply_ann(im, edit["ann"])
    t, r, b, l = edit["pad"]
    if t or r or b or l:
        cw, ch = im.size
        pl, pr = int(round(l * cw)), int(round(r * cw))
        pt, pb = int(round(t * ch)), int(round(b * ch))
        canvas = Image.new("RGB", (cw + pl + pr, ch + pt + pb), (255, 255, 255))
        canvas.paste(im, (pl, pt))
        im = canvas
    return im


def render_pdf(task, progress_cb=None, title=None, edits=None):
    from PIL import Image
    from reportlab.pdfgen import canvas as pdf_canvas
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.utils import ImageReader
    files, out, comp, smart, qual = task
    name = os.path.basename(out)
    if not files:
        return False, f"Skipped (no images): {name}", 0
    failed = []
    try:
        pw, ph = A4
        c = pdf_canvas.Canvas(out, pagesize=A4)
        c.setTitle(title or os.path.splitext(name)[0])
        pages = 0
        for fi, jpg in enumerate(files):
            try:
                edit = edits[fi] if edits and fi < len(edits) else None
                do, tw, tq = False, 1600, 65
                if comp:
                    if smart:
                        do = os.path.getsize(jpg) > 400 * 1024
                    else:
                        do, tq = True, qual
                        tw = 2500 if qual > 80 else (1600 if qual > 50 else 1000)
                if edit:
                    from PIL import ImageOps
                    with Image.open(jpg) as im:
                        im = ImageOps.exif_transpose(im)
                        im = im.convert("RGB") if im.mode != "RGB" else im
                        im = apply_edit(im, edit)
                        w, h = im.size
                        tw2 = tw if do else 2500
                        if w > tw2:
                            im = im.resize((tw2, max(1, int(h * tw2 / float(w)))), Image.Resampling.BILINEAR)
                        buf = io.BytesIO()
                        im.save(buf, format="JPEG", quality=tq if do else 88, optimize=True)
                        buf.seek(0)
                        obj = ImageReader(buf)
                elif do:
                    with Image.open(jpg) as im:
                        im = im.convert("RGB") if im.mode != "RGB" else im
                        w, h = im.size
                        if w > tw:
                            im = im.resize((tw, max(1, int(h * tw / float(w)))), Image.Resampling.BILINEAR)
                        buf = io.BytesIO()
                        im.save(buf, format="JPEG", quality=tq, optimize=True)
                        buf.seek(0)
                        obj = ImageReader(buf)
                else:
                    obj = ImageReader(jpg)
                wpx, hpx = obj.getSize()
                sc = min(pw / wpx, ph / hpx, 1.0)
                dw, dh = wpx * sc, hpx * sc
                c.setFillColorRGB(1, 1, 1)
                c.rect(0, 0, pw, ph, fill=1, stroke=0)
                c.drawImage(obj, (pw - dw) / 2, (ph - dh) / 2, dw, dh, preserveAspectRatio=True, anchor="c")
                c.showPage()
                pages += 1
                if progress_cb:
                    progress_cb(pages, len(files))
            except Exception as e:
                failed.append(f"{os.path.basename(jpg)} ({type(e).__name__})")
        if pages == 0:
            return False, f"{name}: every page failed ({len(failed)} image(s))", 0
        c.save()
        if failed:
            more = f" +{len(failed) - 3} more" if len(failed) > 3 else ""
            return True, f"{name} — {pages} page(s), SKIPPED: {', '.join(failed[:3])}{more}", pages, "warn"
        return True, f"{name} — {pages} page(s)", pages
    except Exception as e:
        return False, f"{name}: {type(e).__name__}: {e}", 0


def reveal(path):
    """Open a folder in the OS file manager (Explorer/Finder/xdg-open).
    A file path is selected/highlighted in its folder instead (Share
    menu's "Show file", so it can be drag-attached to mail/WhatsApp)."""
    p = (path or "").strip().strip('"')
    if os.path.isfile(p):
        try:
            if sys.platform.startswith("win"):
                subprocess.Popen(["explorer", "/select,", p])
            elif sys.platform == "darwin":
                subprocess.Popen(["open", "-R", p])
            else:
                subprocess.Popen(["xdg-open", os.path.dirname(p)])
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": f"Could not show file: {e}"}
    if not os.path.isdir(p):
        return {"ok": False, "error": "That folder doesn't exist."}
    try:
        if sys.platform.startswith("win"):
            os.startfile(p)  # noqa: S606 - user's own folder, by request
        elif sys.platform == "darwin":
            import subprocess
            subprocess.Popen(["open", p])
        else:
            import subprocess
            subprocess.Popen(["xdg-open", p])
        return {"ok": True}
    except Exception as e:
        return {"ok": False, "error": f"Could not open folder: {e}"}



# ---------------------------------------------------------------------------
# Duplicate + blur detection, one-click report helpers, PDF page editing.
# No new dependencies (the EXE build installs only Pillow/reportlab/
# pywebview): duplicates use SHA-256 + a 64-bit dHash, blur uses the
# variance of a Laplacian edge filter, and PDF editing copies page
# objects directly (quality/text preserved) for ordinary PDFs.
# ---------------------------------------------------------------------------
_DUP_CACHE = {}
_DUP_LOCK = threading.Lock()

def _image_fingerprint(full):
    """(size, sha256-or-None, dhash, aspect, blur_score) cached by
    path+mtime+size. sha256 is filled lazily by _file_sha (only same-size
    files need it for exact-duplicate checks)."""
    st = os.stat(full)
    key = f"{os.path.realpath(full)}|{st.st_mtime_ns}|{st.st_size}"
    with _DUP_LOCK:
        hit = _DUP_CACHE.get(key)
    if hit:
        return hit
    from PIL import Image, ImageOps, ImageFilter
    with Image.open(full) as im:
        try:
            im.draft("L", (512, 512 * 4))
        except Exception:
            pass
        im = ImageOps.exif_transpose(im)
        w, h = im.size
        aspect = (w / h) if h else 0
        gray = im.convert("L")
        small = gray.resize((17, 16), Image.Resampling.BILINEAR)
        px = list(small.getdata())
        bits = 0
        for row in range(16):
            for col in range(16):
                bits = (bits << 1) | (1 if px[row * 17 + col] > px[row * 17 + col + 1] else 0)
        # Blur: variance of Laplacian on a <=512px-wide copy. Sharp
        # newspaper text scores in the hundreds/thousands; a blurred
        # scan collapses toward tens. Scale-free enough across scans
        # because every image is measured at the same width.
        bw = min(512, gray.width)
        bg = gray.resize((bw, max(1, round(gray.height * bw / gray.width))),
                         Image.Resampling.BILINEAR) if gray.width > bw else gray
        lap = bg.filter(ImageFilter.Kernel(
            (3, 3), (0, 1, 0, 1, -4, 1, 0, 1, 0), scale=1, offset=128))
        data = list(lap.getdata())
        mean = sum(data) / len(data) if data else 0
        blur = sum((v - mean) ** 2 for v in data) / len(data) if data else 0
        cutoff = _cutoff_edges(bg)
        thumb = bytes(gray.resize((64, 64), Image.Resampling.BILINEAR).getdata())
    out = {"size": st.st_size, "sha": None, "dhash": bits,
           "aspect": aspect, "blur": round(float(blur), 1),
           "cutoff": cutoff, "thumb": thumb, "width": w, "height": h}
    with _DUP_LOCK:
        if len(_DUP_CACHE) > 4000:
            _DUP_CACHE.clear()
        _DUP_CACHE[key] = out
    return out

def _file_sha(full, fp):
    if fp.get("sha"):
        return fp["sha"]
    h = hashlib.sha256()
    with open(full, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 256), b""):
            h.update(chunk)
    fp["sha"] = h.hexdigest()
    return fp["sha"]


def _cutoff_edges(gray):
    """Detect a headline/text line cut off by the image edge.
    Ink touching the outermost rows/columns on a mostly-white ground
    means the crop sliced through text; a photo bleeding to the edge
    is mostly dark, so it is not flagged. Returns per-edge
    {score, level} plus the worst edge. Score ~ % of the edge length
    where ink touches the border."""
    w, h = gray.size
    if w < 40 or h < 40:
        return {"worst": None, "score": 0, "level": "ok", "edges": {}}
    px = gray.load()
    band = max(2, round(min(w, h) * 0.004))
    def edge_stats(coords_along, get, depth_max):
        # coords_along: positions along edge; get(along, depth)->value
        touch = ink = total = 0
        for a in coords_along:
            hit = False
            for d in range(band):
                total += 1
                if get(a, d) < 110:
                    ink += 1; hit = True
            if hit:
                touch += 1
        coverage = touch / max(1, len(coords_along))
        ink_frac = ink / max(1, total)
        # Strip just inside the edge: cut text sits on white paper,
        # a photo bleeding to the edge does not.
        strip = max(band + 4, round(depth_max * 0.06))
        white = dark = cells = 0
        row_ink = []
        for d in range(strip):
            r_ink = 0
            for a in coords_along:
                v = get(a, d); cells += 1
                if v > 200:
                    white += 1
                if v < 110:
                    dark += 1; r_ink += 1
            row_ink.append(r_ink / max(1, len(coords_along)))
        white_frac = white / max(1, cells)
        # Solid headline bar sliced by the edge: solid ink at the
        # border, then a white gap a little way in.
        solid_bar = (coverage >= 0.7 and ink_frac >= 0.6
                     and any(r < 0.05 for r in row_ink[band:]))
        if solid_bar or (coverage >= 0.08 and ink_frac >= 0.01
                         and white_frac >= 0.45):
            level = "likely"
        elif coverage >= 0.04 and ink_frac >= 0.005 and white_frac >= 0.35:
            level = "possible"
        else:
            level = "ok"
        return {"score": round(coverage * 100, 1),
                "ink": round(ink_frac * 100, 1), "level": level}
    edges = {
        "top": edge_stats(range(w), lambda x, d: px[x, d], h),
        "bottom": edge_stats(range(w), lambda x, d: px[x, h - 1 - d], h),
        "left": edge_stats(range(h), lambda y, d: px[d, y], w),
        "right": edge_stats(range(h), lambda y, d: px[w - 1 - d, y], w),
    }
    rank = {"ok": 0, "possible": 1, "likely": 2}
    worst = max(edges, key=lambda e: (rank[edges[e]["level"]],
                                      edges[e]["score"]))
    return {"worst": worst if edges[worst]["level"] != "ok" else None,
            "score": edges[worst]["score"],
            "level": edges[worst]["level"], "edges": edges}

def blur_level(score):
    """Calibrated at 512px (sharp text ~1000+, blurred ~100):
    <160 blurry, <400 soft."""
    if score < 160:
        return "blurry"
    if score < 400:
        return "soft"
    return "sharp"

# Importance sorting (owner rule): important news on top, strongest
# context first — edotco / GP / Beximco / ASK / United are strongest.
_IMPORTANCE_TIERS = [
    (100, ("edotco",)),
    (95, ("grameenphone", "gp")),
    (90, ("beximco",)),
    (85, ("ask",)),
    (80, ("united",)),
    (70, ("robi",)),
    (68, ("banglalink",)),
    (66, ("teletalk",)),
    (60, ("pride",)),
]

def importance_score(text):
    """Score a page by filename/source context. Strongest matching
    tier wins, extra strong mentions add a little, front-page
    signals break ties upward."""
    t = " " + re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()) + " "
    best = 0; hits = 0
    for score, words in _IMPORTANCE_TIERS:
        for w in words:
            if f" {w} " in t:
                best = max(best, score); hits += 1
    score = best + min(4, max(0, hits - 1))
    if re.search(r"\b(front page|page 1|p1|lead|headline)\b", t):
        score += 3
    return score

def importance_order(images):
    """images: plan image dicts (newspaper order). Stable sort,
    strongest context first, newspaper order breaks ties."""
    scored = [(importance_score(f"{i.get('file','')} {i.get('source','')} {i.get('rel','')}"), k, i)
              for k, i in enumerate(images)]
    scored.sort(key=lambda x: (-x[0], x[1]))
    return scored


def find_duplicates(entries):
    """entries: [{rel,file,source,full,pdfs}] in display order.
    Returns groups (exact = identical bytes; near = dHash distance <=14/256
    with matching aspect). First item of each group is the keeper."""
    fps = []
    for e in entries:
        try:
            fps.append(_image_fingerprint(e["full"]))
        except Exception:
            fps.append(None)
    parent = list(range(len(entries)))
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)
    exact_pairs = set()
    by_size = {}
    for i, fp in enumerate(fps):
        if fp and fp["size"] > 0:
            by_size.setdefault(fp["size"], []).append(i)
    for idxs in by_size.values():
        if len(idxs) < 2:
            continue
        by_sha = {}
        for i in idxs:
            try:
                by_sha.setdefault(_file_sha(entries[i]["full"], fps[i]), []).append(i)
            except OSError:
                pass
        for same in by_sha.values():
            for j in same[1:]:
                union(same[0], j); exact_pairs.add((same[0], j))
    for i in range(len(entries)):
        if not fps[i]:
            continue
        for j in range(i + 1, len(entries)):
            if not fps[j] or find(i) == find(j):
                continue
            a, b = fps[i]["aspect"], fps[j]["aspect"]
            if not a or not b or abs(a - b) / max(a, b) > 0.02:
                continue
            if bin(fps[i]["dhash"] ^ fps[j]["dhash"]).count("1") > 14:
                continue
            # dHash alone collapses similar text layouts; require the
            # actual pixels to match too (same clipping re-saved has a
            # tiny mean difference, a different story does not).
            ta, tb = fps[i].get("thumb"), fps[j].get("thumb")
            if ta and tb and len(ta) == len(tb):
                mad = sum(abs(x - y) for x, y in zip(ta, tb)) / len(ta)
                if mad > 3:
                    continue
            union(i, j)
    groups = {}
    for i in range(len(entries)):
        groups.setdefault(find(i), []).append(i)
    out = []
    for idxs in groups.values():
        if len(idxs) < 2:
            continue
        shas = {fps[i].get("sha") for i in idxs if fps[i]}
        kind = "exact" if len(shas) == 1 and None not in shas else "near"
        items = []
        for i in idxs:
            e = entries[i]
            items.append({"rel": e["rel"], "file": e["file"],
                          "source": e.get("source", ""),
                          "pdfs": e.get("pdfs", []),
                          "size": fps[i]["size"] if fps[i] else 0,
                          "index": i})
        out.append({"kind": kind, "items": items,
                    "keep": items[0]["rel"],
                    "extras": [x["rel"] for x in items[1:]]})
    out.sort(key=lambda g: g["items"][0]["index"])
    return out

# ---- minimal PDF page editor (object-copy; no new dependency) ----
class PdfEditError(ValueError):
    pass

def _pdf_split(body):
    """(dict_part, stream_part) — stream_part includes b'stream...endstream'."""
    m = re.search(rb"(?m)^stream\r?\n", body)
    if not m:
        m = re.search(rb"stream\r?\n", body)
    if not m:
        return body, b""
    return body[:m.start()], body[m.start():]

def _pdf_ref(body, key):
    d, _ = _pdf_split(body)
    m = re.search(rb"/" + key + rb"\s+(\d+)\s+\d+\s+R", d)
    return int(m.group(1)) if m else None

def _pdf_dict_value(body, key):
    """Raw value bytes for a top-level-ish key (ref/number/name/array)."""
    d, _ = _pdf_split(body)
    m = re.search(rb"/" + key + rb"\s+(\d+\s+\d+\s+R|-?[\d.]+|/[A-Za-z0-9_]+|\[[^\]]*\])", d)
    return m.group(1) if m else None

def _pdf_set_key(body, key, value):
    """Set/replace /key value in the dict part; value=None removes a
    simple value. Stream bytes are never touched."""
    d, stream = _pdf_split(body)
    pat = rb"/" + key + rb"\s+(\d+\s+\d+\s+R|-?[\d.]+|/[A-Za-z0-9_]+|\[[^\]]*\])"
    if value is None:
        d2 = re.sub(pat, b"", d, count=1)
        return d2 + stream
    if re.search(pat, d):
        d2 = re.sub(pat, b"/" + key + b" " + value, d, count=1)
    else:
        idx = d.rfind(b">>")
        if idx < 0:
            raise PdfEditError("Unsupported PDF page structure.")
        d2 = d[:idx] + b"/" + key + b" " + value + b" " + d[idx:]
    return d2 + stream

def _pdf_parse(data):
    """Parse an ordinary (non-encrypted, no object/xref streams) PDF.
    Returns {objects:{num:body}, root, info, pages_root, page_nums,
    page_info:[{width,height,rotate}], tree_nodes:set}."""
    if not data.startswith(b"%PDF-"):
        raise PdfEditError("That file is not a PDF.")
    if b"/ObjStm" in data or b"/Encrypt" in data:
        raise PdfEditError("This PDF uses object streams or encryption, "
                           "which Edit PDF cannot rewrite safely yet.")
    objects = {}
    for m in re.finditer(rb"(?m)^(\d+)\s+(\d+)\s+obj\b", data):
        end = data.find(b"endobj", m.end())
        if end < 0:
            continue
        body = data[m.end():end].strip(b"\r\n")
        objects[int(m.group(1))] = body  # later (incremental) wins
    if not objects:
        raise PdfEditError("No PDF objects found — unsupported PDF.")
    root = info = None
    for m in re.finditer(rb"trailer\s*<<(.*?)>>", data, re.S):
        rm = re.search(rb"/Root\s+(\d+)\s+\d+\s+R", m.group(1))
        if rm:
            root = int(rm.group(1))
        im = re.search(rb"/Info\s+(\d+)\s+\d+\s+R", m.group(1))
        if im:
            info = int(im.group(1))
    if root is None or root not in objects:
        # xref-stream PDFs land here.
        raise PdfEditError("This PDF uses a cross-reference stream, "
                           "which Edit PDF cannot rewrite safely yet.")
    pages_root = _pdf_ref(objects[root], b"Pages")
    if pages_root is None or pages_root not in objects:
        raise PdfEditError("PDF has no page tree.")
    page_nums, page_info, tree_nodes = [], [], set()
    def walk(num, inherited, depth=0):
        if depth > 30 or num not in objects:
            raise PdfEditError("Broken PDF page tree.")
        body = objects[num]
        d, _ = _pdf_split(body)
        inh = dict(inherited)
        for key in (b"MediaBox", b"CropBox", b"Rotate", b"Resources"):
            v = _pdf_dict_value(body, key)
            if v is not None:
                inh[key] = v
        if re.search(rb"/Type\s*/Page(?![A-Za-z])", d) or b"/Kids" not in d:
            page_nums.append(num)
            mb = inh.get(b"MediaBox", b"[0 0 595 842]")
            nums = [float(x) for x in re.findall(rb"-?[\d.]+", mb)]
            w = abs(nums[2] - nums[0]) if len(nums) == 4 else 595
            h = abs(nums[3] - nums[1]) if len(nums) == 4 else 842
            try:
                rot = int(float(inh.get(b"Rotate", b"0"))) % 360
            except ValueError:
                rot = 0
            page_info.append({"width": round(w, 1), "height": round(h, 1),
                              "rotate": rot, "inherited": inh})
            return
        tree_nodes.add(num)
        km = re.search(rb"/Kids\s*\[(.*?)\]", d, re.S)
        if not km:
            raise PdfEditError("Broken PDF page tree (no Kids).")
        for ref in re.finditer(rb"(\d+)\s+\d+\s+R", km.group(1)):
            walk(int(ref.group(1)), inh, depth + 1)
    walk(pages_root, {})
    if not page_nums:
        raise PdfEditError("PDF has no pages.")
    return {"objects": objects, "root": root, "info": info,
            "pages_root": pages_root, "page_nums": page_nums,
            "page_info": page_info, "tree_nodes": tree_nodes}

def _pdf_remap_refs(body, offset):
    d, stream = _pdf_split(body)
    d = re.sub(rb"(\d+)\s+\d+\s+R",
               lambda m: b"%d 0 R" % (int(m.group(1)) + offset), d)
    return d + stream

def pdf_edit_bytes(docs, pages):
    """docs: {name: parsed}; pages: [{doc, src(0-based), rotate(add)}].
    Returns new PDF bytes with pages in the given order (reorder /
    delete / duplicate / rotate / merge across docs)."""
    if not pages:
        raise PdfEditError("Keep at least one page.")
    main_name = pages[0]["doc"]
    main = docs[main_name]
    objects = {}
    # Main doc objects as-is (generation normalised to 0 in dicts).
    for num, body in main["objects"].items():
        objects[num] = _pdf_remap_refs(body, 0)
    offsets = {main_name: 0}
    next_num = max(objects) + 1
    for name, doc in docs.items():
        if name == main_name:
            continue
        offsets[name] = next_num
        for num, body in doc["objects"].items():
            if num == doc["root"] or num in doc["tree_nodes"]:
                continue
            objects[next_num + num] = _pdf_remap_refs(body, next_num)
        next_num += max(doc["objects"]) + 1
    kids = []
    used = set()
    for spec in pages:
        doc = docs[spec["doc"]]
        src = int(spec["src"])
        if not (0 <= src < len(doc["page_nums"])):
            raise PdfEditError(f"Page {src + 1} does not exist in {spec['doc']}.")
        orig_num = doc["page_nums"][src]
        body = objects[offsets[spec["doc"]] + orig_num]
        # Bake inherited page attributes in (flat page tree).
        for key, val in doc["page_info"][src]["inherited"].items():
            if _pdf_dict_value(body, key) is None:
                v = val
                rm = re.fullmatch(rb"(\d+)\s+\d+\s+R", v)
                if rm:  # inherited ref belongs to the source doc
                    v = b"%d 0 R" % (int(rm.group(1)) + offsets[spec["doc"]])
                body = _pdf_set_key(body, key, v)
        rot = (doc["page_info"][src]["rotate"] + int(spec.get("rotate") or 0)) % 360
        body = _pdf_set_key(body, b"Rotate", str(rot).encode())
        body = _pdf_set_key(body, b"Parent",
                            b"%d 0 R" % main["pages_root"])
        num = offsets[spec["doc"]] + orig_num
        if num in used:  # duplicated page: clone the page object
            num = next_num; next_num += 1
        used.add(num)
        objects[num] = body
        kids.append(num)
    # Flatten the main page tree.
    proot = objects[main["pages_root"]]
    kids_val = b"[" + b" ".join(b"%d 0 R" % k for k in kids) + b"]"
    proot = _pdf_set_key(proot, b"Kids", kids_val)
    proot = _pdf_set_key(proot, b"Count", str(len(kids)).encode())
    proot = _pdf_set_key(proot, b"Parent", None)
    objects[main["pages_root"]] = proot
    # Drop now-orphaned intermediate page-tree nodes of the main doc.
    for num in main["tree_nodes"]:
        if num != main["pages_root"]:
            objects.pop(num, None)
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets_out = {}
    for num in sorted(objects):
        offsets_out[num] = len(out)
        out += b"%d 0 obj\n" % num + objects[num] + b"\nendobj\n"
    xref = len(out)
    size = max(objects) + 1
    out += b"xref\n0 %d\n" % size
    out += b"0000000000 65535 f \n"
    for num in range(1, size):
        if num in offsets_out:
            out += b"%010d 00000 n \n" % offsets_out[num]
        else:
            out += b"0000000000 65535 f \n"
    trailer = b"<< /Size %d /Root %d 0 R" % (size, main["root"])
    if main["info"] and main["info"] in objects:
        trailer += b" /Info %d 0 R" % main["info"]
    trailer += b" >>"
    out += b"trailer\n" + trailer + b"\nstartxref\n%d\n%%%%EOF\n" % xref
    return bytes(out)


# ---------------------------------------------------------------------------
# Page preview images: generated once, cached on disk in the config folder
# (never in the day folder), served as binary JPEG via GET /img so the
# WebView handles decode/caching/parallelism natively.
# ---------------------------------------------------------------------------
_PREVIEW_SEM = threading.BoundedSemaphore(8)  # cap concurrent PIL decodes
_THUMB_W = 480  # small card thumbnail; full res only in lightbox/PDF
_MEM_CACHE = {}
_MEM_LOCK = threading.Lock()

def _preview_cache_dir():
    d = os.path.join(_config_dir(), "preview-cache")
    os.makedirs(d, exist_ok=True)
    return d

def make_preview(full, width, edit=None):
    """JPEG bytes for `full` scaled to <=width px. Disk-cached by
    path+mtime+size+width; uses JPEG draft mode so huge newspaper scans
    decode at reduced size instead of full resolution."""
    width = max(80, min(1600, int(width or 1200)))
    st = os.stat(full)
    edit = normalize_edit(edit)
    ekey = json.dumps(edit, sort_keys=True) if edit else ""
    key = hashlib.sha1(f"{os.path.realpath(full)}|{st.st_mtime_ns}|{st.st_size}|{width}|{ekey}".encode()).hexdigest()
    cache = os.path.join(_preview_cache_dir(), key + ".jpg")
    with _MEM_LOCK:
        hit = _MEM_CACHE.get(key)
    if hit is not None:
        return hit, key
    try:
        with open(cache, "rb") as f:
            data = f.read()
        _mem_put(key, data)
        return data, key
    except OSError:
        pass
    with _PREVIEW_SEM:
        # Another thread may have generated it while we waited.
        try:
            with open(cache, "rb") as f:
                return f.read(), key
        except OSError:
            pass
        from PIL import Image, ImageOps
        with Image.open(full) as im:
            if not edit:
                try:
                    im.draft("RGB", (width, width * 4))  # fast partial decode
                except Exception:
                    pass
            im = ImageOps.exif_transpose(im)
            if im.mode != "RGB":
                im = im.convert("RGB")
            if edit:
                im = apply_edit(im, edit)
            if im.width > width:
                im = im.resize((width, max(1, round(im.height * width / im.width))),
                               Image.Resampling.BILINEAR)
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=70)  # no optimize: much faster
            data = buf.getvalue()
        try:
            tmp = cache + f".{threading.get_ident()}.tmp"
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, cache)
            _prune_preview_cache()
        except OSError:
            pass
        _mem_put(key, data)
        return data, key

def _mem_put(key, data):
    with _MEM_LOCK:
        if len(_MEM_CACHE) > 300:
            _MEM_CACHE.clear()
        _MEM_CACHE[key] = data

def prewarm_thumbs(files):
    """Background-generate small thumbnails so cards appear instantly."""
    def job():
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
            list(ex.map(lambda f: _safe_preview(f), files))
    threading.Thread(target=job, daemon=True, name="ThumbPrewarm").start()

def _safe_preview(f):
    try:
        make_preview(f, _THUMB_W)
    except Exception:
        pass

_prune_counter = [0]
def _prune_preview_cache(limit=3000):
    """Keep the preview cache bounded (checked occasionally, cheap)."""
    _prune_counter[0] += 1
    if _prune_counter[0] % 50:
        return
    try:
        d = _preview_cache_dir()
        files = sorted((os.path.join(d, f) for f in os.listdir(d) if f.endswith(".jpg")),
                       key=lambda f: os.path.getmtime(f))
        for f in files[:-limit] if len(files) > limit else []:
            try: os.remove(f)
            except OSError: pass
    except OSError:
        pass

# ---------------------------------------------------------------------------
# Automatic self-update (installed EXE only).
# On startup the app fetches the repo-root VERSION file; if it is newer than
# APP_VERSION, the new PDFMaker.exe is downloaded from the fixed GitHub
# Release URL and verified. Primary install path (v1.2.8+) is a
# rename-swap while running: Windows allows renaming a running EXE, so
# PDFMaker.exe -> PDFMaker_old.exe, PDFMaker_new.exe -> PDFMaker.exe,
# then the NEW exe is launched directly by this process and only then
# does the old app exit. No detached script has to survive our exit or
# relaunch us from beyond the grave (that PowerShell relaunch proved
# unreliable on the user's PC). The PowerShell updater remains only as
# a fallback when the exe folder is not writable / rename fails.
# Dev/non-frozen runs only report — they never replace
# anything. URLs are hardcoded to the one repo; HTTPS only.
# ---------------------------------------------------------------------------
def parse_version(text):
    """'1.2.5' -> (1, 2, 5); anything else -> None."""
    m = re.fullmatch(r"\s*v?(\d+)\.(\d+)\.(\d+)\s*", str(text or ""))
    return tuple(int(g) for g in m.groups()) if m else None


def is_newer(remote, current=APP_VERSION):
    r, c = parse_version(remote), parse_version(current)
    return bool(r and c and r > c)


def _is_frozen():
    return bool(getattr(sys, "frozen", False))


def _fetch_remote_version():
    """Latest released version string from GitHub, or None (offline etc.)."""
    url = UPDATE_VERSION_URL + "?t=" + str(int(time.time()))  # cache-bust
    req = urllib.request.Request(url, headers={"User-Agent": "PDFMaker/" + APP_VERSION})
    with urllib.request.urlopen(req, timeout=8) as resp:
        return resp.read(64).decode("utf-8", "replace").strip()


def _download_exe(dest, progress_cb=None):
    """Stream the release EXE to dest; verify size + MZ header. Raises on
    any problem and leaves no partial file behind. progress_cb(pct) is
    called with real streamed bytes/total (0-100) for the update UI."""
    url = UPDATE_EXE_URL + "?t=" + str(int(time.time()))
    req = urllib.request.Request(url, headers={"User-Agent": "PDFMaker/" + APP_VERSION})
    part = dest + ".part"
    total = 0
    try:
        with urllib.request.urlopen(req, timeout=60) as resp, open(part, "wb") as f:
            expected = resp.headers.get("Content-Length")
            expected_n = int(expected) if str(expected or "").isdigit() else 0
            last_pct = -1
            while True:
                chunk = resp.read(1024 * 256)
                if not chunk:
                    break
                f.write(chunk)
                total += len(chunk)
                if progress_cb and expected_n:
                    pct = min(100, total * 100 // expected_n)
                    if pct != last_pct:
                        last_pct = pct
                        progress_cb(pct)
        if expected and str(total) != str(expected).strip():
            raise IOError(f"download incomplete ({total} of {expected} bytes)")
        if total < 5 * 1024 * 1024:
            raise IOError(f"downloaded file too small ({total} bytes)")
        with open(part, "rb") as f:
            if f.read(2) != b"MZ":
                raise IOError("downloaded file is not a Windows executable")
        os.replace(part, dest)
        return total
    except Exception:
        try:
            os.remove(part)
        except OSError:
            pass
        raise


def _bat_set(name, value):
    return f'set "{name}={str(value).replace("%", "%%")}"'


def _parent_pid():
    """Parent process id. In a PyInstaller one-file build the visible app
    is a child of the bootloader process, and the bootloader keeps the
    EXE file locked until it exits too — the updater must wait for BOTH
    pids (waiting only for the app child was why the swap/relaunch raced
    and the updated app sometimes never reopened)."""
    try:
        ppid = os.getppid()
        if ppid and ppid != os.getpid():
            return int(ppid)
    except Exception:
        pass
    if sys.platform.startswith("win"):
        try:
            import ctypes
            from ctypes import wintypes

            class PROCESSENTRY32W(ctypes.Structure):
                _fields_ = [("dwSize", wintypes.DWORD),
                            ("cntUsage", wintypes.DWORD),
                            ("th32ProcessID", wintypes.DWORD),
                            ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
                            ("th32ModuleID", wintypes.DWORD),
                            ("cntThreads", wintypes.DWORD),
                            ("th32ParentProcessID", wintypes.DWORD),
                            ("pcPriClassBase", ctypes.c_long),
                            ("dwFlags", wintypes.DWORD),
                            ("szExeFile", wintypes.WCHAR * 260)]

            k32 = ctypes.windll.kernel32
            snap = k32.CreateToolhelp32Snapshot(0x00000002, 0)  # TH32CS_SNAPPROCESS
            if snap and snap != -1:
                try:
                    entry = PROCESSENTRY32W()
                    entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
                    me = os.getpid()
                    ok = k32.Process32FirstW(snap, ctypes.byref(entry))
                    while ok:
                        if entry.th32ProcessID == me:
                            return int(entry.th32ParentProcessID) or None
                        ok = k32.Process32NextW(snap, ctypes.byref(entry))
                finally:
                    k32.CloseHandle(snap)
        except Exception:
            pass
    return None


def _updater_pids():
    pids = [os.getpid()]
    ppid = _parent_pid()
    if ppid and ppid not in pids:
        pids.append(ppid)
    return pids


def update_log_path():
    return os.path.join(tempfile.gettempdir(), "pdfmaker-update.log")


def _update_log(message):
    """Append one timestamped line to %TEMP%\\pdfmaker-update.log.
    Every updater step logs here so a failure is diagnosable from the
    log alone (Settings -> Open update log)."""
    try:
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        with open(update_log_path(), "a", encoding="utf-8") as f:
            f.write(f"{stamp} {message}\n")
    except Exception:
        pass


def _update_paths(target_exe):
    """(folder, new_exe, old_exe) beside the running EXE. For the normal
    PDFMaker.exe these are PDFMaker_new.exe / PDFMaker_old.exe."""
    target_exe = os.path.abspath(target_exe)
    folder = os.path.dirname(target_exe)
    stem, ext = os.path.splitext(os.path.basename(target_exe))
    return (folder,
            os.path.join(folder, stem + "_new" + ext),
            os.path.join(folder, stem + "_old" + ext))


def _folder_writable(folder):
    """True if we can create files in the EXE folder (rename-swap needs
    the download to land beside the running EXE)."""
    try:
        fd, probe = tempfile.mkstemp(prefix=".pdfmaker-write-test-",
                                     dir=folder)
        os.close(fd)
        os.remove(probe)
        return True
    except Exception as e:
        _update_log(f"exe folder not writable ({folder}): {e}")
        return False


def _verify_exe_file(path):
    size = os.path.getsize(path)
    if size < 5 * 1024 * 1024:
        raise IOError(f"downloaded file too small ({size} bytes)")
    with open(path, "rb") as f:
        if f.read(2) != b"MZ":
            raise IOError("downloaded file is not a Windows executable")
    return size


def cleanup_old_exe(target_exe=None, attempts=1, delay=1.0):
    """Delete leftover PDFMaker_old*.exe from a rename-swap update.
    The new instance runs this on startup; the old instance may still
    be exiting, so callers can retry in a background thread. Returns
    the list of paths removed."""
    removed = []
    try:
        target = os.path.abspath(target_exe or sys.executable)
        folder, _new, old = _update_paths(target)
        stem, ext = os.path.splitext(os.path.basename(target))
        for _ in range(max(1, attempts)):
            try:
                names = os.listdir(folder)
            except OSError:
                break
            leftovers = [os.path.join(folder, n) for n in names
                         if n.lower().startswith((stem + "_old").lower())
                         and n.lower().endswith(ext.lower())]
            if not leftovers:
                break
            for path in leftovers:
                try:
                    os.remove(path)
                    removed.append(path)
                    _update_log(f"cleaned up old exe: {path}")
                except OSError:
                    pass  # old instance still exiting; retry
            if all(not os.path.exists(p) for p in leftovers):
                break
            if _ == max(1, attempts) - 1:
                for path in leftovers:
                    if os.path.exists(path) and _delete_on_reboot(path):
                        _update_log(f"old exe locked; delete on reboot: {path}")
            if delay:
                time.sleep(delay)
    except Exception as e:
        _update_log(f"cleanup_old_exe failed: {e}")
    return removed


def _delete_on_reboot(path):
    """Windows: schedule a locked file for deletion at next reboot so
    PDFMaker_old*.exe never lingers forever in Downloads."""
    if not sys.platform.startswith("win"):
        return False
    try:
        import ctypes
        MOVEFILE_DELAY_UNTIL_REBOOT = 0x4
        return bool(ctypes.windll.kernel32.MoveFileExW(
            str(path), None, MOVEFILE_DELAY_UNTIL_REBOOT))
    except Exception:
        return False


def cleanup_stale_mei(max_age_days=1):
    """Remove orphaned PyInstaller _MEI* temp dirs from crashed/forced
    exits. Only dirs older than a day, never our own _MEIPASS."""
    try:
        import shutil
        own = os.path.abspath(getattr(sys, "_MEIPASS", "") or "")
        tmp = tempfile.gettempdir()
        cutoff = time.time() - max_age_days * 86400
        for name in os.listdir(tmp):
            if not name.startswith("_MEI"):
                continue
            path = os.path.join(tmp, name)
            if os.path.abspath(path) == own or not os.path.isdir(path):
                continue
            try:
                if os.path.getmtime(path) < cutoff:
                    shutil.rmtree(path, ignore_errors=True)
            except OSError:
                pass
    except Exception:
        pass


def _rename_swap_update(target_exe, new_exe, args=(), popen=None,
                        confirm_secs=2.0):
    """Install by renaming while running, then launch the new EXE from
    THIS process (no detached updater). Windows allows renaming a
    running executable, so:

        PDFMaker.exe     -> PDFMaker_old.exe   (we keep running from it)
        PDFMaker_new.exe -> PDFMaker.exe       (the downloaded update)
        launch PDFMaker.exe, confirm it stays alive, then caller exits

    On any failure everything is renamed back and the downloaded file
    is preserved at new_exe so the caller can fall back to the
    PowerShell updater. Returns the new process object."""
    popen = popen or subprocess.Popen
    target_exe = os.path.abspath(target_exe)
    new_exe = os.path.abspath(new_exe)
    folder, _expected_new, old_exe = _update_paths(target_exe)
    _update_log(f"rename-swap start: target={target_exe} new={new_exe}")
    _verify_exe_file(new_exe)
    # Clear a leftover _old from a previous update; if it is still
    # locked, park this swap under a unique _old name instead.
    if os.path.exists(old_exe):
        try:
            os.remove(old_exe)
            _update_log(f"removed leftover old exe: {old_exe}")
        except OSError:
            stem, ext = os.path.splitext(os.path.basename(target_exe))
            old_exe = os.path.join(
                folder, f"{stem}_old_{int(time.time())}{ext}")
            _update_log(f"leftover old exe locked; using {old_exe}")
    os.rename(target_exe, old_exe)  # allowed while running on Windows
    _update_log(f"renamed running exe -> {old_exe}")
    try:
        os.rename(new_exe, target_exe)
    except Exception as e:
        _update_log(f"rename new->target failed ({e}); rolling back")
        os.rename(old_exe, target_exe)
        raise
    _update_log(f"renamed new exe -> {target_exe}; launching it")
    flags = 0
    if sys.platform.startswith("win"):
        flags = (getattr(subprocess, "DETACHED_PROCESS", 0)
                 | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                 | getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        proc = popen([target_exe] + list(args), cwd=folder,
                     creationflags=flags, close_fds=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL)
    except Exception as e:
        _update_log(f"launch of new exe failed ({e}); rolling back")
        _rollback_rename_swap(target_exe, new_exe, old_exe)
        raise
    # Confirm the new instance actually started (still alive after a
    # short grace period) BEFORE the old app exits.
    deadline = time.time() + max(0.0, confirm_secs)
    while time.time() < deadline:
        if proc.poll() is not None:
            break
        time.sleep(0.2)
    if proc.poll() is not None:
        _update_log(f"new exe exited immediately (code {proc.poll()}); "
                    "rolling back")
        _rollback_rename_swap(target_exe, new_exe, old_exe)
        raise IOError("updated app exited immediately after launch")
    _update_log(f"new exe running (pid {proc.pid}); old app will exit")
    return proc


def _rollback_rename_swap(target_exe, new_exe, old_exe):
    """Undo a rename-swap: new file back to PDFMaker_new.exe (kept for
    the PowerShell fallback), old running exe back to PDFMaker.exe."""
    for _ in range(25):  # new file may be briefly locked
        try:
            if os.path.exists(target_exe):
                os.rename(target_exe, new_exe)
            break
        except OSError:
            time.sleep(0.2)
    if not os.path.exists(target_exe) and os.path.exists(old_exe):
        os.rename(old_exe, target_exe)
    _update_log("rename-swap rolled back; old version restored")


def _ps_quote(value):
    """Single-quote a string for PowerShell ('' escapes a quote)."""
    return "'" + str(value).replace("'", "''") + "'"


def make_updater_powershell(pids, target_exe, new_exe, args=(), log_path=None):
    """PowerShell updater: wait for app+bootloader pids AND for the EXE
    file to unlock, swap with backup, relaunch with the correct working
    directory, verify the new process stays alive (retry 3x), roll back
    to the backup if the new build will not start, and log everything
    to %TEMP%\\pdfmaker-update.log. Paths are absolute + quoted, so
    spaces in the install folder are fine."""
    log_path = log_path or update_log_path()
    pid_list = ",".join(str(int(x)) for x in pids if int(x) > 0) or "0"
    arg_list = ",".join(_ps_quote(a) for a in args)
    lines = [
        "$ErrorActionPreference = 'Continue'",
        f"$Pids = @({pid_list})",
        f"$Target = {_ps_quote(target_exe)}",
        f"$New = {_ps_quote(new_exe)}",
        f"$Log = {_ps_quote(log_path)}",
        "$Bak = $Target + '.bak'",
        "$WorkDir = Split-Path -Parent $Target",
        f"$AppArgs = @({arg_list})",
        "function Log($m) { try { Add-Content -LiteralPath $Log -Value ((Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + ' ' + $m) } catch {} }",
        "Log ('updater started; waiting for pids ' + ($Pids -join ','))",
        "# 1) Wait for the app AND the PyInstaller bootloader to exit.",
        "$deadline = (Get-Date).AddSeconds(120)",
        "while ((Get-Date) -lt $deadline) {",
        " $alive = @($Pids | Where-Object { Get-Process -Id $_ -ErrorAction SilentlyContinue })",
        " if ($alive.Count -eq 0) { break }",
        " Start-Sleep -Milliseconds 400",
        "}",
        "Log 'old process(es) exited (or wait timed out)'",
        "# 2) Wait until the EXE file itself is unlocked (retry-open).",
        "function Test-Unlocked($path) {",
        " if (-not (Test-Path -LiteralPath $path)) { return $true }",
        " try { $fs = [IO.File]::Open($path, 'Open', 'ReadWrite', 'None'); $fs.Close(); return $true }",
        " catch { return $false }",
        "}",
        "$deadline = (Get-Date).AddSeconds(120)",
        "while (-not (Test-Unlocked $Target) -and (Get-Date) -lt $deadline) { Start-Sleep -Milliseconds 400 }",
        "Log ('target unlocked: ' + (Test-Unlocked $Target))",
        "# 3) Swap with backup, retrying the moves while locks clear.",
        "$swapped = $false",
        "for ($i = 0; $i -lt 60 -and -not $swapped; $i++) {",
        " try {",
        " if (Test-Path -LiteralPath $Bak) { Remove-Item -LiteralPath $Bak -Force -ErrorAction Stop }",
        " Move-Item -LiteralPath $Target -Destination $Bak -Force -ErrorAction Stop",
        " try {",
        " Move-Item -LiteralPath $New -Destination $Target -Force -ErrorAction Stop",
        " $swapped = $true",
        " } catch {",
        " Log ('move new failed: ' + $_.Exception.Message)",
        " Move-Item -LiteralPath $Bak -Destination $Target -Force -ErrorAction SilentlyContinue",
        " Start-Sleep -Milliseconds 500",
        " }",
        " } catch { Log ('swap attempt failed: ' + $_.Exception.Message); Start-Sleep -Milliseconds 500 }",
        "}",
        "Log ('swapped: ' + $swapped)",
        "# 4) Relaunch + verify the process stays alive; retry up to 3 times.",
        "function Start-App {",
        " for ($try = 1; $try -le 3; $try++) {",
        " try {",
        " if ($AppArgs.Count -gt 0) { $proc = Start-Process -FilePath $Target -ArgumentList $AppArgs -WorkingDirectory $WorkDir -PassThru }",
        " else { $proc = Start-Process -FilePath $Target -WorkingDirectory $WorkDir -PassThru }",
        " Start-Sleep -Seconds 4",
        " if ($proc -and -not $proc.HasExited) { Log ('relaunched ok, pid ' + $proc.Id + ' (try ' + $try + ')'); return $true }",
        " Log ('relaunch try ' + $try + ' exited immediately')",
        " } catch { Log ('relaunch try ' + $try + ' failed: ' + $_.Exception.Message) }",
        " Start-Sleep -Seconds 2",
        " }",
        " return $false",
        "}",
        "$started = $false",
        "if ($swapped) { $started = Start-App }",
        "if ($swapped -and -not $started -and (Test-Path -LiteralPath $Bak)) {",
        " Log 'new build would not start - rolling back to backup'",
        " try {",
        " Remove-Item -LiteralPath $Target -Force -ErrorAction SilentlyContinue",
        " Move-Item -LiteralPath $Bak -Destination $Target -Force -ErrorAction Stop",
        " $started = Start-App",
        " } catch { Log ('rollback failed: ' + $_.Exception.Message) }",
        "}",
        "if (-not $swapped) { $started = Start-App }  # at least reopen the old app",
        "if ($started -and (Test-Path -LiteralPath $Bak)) { Remove-Item -LiteralPath $Bak -Force -ErrorAction SilentlyContinue }",
        "if (Test-Path -LiteralPath $New) { Remove-Item -LiteralPath $New -Force -ErrorAction SilentlyContinue }",
        "Log ('updater finished; app running: ' + $started)",
    ]
    return "\r\n".join(lines) + "\r\n"


def make_updater_script(pid, target_exe, new_exe, args=()):
    """Batch fallback (only if PowerShell cannot start): wait for the
    pid, retry the swap until the EXE unlocks, relaunch from its own
    folder, log to %TEMP%\\pdfmaker-update.log."""
    if isinstance(pid, (list, tuple)):
        pids = [int(x) for x in pid]
    else:
        pids = [int(pid)]
    arg_str = "".join(' "' + str(a).replace('"', "") + '"' for a in args)
    lines = ["@echo off", "setlocal",
             _bat_set("TARGET", target_exe), _bat_set("NEW", new_exe),
             _bat_set("LOG", update_log_path()),
             'set "BAK=%TARGET%.bak"',
             'echo %DATE% %TIME% batch updater started >> "%LOG%"']
    for i, one in enumerate(pids):
        lines += [f"set /a tries{i}=0", f":wait{i}",
                  f'tasklist /FI "PID eq {one}" 2>NUL | findstr /R /C:" {one} " >NUL',
                  f"if errorlevel 1 goto done{i}",
                  f"set /a tries{i}+=1",
                  f"if %tries{i}% GEQ 300 goto done{i}",
                  "ping -n 2 127.0.0.1 >NUL", f"goto wait{i}", f":done{i}"]
    lines += [
        "set /a swap=0", ":swap",
        'move /Y "%TARGET%" "%BAK%" >NUL 2>&1',
        "if errorlevel 1 goto swapwait",
        'move /Y "%NEW%" "%TARGET%" >NUL 2>&1',
        "if not errorlevel 1 goto launch",
        'move /Y "%BAK%" "%TARGET%" >NUL 2>&1',
        ":swapwait",
        "set /a swap+=1",
        "if %swap% GEQ 120 goto launch",
        "ping -n 2 127.0.0.1 >NUL",
        "goto swap",
        ":launch",
        'for %%I in ("%TARGET%") do set "WORKDIR=%%~dpI"',
        'start "PDF Maker" /D "%WORKDIR%" "%TARGET%"' + arg_str,
        'echo %DATE% %TIME% relaunched >> "%LOG%"',
        'del "%NEW%" >NUL 2>&1',
        '(goto) 2>nul & del "%~f0"',
    ]
    return "\r\n".join(lines) + "\r\n"


def _launch_updater(target_exe, new_exe):
    """Start the detached updater (PowerShell preferred). It waits for
    this app + bootloader to exit, so the window stays open and visible
    until the final swap moment. Detached + new process group + no
    console, so closing the app cannot kill it and no window flashes."""
    flags = 0
    if sys.platform.startswith("win"):
        flags = (getattr(subprocess, "DETACHED_PROCESS", 0)
                 | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                 | getattr(subprocess, "CREATE_NO_WINDOW", 0))
    pids = _updater_pids()
    script = os.path.join(tempfile.gettempdir(), "pdfmaker-updater.ps1")
    with open(script, "w", encoding="utf-8", newline="") as f:
        f.write(make_updater_powershell(pids, target_exe, new_exe, sys.argv[1:]))
    try:
        subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-NonInteractive",
             "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden",
             "-File", script],
            creationflags=flags, close_fds=True,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, cwd=tempfile.gettempdir())
        return script
    except Exception:
        bat = os.path.join(tempfile.gettempdir(), "pdfmaker-updater.bat")
        with open(bat, "w", encoding="ascii", errors="replace", newline="") as f:
            f.write(make_updater_script(pids, target_exe, new_exe, sys.argv[1:]))
        subprocess.Popen(["cmd", "/c", bat], creationflags=flags,
                         close_fds=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         cwd=tempfile.gettempdir())
        return bat

class Tool:
    """All PDF Maker operations. The HTTP layer maps POST /api/pdf_<name>
    to api_<name>(args_dict) and returns the dict as JSON."""

    def __init__(self, engine=None):
        self.engine = engine
        self.running = False
        self.lock = threading.Lock()
        self.events = []          # progress events, polled by the UI
        self._events_lock = threading.Lock()
        self._update_lock = threading.Lock()
        self._update_busy = False
        self._update_last_check = 0.0
        self.update = {"status": "idle", "current": APP_VERSION, "latest": "",
                       "message": "", "frozen": _is_frozen(), "retry_after": 0,
                       "percent": 0, "log": update_log_path(),
                       "notice": self._pending_update_notice()}

    # ---- automatic self-update ----
    def _set_update(self, **kw):
        with self._update_lock:
            self.update.update(kw)
            return dict(self.update)

    def _pending_update_notice(self):
        """First launch after an update: 'Updated to vX' if the swap
        worked, or a clear failure notice (with the log path) if this
        is still the old version — e.g. antivirus blocked the relaunch
        and the user reopened the old EXE by hand."""
        try:
            pending = str((load_config().get("update_state") or {})
                          .get("pending_notice") or "")
        except Exception:
            pending = ""
        if not pending or not parse_version(pending):
            return None
        if pending == APP_VERSION:
            return {"kind": "updated",
                    "message": f" Updated to v{APP_VERSION} — "
                               "restart complete."}
        if is_newer(pending):
            return {"kind": "failed",
                    "message": f"Update to v{pending} did not finish — "
                               f"still on v{APP_VERSION}. Log: "
                               f"{update_log_path()}"}
        return None

    def _clear_pending_notice(self):
        try:
            cfg = load_config()
            st = dict(cfg.get("update_state") or {})
            if st.pop("pending_notice", None) is not None:
                cfg["update_state"] = st
                save_config(cfg)
        except Exception:
            pass

    def api_update_status(self, a):
        with self._update_lock:
            snap = dict(self.update)
            had_notice = bool(snap.get("notice"))
            if had_notice:
                self.update["notice"] = None  # deliver exactly once
        if had_notice:
            self._clear_pending_notice()
        return {"ok": True, "update": snap}

    def api_update_log_open(self, a):
        """Open the update log in %TEMP% (Settings button) so the user
        can read/share exactly what the updater did."""
        path = update_log_path()
        try:
            if not os.path.exists(path):
                _update_log("log created from Settings (no update run yet)")
            if sys.platform.startswith("win"):
                os.startfile(path)  # fixed temp log path only
            elif sys.platform == "darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
            return {"ok": True, "log": path}
        except Exception as e:
            return {"ok": False, "log": path,
                    "error": f"Could not open update log: {e}"}

    def api_update_check(self, a):
        return {"ok": True, "status": "idle", "current": APP_VERSION, "latest": "", "message": "Updates come with NAB.", "embedded": True}

    def start_update_check(self, manual=False, dirty=False, building=False):
        return None

    def _recent_attempt(self, version):
        """True if this version was already attempted <20 min ago. Guards
        the race where VERSION is pushed but Actions is still building:
        the downloaded EXE may still be the old one, and without this the
        app would replace + relaunch in a loop."""
        st = load_config().get("update_state") or {}
        return (st.get("version") == version
                and time.time() - float(st.get("time") or 0) < UPDATE_RETRY_DEFER_SECS)

    def _record_attempt(self, version):
        cfg = load_config()
        st = dict(cfg.get("update_state") or {})
        st.update({"version": version, "time": time.time(),
                   "pending_notice": version})
        cfg["update_state"] = st
        save_config(cfg)

    def _update_worker(self, manual, dirty, building):
        try:
            self._set_update(status="checking", message="Checking for updates…",
                             frozen=_is_frozen(), retry_after=0)
            try:
                remote = _fetch_remote_version()
            except Exception as e:
                self._set_update(status="error",
                                 message=f"Update check failed (offline?): {e}")
                return
            if not parse_version(remote):
                self._set_update(status="error",
                                 message="Update check failed: bad version data.")
                return
            if not is_newer(remote):
                self._set_update(status="up_to_date", latest=remote,
                                 message=f"You're on the latest version (v{APP_VERSION}).")
                return
            # A newer version exists.
            if not _is_frozen():
                self._set_update(status="dev_available", latest=remote,
                                 message=f"v{remote} is available (dev mode — not auto-installing).")
                return
            if dirty or building:
                self._set_update(status="deferred_dirty", latest=remote,
                                 message=f"Update v{remote} ready — it will install "
                                         "after you Save PDF (your reorder is safe).")
                return
            if not manual and self._recent_attempt(remote):
                retry = time.time() + UPDATE_RETRY_DEFER_SECS
                self._set_update(status="deferred_building", latest=remote,
                                 retry_after=retry,
                                 message=f"Update v{remote} is still building — "
                                         "will retry automatically.")
                return
            target = os.path.abspath(sys.executable)
            folder, new_exe, _old = _update_paths(target)
            # Primary path: download beside the running EXE as
            # PDFMaker_new.exe so the rename-swap can install it while
            # we keep running. Only if that folder is not writable do
            # we download to %TEMP% and use the old PowerShell updater.
            rename_swap = _folder_writable(folder)
            dest = new_exe if rename_swap else os.path.join(
                tempfile.gettempdir(), f"PDFMaker-update-{remote}.exe")
            _update_log(f"update v{APP_VERSION} -> v{remote} "
                        f"(manual={manual}, rename_swap={rename_swap}, "
                        f"dest={dest})")
            self._set_update(status="downloading", latest=remote, percent=0,
                             message=f"Update found — downloading v{remote}…")
            try:
                _download_exe(dest, progress_cb=lambda pct: self._set_update(
                    status="downloading", latest=remote, percent=pct,
                    message=f"Downloading v{remote}… {pct}%"))
            except Exception as e:
                _update_log(f"download failed: {e}")
                self._set_update(status="error", latest=remote,
                                 message=f"Update download failed, keeping v{APP_VERSION}: {e}")
                return
            self._record_attempt(remote)
            self._set_update(status="installing", latest=remote, percent=100,
                             message=f"Installing v{remote} — restarting…")
            if rename_swap:
                try:
                    # Swap names while running, launch the NEW exe from
                    # this process, confirm it is alive — only then
                    # does this old instance exit. The new window is
                    # already open behind the Restarting modal.
                    _rename_swap_update(target, dest, sys.argv[1:])
                except Exception as e:
                    _update_log(f"rename-swap failed ({e}); "
                                "falling back to PowerShell updater")
                    rename_swap = False
                else:
                    self._set_update(
                        status="installing", latest=remote, percent=100,
                        message=f"Restarting into v{remote}…")
                    threading.Timer(
                        1.5, globals().get("_shutdown", lambda: None)).start()
                    return
            # Fallback: detached PowerShell updater waits for exit,
            # swaps, relaunches. Kept only for unwritable exe folders
            # or a failed rename-swap (download preserved at dest).
            try:
                _launch_updater(target, dest)
            except Exception as e:
                _update_log(f"fallback updater failed to start: {e}")
                self._set_update(status="error", latest=remote,
                                 message=f"Update could not start, keeping v{APP_VERSION}: {e} "
                                         f"Log: {update_log_path()}")
                return
            threading.Timer(3.0, globals().get("_shutdown", lambda: None)).start()
        finally:
            with self._update_lock:
                self._update_busy = False

    def _emit(self, **kw):
        with self._events_lock:
            self.events.append({"tool": "pdf", **kw})
            del self.events[:-500]  # keep the log bounded

    def api_progress(self, a):
        since = max(0, int(a.get("since") or 0))
        with self._events_lock:
            total = len(self.events)
            evs = self.events[since:] if since <= total else []
        return {"ok": True, "events": evs, "next": total, "running": self.running}

    def api_browse(self, a):
        """Native folder-picker. In the desktop window this uses pywebview's
        own dialog (tkinter is unreliable/absent in the PyInstaller
        --windowed build, which is why Browse appeared dead). tkinter is a
        lazy-import fallback for browser mode only. Returns {ok, path},
        {ok: True, path: ""} when cancelled, or {ok: False, error}."""
        initial = (a.get("initial") or "").strip().strip('"')
        if not os.path.isdir(initial):
            initial = load_config().get("base_root") or _default_base_root()
        # 1) pywebview native dialog (the normal EXE path)
        win = globals().get("_WINDOW")
        if win is not None:
            try:
                import webview
                folder_dialog = getattr(webview, "FOLDER_DIALOG", None)
                if folder_dialog is None:  # newer pywebview
                    folder_dialog = webview.FileDialog.FOLDER
                chosen = win.create_file_dialog(folder_dialog, directory=initial)
                if not chosen:
                    return {"ok": True, "path": ""}
                if isinstance(chosen, (list, tuple)):
                    chosen = chosen[0] if chosen else ""
                return {"ok": True, "path": str(chosen)}
            except Exception as e:
                logging.exception("pdfmaker.api_browse pywebview")
                return {"ok": False, "error": f"Folder dialog failed: {e} — paste the path instead."}
        # 2) tkinter fallback (browser mode; never imported at top level)
        if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
            return {"ok": False, "error": "Folder dialog unavailable (no display) — paste the path instead."}
        try:
            import tkinter as tk
            from tkinter import filedialog
        except Exception:
            return {"ok": False, "error": "Folder dialog unavailable — paste the path instead."}
        root = None
        try:
            root = tk.Tk()
            root.withdraw()
            try:
                root.attributes("-topmost", True)
            except Exception:
                pass
            chosen = filedialog.askdirectory(
                title="Choose folder", initialdir=initial, parent=root)
            return {"ok": True, "path": chosen or ""}
        except Exception as e:
            return {"ok": False, "error": f"Folder dialog failed: {e} — paste the path instead."}
        finally:
            if root is not None:
                try:
                    root.destroy()
                except Exception:
                    pass

    def _day_path(self, base, d):
        return _resolve_day_path(base, d) or _canonical_day_path(base, d)

    def api_days(self, a):
        """Day folders that exist in the archive, newest first (last ~45).
        Layout-flexible: YYYY/MonthName, YYYY/Mon, YYYY/MM, YYYY/DD and
        base/DD are all recognised (same resolution for chips + today)."""
        out, seen = [], set()
        base = _effective_base_root(load_config().get("base_root") or _default_base_root())
        today = _dt.date.today()
        for i in range(0, 45):
            d = today - _dt.timedelta(days=i)
            p = _resolve_day_path(base, d)
            if p and p not in seen:
                out.append({"path": p, "label": d.strftime("%a %d %b %Y"), "date": d.isoformat(), "pdf": os.path.isdir(os.path.join(p, "OutputPDF"))})
                seen.add(p)
        today_found = _resolve_day_path(base, today)
        today_path = today_found or _canonical_day_path(base, today)
        return {"ok": True, "days": out, "today": today_path,
                "today_exists": bool(today_found), "base": base,
                "today_checked": _day_candidates(base, today)}

    def api_create_today(self, a):
        """Create today's day folder (YYYY/MonthName/DD-MM-YYYY) under the
        archive root and return it, so the empty state is one click."""
        base = _effective_base_root(load_config().get("base_root") or _default_base_root())
        today = _dt.date.today()
        found = _resolve_day_path(base, today)
        if found:
            return {"ok": True, "path": found, "base": base, "created": False}
        path = _canonical_day_path(base, today)
        try:
            os.makedirs(path, exist_ok=True)
        except OSError as e:
            return {"ok": False, "error": f"Could not create {path}: {e}"}
        return {"ok": True, "path": path, "base": base, "created": True}

    def api_plan(self, a):
        """Every PDF for this day, pages in the built-in default
        (newspaper) order. Duplicate output names (combined groups built
        per category) are merged. No saved order is ever applied."""
        p = (a.get("path") or "").strip().strip('"')
        if not os.path.isdir(p):
            return {"ok": False, "error": "That folder doesn't exist."}
        try:
            tasks = build_tasks(p, load_config(), create_out=False)
        except Exception as e:
            return {"ok": False, "error": str(e)}
        pdfs, by_name = [], {}
        for files, out, _c, _s, _q in tasks:
            name = os.path.basename(out)
            entry = by_name.get(name)
            if entry is None:
                entry = {"name": name, "images": []}
                by_name[name] = entry
                pdfs.append(entry)
            seen = {i["rel"].lower() for i in entry["images"]}
            for f in files:
                rel = _rel(p, f)
                if rel.lower() in seen:
                    continue
                seen.add(rel.lower())
                entry["images"].append({
                    "rel": rel,
                    "file": os.path.basename(f),
                    "source": os.path.dirname(rel).replace("/", " / "),
                    "size": os.path.getsize(f) if os.path.isfile(f) else 0,
                })
        try:
            uniq = []
            seen_all = set()
            for files, _o, _c, _s2, _q in tasks:
                for f in files:
                    if f.lower() not in seen_all:
                        seen_all.add(f.lower()); uniq.append(f)
            prewarm_thumbs(uniq)
        except Exception:
            pass
        return {"ok": True, "pdfs": pdfs}

    def api_thumb(self, a):
        """JPEG preview (data URI) for one image — kept for compatibility;
        the UI now loads pages via GET /img (binary, cached)."""
        p = (a.get("path") or "").strip().strip('"')
        full = _inside(p, a.get("rel")) if os.path.isdir(p) else None
        if not full or not full.lower().endswith(IMAGE_EXTS) or not os.path.isfile(full):
            return {"ok": False, "error": "Image not found in that folder."}
        try:
            data, _key = make_preview(full, a.get("width") or 320)
            uri = "data:image/jpeg;base64," + base64.b64encode(data).decode("ascii")
            return {"ok": True, "uri": uri}
        except Exception as e:
            return {"ok": False, "error": f"Could not read image: {e}"}

    def api_delete_image(self, a):
        """Move image to app trash (not permanent). Returns token for undo."""
        pth = (a.get("path") or "").strip().strip('"')
        full = _inside(pth, a.get("rel")) if os.path.isdir(pth) else None
        if not full or not os.path.isfile(full):
            return {"ok": False, "error": "Image not found."}
        import shutil, time
        trash = os.path.join(_config_dir(), "trash")
        os.makedirs(trash, exist_ok=True)
        token = f"{int(time.time()*1000)}_{os.path.basename(full)}"
        dest = os.path.join(trash, token)
        try:
            shutil.move(full, dest)
        except OSError as e:
            return {"ok": False, "error": f"Could not delete: {e}"}
        return {"ok": True, "token": token}

    def api_restore_image(self, a):
        pth = (a.get("path") or "").strip().strip('"')
        full = _inside(pth, a.get("rel")) if os.path.isdir(pth) else None
        src = os.path.join(_config_dir(), "trash", os.path.basename(a.get("token") or ""))
        if not full or not os.path.isfile(src):
            return {"ok": False, "error": "Deleted file not found in trash."}
        import shutil
        try:
            os.makedirs(os.path.dirname(full), exist_ok=True)
            shutil.move(src, full)
        except OSError as e:
            return {"ok": False, "error": f"Could not restore: {e}"}
        return {"ok": True}

    def api_build_one(self, a):
        """Build ONE PDF in the exact order on screen: {path, name, order}.
        The order must be exactly the PDF's page set (no missing/extra/
        duplicate pages). Only the finished PDF is saved — never the order."""
        p = (a.get("path") or "").strip().strip('"')
        name = os.path.basename((a.get("name") or "").strip())
        if not os.path.isdir(p):
            return {"ok": False, "error": "That folder doesn't exist."}
        if not name.lower().endswith(".pdf"):
            return {"ok": False, "error": "Bad PDF name."}
        cfg = load_config()
        try:
            tasks = build_tasks(p, cfg, create_out=False)
        except Exception as e:
            return {"ok": False, "error": str(e)}
        # Merge duplicate output names exactly like api_plan does.
        expected, comp, smart, qual = [], True, True, 65
        seen = set()
        for files, out, c, sm, q in tasks:
            if os.path.basename(out) != name:
                continue
            comp, smart, qual = c, sm, q
            for f in files:
                rel = _rel(p, f)
                if rel.lower() not in seen:
                    seen.add(rel.lower())
                    expected.append(rel)
        if not expected:
            return {"ok": False, "error": "That PDF has no pages in this folder any more — reopen the day."}
        order = a.get("order") or []
        if not isinstance(order, list) or len(order) != len(expected):
            return {"ok": False, "error": f"Page list changed ({len(order) if isinstance(order, list) else 0} sent, {len(expected)} expected) — reopen the PDF and try again."}
        by_lower = {r.lower(): r for r in expected}
        files, used = [], set()
        for rel in order:
            clean = by_lower.get(str(rel).replace(chr(92), "/").lower())
            if clean is None or clean.lower() in used:
                return {"ok": False, "error": f"Page list doesn't match this PDF: {rel}"}
            full = _inside(p, clean)
            if not full or not full.lower().endswith(IMAGE_EXTS) or not os.path.isfile(full):
                return {"ok": False, "error": f"Not an image in that folder: {rel}"}
            used.add(clean.lower())
            files.append(full)
        raw_edits = a.get("edits") or {}
        if not isinstance(raw_edits, dict):
            return {"ok": False, "error": "Bad edits."}
        edit_by_rel = {}
        for rel, ed in raw_edits.items():
            clean = by_lower.get(str(rel).replace(chr(92), "/").lower())
            norm = normalize_edit(ed)
            if clean is None or norm is None:
                return {"ok": False, "error": f"Bad edit for page: {rel}"}
            edit_by_rel[clean.lower()] = norm
        edits = [edit_by_rel.get(str(rel).replace(chr(92), "/").lower()) for rel in order]
        with self.lock:
            if self.running:
                return {"ok": False, "error": "A PDF is already building — wait for it to finish."}
            self.running = True
        out_dir = os.path.join(p, "OutputPDF")
        threading.Thread(target=self._build_one,
                         args=(files, out_dir, name, comp, smart, qual, cfg, edits),
                         daemon=True, name="PDFMakerBuild").start()
        return {"ok": True, "pages": len(files)}

    def _build_one(self, files, out_dir, name, comp, smart, qual, cfg, edits=None):
        try:
            self._build_file(files, out_dir, name, comp, smart, qual, cfg, edits)
        finally:
            self.running = False

    def _build_file(self, files, out_dir, name, comp, smart, qual, cfg, edits=None):
        """Build one PDF, emit progress events, return (ok,msg,pages,secs).
        Caller owns self.running."""
        t0 = time.time()
        tmp = os.path.join(out_dir, ".building-" + name)
        try:
            os.makedirs(out_dir, exist_ok=True)
            self._emit(ev="build_begin", pdf=name, total=len(files))
            def prog(n, total):
                self._emit(ev="build_progress", pdf=name, n=n, total=total)
            r = render_pdf((files, tmp, comp, smart, qual), progress_cb=prog,
                           title=os.path.splitext(name)[0], edits=edits)
            good, msg = r[0], r[1]
            pages = r[2] if len(r) > 2 else 0
            if good:
                os.replace(tmp, os.path.join(out_dir, name))  # atomic publish
                msg = f"{name} — {pages} page(s)"
                if len(r) > 3 and r[3] == "warn":
                    msg = r[1].replace(os.path.basename(tmp), name)
            self._emit(ev="build_done", pdf=name, ok=bool(good), pages=pages,
                       total=len(files), secs=round(time.time() - t0, 1),
                       out=out_dir, msg=msg)
            if good and cfg.get("auto_open", True):
                reveal(out_dir)
            return bool(good), msg, pages, round(time.time() - t0, 1)
        except Exception as e:
            logging.exception("build one")
            self._emit(ev="build_done", pdf=name, ok=False, pages=0,
                       total=len(files), out=out_dir, msg=f"Failed: {e}")
            return False, f"Failed: {e}", 0, round(time.time() - t0, 1)
        finally:
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
            except OSError:
                pass

    # ---- duplicate / blur / cut-off detection ----
    def _scan_entries(self, a):
        """Images to scan: one PDF (name) or every PDF in the day.
        Returns (entries, error_dict_or_None)."""
        p = (a.get("path") or "").strip().strip('"')
        if not os.path.isdir(p):
            return None, {"ok": False, "error": "That folder doesn't exist."}
        plan = self.api_plan({"path": p})
        if not plan.get("ok"):
            return None, plan
        name = (a.get("name") or "").strip()
        entries, by_rel = [], {}
        for entry in plan["pdfs"]:
            if name and entry["name"] != name:
                continue
            for img in entry["images"]:
                key = img["rel"].lower()
                if key in by_rel:
                    if entry["name"] not in by_rel[key]["pdfs"]:
                        by_rel[key]["pdfs"].append(entry["name"])
                    continue
                full = _inside(p, img["rel"])
                if not full or not os.path.isfile(full):
                    continue
                e = {"rel": img["rel"], "file": img["file"],
                     "source": img.get("source", ""), "full": full,
                     "pdfs": [entry["name"]]}
                by_rel[key] = e
                entries.append(e)
        if name and not entries:
            return None, {"ok": False,
                          "error": f"PDF not found in that folder: {name}"}
        return entries, None

    def api_duplicates(self, a):
        """Exact (identical bytes) + near (same clipping re-saved)
        duplicates in one PDF, or the whole day when name is omitted."""
        entries, err = self._scan_entries(a)
        if err:
            return err
        groups = find_duplicates(entries)
        extras = sum(len(g["extras"]) for g in groups)
        return {"ok": True, "scanned": len(entries), "groups": groups,
                "duplicate_groups": len(groups), "extra_copies": extras}

    def api_quality_scan(self, a):
        """Blur + cut-off headline check per image, worst first.
        {path, name?} — one PDF or the whole day."""
        entries, err = self._scan_entries(a)
        if err:
            return err
        items = []
        for i, e in enumerate(entries):
            try:
                fp = _image_fingerprint(e["full"])
            except Exception as ex:
                items.append({"rel": e["rel"], "file": e["file"],
                              "source": e["source"], "index": i,
                              "error": f"Could not read image: {ex}"})
                continue
            items.append({
                "rel": e["rel"], "file": e["file"], "source": e["source"],
                "pdfs": e["pdfs"], "index": i, "size": fp["size"],
                "blur_score": fp["blur"], "blur_level": blur_level(fp["blur"]),
                "cutoff": fp.get("cutoff") or {"level": "ok", "worst": None,
                                               "score": 0, "edges": {}}})
        rank = {"likely": 2, "possible": 1, "ok": 0}
        items.sort(key=lambda x: (
            -rank.get((x.get("cutoff") or {}).get("level", "ok"), 0),
            x.get("blur_score", 99999)))
        return {"ok": True, "scanned": len(entries), "items": items,
                "blurry": sum(1 for x in items
                              if x.get("blur_level") == "blurry"),
                "soft": sum(1 for x in items
                            if x.get("blur_level") == "soft"),
                "cutoff_likely": sum(1 for x in items
                                     if (x.get("cutoff") or {}).get("level") == "likely"),
                "cutoff_possible": sum(1 for x in items
                                       if (x.get("cutoff") or {}).get("level") == "possible")}

    def api_importance(self, a):
        """Importance order for one PDF: important news top, strongest
        context first (edotco/GP/Beximco/ASK/United). Returns the
        order + scores; nothing is saved."""
        entries, err = self._scan_entries(a)
        if err:
            return err
        if not (a.get("name") or "").strip():
            return {"ok": False, "error": "Name the PDF to sort."}
        images = [{"rel": e["rel"], "file": e["file"],
                   "source": e["source"]} for e in entries]
        scored = importance_order(images)
        return {"ok": True, "name": a["name"],
                "order": [i["rel"] for _s, _k, i in scored],
                "pages": [{"rel": i["rel"], "file": i["file"],
                           "score": sc} for sc, _k, i in scored],
                "note": "Order is not saved; pass it to build_pdf."}

    # ---- one-click report: build every PDF + summary ----
    def api_report_all(self, a):
        """Build ALL PDFs for the day in one click (default newspaper
        order; the PDF open on screen keeps its reorder/edits when
        passed as current={name,order,edits}), then write a summary
        report into OutputPDF. Progress via api_progress events
        (build_* per PDF, report_done at the end)."""
        p = (a.get("path") or "").strip().strip('"')
        if not os.path.isdir(p):
            return {"ok": False, "error": "That folder doesn't exist."}
        cfg = load_config()
        plan = self.api_plan({"path": p})
        if not plan.get("ok"):
            return plan
        if not plan["pdfs"]:
            return {"ok": False, "error": "No PDFs to build in this folder."}
        try:
            tasks = build_tasks(p, cfg, create_out=False)
        except Exception as e:
            return {"ok": False, "error": str(e)}
        comp = smart = True; qual = 65
        for _f, _o, c, sm, q in tasks:
            comp, smart, qual = c, sm, q
            break
        current = a.get("current") or {}
        jobs = []
        for entry in plan["pdfs"]:
            name = entry["name"]
            # Important news on top (strongest context first); the
            # open PDF's own reorder below overrides this.
            rels = [i["rel"] for _s, _k, i in
                    importance_order(entry["images"])]
            edits = {}
            if current.get("name") == name and current.get("order"):
                order = [str(r).replace("\\", "/") for r in current["order"]]
                if sorted(x.lower() for x in order) != sorted(x.lower() for x in rels):
                    return {"ok": False, "error":
                            "Page list changed for the open PDF — reopen it and try again."}
                by_lower = {r.lower(): r for r in rels}
                rels = [by_lower[x.lower()] for x in order]
                raw = current.get("edits") or {}
                if isinstance(raw, dict):
                    for rel, ed in raw.items():
                        clean = by_lower.get(str(rel).replace("\\", "/").lower())
                        norm = normalize_edit(ed)
                        if clean and norm:
                            edits[clean] = norm
            files = [_inside(p, r) for r in rels]
            if any(not f or not os.path.isfile(f) for f in files):
                return {"ok": False,
                        "error": f"Some pages of {name} are missing — reopen the day."}
            edit_list = [edits.get(r) for r in rels]
            jobs.append((name, files, edit_list))
        with self.lock:
            if self.running:
                return {"ok": False,
                        "error": "A PDF is already building — wait for it to finish."}
            self.running = True
        threading.Thread(target=self._report_all,
                         args=(p, jobs, comp, smart, qual, cfg),
                         daemon=True, name="PDFMakerReport").start()
        return {"ok": True, "pdfs": len(jobs),
                "pages": sum(len(j[1]) for j in jobs)}

    def _report_all(self, day, jobs, comp, smart, qual, cfg):
        t0 = time.time()
        out_dir = os.path.join(day, "OutputPDF")
        results = []
        try:
            self._emit(ev="report_begin", total=len(jobs))
            for name, files, edits in jobs:
                # _build_file auto-opens the folder per PDF; suppress
                # until the whole report is done.
                quiet = dict(cfg); quiet["auto_open"] = False
                ok, msg, pages, secs = self._build_file(
                    files, out_dir, name, comp, smart, qual, quiet, edits)
                size = 0
                try:
                    size = os.path.getsize(os.path.join(out_dir, name))
                except OSError:
                    pass
                results.append({"name": name, "ok": ok, "pages": pages,
                                "secs": secs, "size": size, "msg": msg})
            dup = self.api_duplicates({"path": day})
            qual_scan = self.api_quality_scan({"path": day})
            date_str = detect_date(os.path.basename(os.path.normpath(day)))
            lines = [f"Media monitoring report — {date_str}",
                     f"Built {sum(1 for r in results if r['ok'])}/{len(results)} PDFs, "
                     f"{sum(r['pages'] for r in results)} pages, "
                     f"in {round(time.time() - t0, 1)}s", ""]
            for r in results:
                lines.append(
                    f"{'OK ' if r['ok'] else 'FAIL'}  {r['name']} — "
                    f"{r['pages']} page(s), {r['size'] / 1048576:.2f} MB, {r['secs']}s")
                if not r["ok"]:
                    lines.append(f" {r['msg']}")
            lines += ["",
                      f"Duplicates: {dup.get('duplicate_groups', 0)} group(s), "
                      f"{dup.get('extra_copies', 0)} extra copy/copies",
                      f"Blurry images: {qual_scan.get('blurry', 0)} "
                      f"(soft: {qual_scan.get('soft', 0)})",
                      f"Cut-off headline likely: {qual_scan.get('cutoff_likely', 0)} "
                      f"(possible: {qual_scan.get('cutoff_possible', 0)})"]
            summary_name = f"Report summary - {date_str}.txt"
            summary_path = os.path.join(out_dir, summary_name)
            try:
                os.makedirs(out_dir, exist_ok=True)
                with open(summary_path, "w", encoding="utf-8") as f:
                    f.write("\n".join(lines) + "\n")
            except OSError:
                summary_name = ""
            built = sum(1 for r in results if r["ok"])
            self._emit(ev="report_done", ok=built == len(results),
                       built=built, total=len(results),
                       pages=sum(r["pages"] for r in results),
                       secs=round(time.time() - t0, 1), out=out_dir,
                       summary=summary_name, results=results,
                       duplicates=dup.get("extra_copies", 0),
                       blurry=qual_scan.get("blurry", 0),
                       cutoff=qual_scan.get("cutoff_likely", 0),
                       msg=f"Report done — {built}/{len(results)} PDFs built")
            if cfg.get("auto_open", True):
                reveal(out_dir)
        except Exception as e:
            logging.exception("one-click report")
            self._emit(ev="report_done", ok=False, built=0, total=len(jobs),
                       out=out_dir, msg=f"Report failed: {e}")
        finally:
            self.running = False

    # ---- edit an existing PDF in OutputPDF ----
    def _output_pdf_path(self, a, key="name"):
        p = (a.get("path") or "").strip().strip('"')
        name = os.path.basename((a.get(key) or "").strip())
        if not os.path.isdir(p):
            return None, None, {"ok": False, "error": "That folder doesn't exist."}
        if not name.lower().endswith(".pdf"):
            return None, None, {"ok": False, "error": "Bad PDF name."}
        full = os.path.join(p, "OutputPDF", name)
        if not os.path.isfile(full):
            return None, None, {"ok": False,
                                "error": f"Not in OutputPDF: {name} — build it first."}
        return p, full, None

    def api_pdf_list(self, a):
        """Built PDFs in OutputPDF with page counts (for Edit PDF)."""
        p = (a.get("path") or "").strip().strip('"')
        if not os.path.isdir(p):
            return {"ok": False, "error": "That folder doesn't exist."}
        out_dir = os.path.join(p, "OutputPDF")
        pdfs = []
        try:
            names = sorted(n for n in os.listdir(out_dir)
                           if n.lower().endswith(".pdf"))
        except OSError:
            names = []
        for name in names:
            full = os.path.join(out_dir, name)
            item = {"name": name, "size": os.path.getsize(full),
                    "modified": int(os.path.getmtime(full))}
            try:
                with open(full, "rb") as f:
                    item["pages"] = len(_pdf_parse(f.read())["page_nums"])
            except Exception as e:
                item["pages"] = None
                item["error"] = str(e)
            pdfs.append(item)
        return {"ok": True, "pdfs": pdfs, "out": out_dir}

    def api_pdf_pages(self, a):
        _p, full, err = self._output_pdf_path(a)
        if err:
            return err
        try:
            with open(full, "rb") as f:
                doc = _pdf_parse(f.read())
        except PdfEditError as e:
            return {"ok": False, "error": str(e)}
        return {"ok": True, "name": os.path.basename(full),
                "pages": [{"page": i + 1, "width": pi["width"],
                           "height": pi["height"], "rotate": pi["rotate"]}
                          for i, pi in enumerate(doc["page_info"])]}

    def api_pdf_edit(self, a):
        """Reorder/delete/duplicate/rotate/merge pages of a built PDF.
        {path, name, pages:[{doc?,src,rotate?}], mode:copy|overwrite,
        out_name?} src is 0-based; doc defaults to name (merge = pages
        from another OutputPDF file). Overwrite keeps a .bak backup."""
        p, full, err = self._output_pdf_path(a)
        if err:
            return err
        name = os.path.basename(full)
        pages_in = a.get("pages") or []
        if not isinstance(pages_in, list) or not pages_in:
            return {"ok": False, "error": "Keep at least one page."}
        if len(pages_in) > 2000:
            return {"ok": False, "error": "Too many pages."}
        specs, docs = [], {}
        for spec in pages_in:
            if not isinstance(spec, dict):
                return {"ok": False, "error": "Bad page list."}
            doc_name = os.path.basename(str(spec.get("doc") or name))
            try:
                src = int(spec.get("src"))
                rotate = int(spec.get("rotate") or 0)
            except (TypeError, ValueError):
                return {"ok": False, "error": "Bad page list."}
            if rotate % 90:
                return {"ok": False, "error": "Rotate must be 0/90/180/270."}
            if doc_name not in docs:
                _p2, doc_full, err2 = self._output_pdf_path(
                    {"path": p, "name": doc_name})
                if err2:
                    return err2
                try:
                    with open(doc_full, "rb") as f:
                        docs[doc_name] = _pdf_parse(f.read())
                except PdfEditError as e:
                    return {"ok": False, "error": f"{doc_name}: {e}"}
            specs.append({"doc": doc_name, "src": src, "rotate": rotate})
        # Main doc first so its catalog/page-tree is the output's.
        if specs[0]["doc"] != name:
            return {"ok": False, "error":
                    "First page must come from the PDF being edited."}
        try:
            data = pdf_edit_bytes(docs, specs)
            _pdf_parse(data)  # never write a PDF we cannot re-read
        except PdfEditError as e:
            return {"ok": False, "error": str(e)}
        out_dir = os.path.join(p, "OutputPDF")
        mode = a.get("mode") or "copy"
        backup = ""
        if mode == "overwrite":
            out_name = name
            stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
            backup = f"{name}.{stamp}.bak"
            try:
                import shutil
                shutil.copy2(full, os.path.join(out_dir, backup))
            except OSError as e:
                return {"ok": False, "error": f"Backup failed, not overwritten: {e}"}
        else:
            out_name = os.path.basename((a.get("out_name") or "").strip())
            if not out_name.lower().endswith(".pdf"):
                stem = os.path.splitext(name)[0]
                out_name = f"{stem} (edited).pdf"
                n = 2
                while os.path.exists(os.path.join(out_dir, out_name)):
                    out_name = f"{stem} (edited {n}).pdf"; n += 1
        tmp = os.path.join(out_dir, ".editing-" + out_name)
        try:
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, os.path.join(out_dir, out_name))
        except OSError as e:
            return {"ok": False, "error": f"Could not save edited PDF: {e}"}
        finally:
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
            except OSError:
                pass
        return {"ok": True, "name": out_name, "pages": len(specs),
                "size": len(data), "backup": backup, "out": out_dir}



    # ---- v1.9: calendar, share menu, plugin/MCP status, about ----
    def api_calendar(self, a):
        """One month of day folders for the calendar view: which dates
        have a folder, how many built PDFs each holds. Read-only; the
        same layout-flexible resolution as the recent-days chips."""
        today = _dt.date.today()
        try:
            year = max(2000, min(2100, int(a.get("year") or today.year)))
            month = max(1, min(12, int(a.get("month") or today.month)))
        except (TypeError, ValueError):
            year, month = today.year, today.month
        first = _dt.date(year, month, 1)
        nxt = (_dt.date(year + 1, 1, 1) if month == 12
               else _dt.date(year, month + 1, 1))
        base = _effective_base_root(load_config().get("base_root")
                                     or _default_base_root())
        days = []
        for i in range((nxt - first).days):
            d = first + _dt.timedelta(days=i)
            p = _resolve_day_path(base, d)
            pdfs = 0
            if p:
                try:
                    pdfs = sum(1 for n in os.listdir(
                        os.path.join(p, "OutputPDF"))
                        if n.lower().endswith(".pdf"))
                except OSError:
                    pdfs = 0
            days.append({"date": d.isoformat(), "day": d.day,
                         "path": p or "", "exists": bool(p),
                         "pdfs": pdfs, "today": d == today,
                         "future": d > today})
        return {"ok": True, "year": year, "month": month,
                "label": first.strftime("%B %Y"), "base": base,
                "today": today.isoformat(),
                "today_path": _resolve_day_path(base, today)
                or _canonical_day_path(base, today),
                "days": days}

    def api_share_info(self, a):
        """Share-menu details for one built PDF in OutputPDF. Only
        prepares text/paths — sending is always the user's own click
        in their mail/Drive/WhatsApp compose window."""
        p, full, err = self._output_pdf_path(a)
        if err:
            return err
        name = os.path.basename(full)
        size = os.path.getsize(full)
        pages = None
        try:
            with open(full, "rb") as f:
                pages = len(_pdf_parse(f.read())["page_nums"])
        except Exception:
            pass
        size_mb = f"{size / 1048576:.1f} MB" if size >= 1048576 \
            else f"{max(1, round(size / 1024))} KB"
        subject = os.path.splitext(name)[0]
        page_txt = f"{pages} pages, " if pages else ""
        body = (f"Hi,\n\nPlease find the attached PDF: {name} "
                f"({page_txt}{size_mb}).\n\nRegards")
        return {"ok": True, "name": name, "path": full,
                "folder": os.path.dirname(full), "day": p,
                "size": size, "size_text": size_mb, "pages": pages,
                "modified": int(os.path.getmtime(full)),
                "subject": subject, "body": body,
                "whatsapp_text": f"{name} ({page_txt}{size_mb})"}

    def api_open_url(self, a):
        """Open a compose/share link in the user's default app/browser.
        Strict allowlist (mail compose, Drive, WhatsApp, this repo) —
        the app never sends anything itself."""
        url = str(a.get("url") or "").strip()
        allowed = ("mailto:", "https://drive.google.com/",
                   "https://web.whatsapp.com/", "https://wa.me/",
                   "https://github.com/toorturay-blip/PDF-maker")
        if len(url) > 4000 or not url.startswith(allowed):
            return {"ok": False, "error": "That link can't be opened "
                                          "from PDF Maker."}
        try:
            if sys.platform.startswith("win"):
                os.startfile(url)  # allowlisted compose/share link only
            else:
                import webbrowser
                webbrowser.open(url)
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": f"Could not open link: {e}"}

    def api_mcp_status(self, a):
        """Plugin / MCP status panel data: local MCP readiness + tool
        list, copy-ready client commands, and plugin files detected in
        the plugins folder (listed only — never auto-run, for safety)."""
        plugin_dir = os.path.join(_config_dir(), "plugins")
        try:
            os.makedirs(plugin_dir, exist_ok=True)
        except OSError:
            pass
        plugins = []
        try:
            for n in sorted(os.listdir(plugin_dir)):
                full = os.path.join(plugin_dir, n)
                if os.path.isfile(full) and n.lower().endswith(
                        (".py", ".json", ".md", ".txt")):
                    plugins.append({"name": n,
                                    "size": os.path.getsize(full)})
        except OSError:
            pass
        frozen = _is_frozen()
        if frozen:
            exe = os.path.abspath(sys.executable)
            command = f'"{exe}" --mcp'
        else:
            exe = os.path.abspath(__file__)
            command = f'"{sys.executable}" "{exe}" --mcp'
        tools = _mcp_tools()
        return {"ok": True, "version": APP_VERSION, "frozen": frozen,
                "exe": exe, "command": command,
                "claude_command": f"claude mcp add pdfmaker -- {command}",
                "tool_count": len(tools),
                "tools": [{"name": t["name"],
                           "description": t["description"]}
                          for t in tools],
                "plugin_dir": plugin_dir, "plugins": plugins,
                "python": sys.version.split()[0],
                "platform": sys.platform,
                "config_dir": _config_dir()}

    def api_about(self, a):
        """About / What's-new popup data (version + changelog)."""
        with self._update_lock:
            snap = dict(self.update)
        return {"ok": True, "version": APP_VERSION,
                "changelog": CHANGELOG, "update": snap,
                "frozen": _is_frozen(),
                "repo": "https://github.com/toorturay-blip/PDF-maker",
                "download": UPDATE_EXE_URL}

    def api_config(self, a):
        return {"ok": True, "cfg": load_config(), "defaults": DEFAULT_CONFIG}

    def api_config_save(self, a):
        cfg = load_config()
        new = a.get("cfg") or {}
        for k in DEFAULT_CONFIG:
            if k in new:
                cfg[k] = new[k]
        if not isinstance(cfg.get("manual_quality"), int):
            try:
                cfg["manual_quality"] = max(10, min(100, int(cfg["manual_quality"])))
            except Exception:
                cfg["manual_quality"] = 65
        return {"ok": save_config(cfg)}

    def api_config_reset(self, a):
        cfg = json.loads(json.dumps(DEFAULT_CONFIG))
        old = load_config()  # keep where-they-left-off + archive folder
        cfg["ui_state"] = old.get("ui_state") or {}
        cfg["update_state"] = old.get("update_state") or {}
        cfg["base_root"] = old.get("base_root") or ""
        return {"ok": save_config(cfg), "cfg": load_config()}

    def api_ui_save(self, a):
        """Persist lightweight UI state (last folder/PDF/tab/zoom) in the
        config file, so reopening the app restores where they left off.
        Backend storage is used instead of localStorage, whose persistence
        inside a pywebview window is not guaranteed."""
        ui = a.get("ui") or {}
        if not isinstance(ui, dict):
            return {"ok": False, "error": "Bad UI state."}
        cfg = load_config()
        state = cfg.get("ui_state") if isinstance(cfg.get("ui_state"), dict) else {}
        for k in ("last_path", "last_pdf", "last_tab"):
            if isinstance(ui.get(k), str):
                state[k] = ui[k][:1000]
        try:
            state["zoom"] = max(25, min(200, int(ui.get("zoom"))))
        except (TypeError, ValueError):
            pass
        if ui.get("mode") in ("list", "grid", "compact"):
            state["mode"] = ui["mode"]
        for k in ("theme", "accent", "pinned", "recent", "fav_tools",
                  "last_seen_version"):
            if isinstance(ui.get(k), str):
                state[k] = ui[k][:2000]
        if isinstance(ui.get("session"), str):
            state["session"] = ui["session"][:300000]
        if isinstance(ui.get("onboarded"), (int, bool)):
            state["onboarded"] = 1 if ui["onboarded"] else 0
        for k in ("density", "sound", "rail", "perf_mode"):
            if isinstance(ui.get(k), (int, float, bool)):
                state[k] = ui[k]
        win = ui.get("win")
        if isinstance(win, dict):
            state["win"] = {k: int(win[k]) for k in ("w","h","x","y")
                            if isinstance(win.get(k), (int,float))}
        cfg["ui_state"] = state
        return {"ok": save_config(cfg)}


    def api_rename_batch(self, a):
        """Batch rename clipping files in place (same folder, extension
        kept). Two-phase via temp names so swaps/collisions are safe;
        a target that already exists outside the batch gets _2, _3..."""
        pth = (a.get("path") or "").strip().strip('"')
        renames = a.get("renames") or []
        if not os.path.isdir(pth) or not isinstance(renames, list) or not renames:
            return {"ok": False, "error": "Nothing to rename."}
        jobs, seen_src = [], set()
        for r in renames[:1000]:
            if not isinstance(r, dict):
                continue
            full = _inside(pth, r.get("rel"))
            if not full or not os.path.isfile(full):
                continue
            if full.lower() in seen_src:
                continue
            seen_src.add(full.lower())
            ext = os.path.splitext(full)[1]
            stem = re.sub(r'[\\/:*?"<>|]+', " ", str(r.get("new_name") or "")).strip()
            stem = os.path.splitext(stem)[0].strip().strip(".")
            if not stem:
                continue
            jobs.append((full, stem[:150] + ext))
        if not jobs:
            return {"ok": False, "error": "No valid files to rename."}
        srcs = {f.lower() for f, _ in jobs}
        taken, finals = set(), []
        for full, name in jobs:
            folder = os.path.dirname(full)
            cand, k = name, 2
            while True:
                dest = os.path.join(folder, cand)
                if dest.lower() not in taken and (dest.lower() in srcs
                        or not os.path.exists(dest) or dest.lower() == full.lower()):
                    break
                cand = f"{os.path.splitext(name)[0]}_{k}{os.path.splitext(name)[1]}"
                k += 1
            taken.add(dest.lower())
            finals.append((full, dest))
        temps = []
        try:
            for i, (full, dest) in enumerate(finals):
                if full.lower() == dest.lower():
                    temps.append((full, dest))
                    continue
                tmp = os.path.join(os.path.dirname(full),
                                   f".pdfmaker-rename-{os.getpid()}-{i}.tmp")
                os.replace(full, tmp)
                temps.append((tmp, dest))
            out = []
            for (full, dest), (tmp, _d) in zip(finals, temps):
                if tmp != dest:
                    os.replace(tmp, dest)
                out.append({"old_rel": _rel(pth, full), "new_rel": _rel(pth, dest),
                            "file": os.path.basename(dest)})
        except OSError as e:
            for tmp, dest in temps:  # best-effort rollback of temp names
                try:
                    if os.path.isfile(tmp) and not os.path.exists(dest):
                        os.replace(tmp, dest)
                except OSError:
                    pass
            return {"ok": False, "error": f"Rename failed: {e}"}
        return {"ok": True, "renamed": out}

    def api_import_files(self, a):
        """Save images dropped from Explorer into a folder inside the day
        folder (base64 per file; the UI sends one file per call)."""
        pth = (a.get("path") or "").strip().strip('"')
        if not os.path.isdir(pth):
            return {"ok": False, "error": "Open a day folder first."}
        name = os.path.basename(str(a.get("name") or "dropped.jpg"))
        if not name.lower().endswith(IMAGE_EXTS):
            return {"ok": False, "error": f"Not an image: {name}"}
        dest_dir = _inside(pth, a.get("dest_rel") or ".") or pth
        if dest_dir != pth and not os.path.isdir(dest_dir):
            dest_dir = pth
        try:
            data = base64.b64decode(a.get("data_b64") or "", validate=False)
        except Exception:
            return {"ok": False, "error": "Bad image data."}
        if not data or len(data) > 40 * 1024 * 1024:
            return {"ok": False, "error": "Image is empty or over 40 MB."}
        stem, ext = os.path.splitext(name)
        dest, k = os.path.join(dest_dir, name), 2
        while os.path.exists(dest):
            dest = os.path.join(dest_dir, f"{stem}_{k}{ext}")
            k += 1
        try:
            with open(dest, "wb") as fh:
                fh.write(data)
        except OSError as e:
            return {"ok": False, "error": f"Could not save {name}: {e}"}
        return {"ok": True, "rel": _rel(pth, dest), "file": os.path.basename(dest),
                "size": len(data)}

    def api_open(self, a):
        return reveal(a.get("path"))



# -
# Local web server + entry point
# ---------------------------------------------------------------------------
import argparse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

