# nab_tool_pdf.py — PDF Maker inside the web UI (replaces the separate Tk window).
# Logic is the same as nab_pdf.py (longest-name-first sort, combined groups, per-subfolder PDFs, smart compression)
# but runs in a thread pool inside NAB (no second Tk root, no process pool — those can't live inside the frozen EXE).
import os
import re
import io
import sys
import json
import time
import logging
import threading
import hashlib
import datetime as _dt
import concurrent.futures

import nab_engine

CONFIG_FILE = os.path.join(nab_engine.DOC_DIR, "nab_pdf_config.json")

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
        logging.error(f"nab_tool_pdf.load_config: {e}")
    return cfg


def save_config(cfg):
    try:
        os.makedirs(os.path.dirname(CONFIG_FILE), exist_ok=True)
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=4, ensure_ascii=False)
        return True
    except Exception as e:
        logging.error(f"nab_tool_pdf.save_config: {e}")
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
        return [os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith((".jpg", ".jpeg", ".png"))]
    except OSError:
        return []


def build_plan(day_folder, cfg):
    """PDF Maker plan: [{name,out,files,category,kind}] using categories,
    newspaper sort order, combined groups and group-only rules."""
    date_str = detect_date(os.path.basename(os.path.normpath(day_folder)))
    out_dir = os.path.join(day_folder, "OutputPDF")
    black = {b.lower() for b in cfg.get("blacklist", [])}
    gonly = {g.lower() for g in cfg.get("group_only", [])}
    key = make_sorter(cfg.get("sort_order", []))
    plan = []
    def add(files, name, cat, kind):
        if not files: return
        files = sorted(files, key=key)
        if not name.lower().endswith(".pdf"): name += ".pdf"
        plan.append({"name": name, "out": os.path.join(out_dir, name),
                     "files": files, "category": cat, "kind": kind})
    for cat in cfg.get("categories_to_process", []):
        if cat.lower() in black: continue
        cp = os.path.join(day_folder, cat)
        if not os.path.isdir(cp): continue
        add(_images_in(cp), f"{cat} news media monitoring report on {date_str}.pdf", cat, "category")
        for pattern, groups in cfg.get("combined_groups", {}).items():
            cj = []
            for g in groups:
                gp = os.path.join(cp, g)
                if g.lower() not in black and os.path.isdir(gp): cj.extend(_images_in(gp))
            try: name = pattern.format(date=date_str)
            except (KeyError, IndexError, ValueError): name = pattern
            add(cj, name, cat, "combined")
        try: subs = sorted(d for d in os.listdir(cp) if os.path.isdir(os.path.join(cp, d)) and d.lower() not in black)
        except OSError: subs = []
        for sf in subs:
            if sf.lower() in gonly: continue
            pat = cfg.get("custom_names", {}).get(sf, cfg.get("generic_pattern", "{folder} {date}.pdf"))
            try: name = pat.format(folder=sf, date=date_str)
            except (KeyError, IndexError, ValueError): name = f"{sf} {date_str}"
            add(_images_in(os.path.join(cp, sf)), name, f"{cat}/{sf}", "sub")
    return plan


def _rel(day, path):
    return os.path.relpath(path, day).replace(os.sep, "/")


def scan_items(day_folder, cfg):
    """Unique clips across the plan, in newspaper order, with the PDFs
    each clip belongs to (for the Reorder screen)."""
    plan = build_plan(day_folder, cfg)
    seen, items = {}, []
    for t in plan:
        for f in t["files"]:
            r = _rel(day_folder, f)
            if r not in seen:
                seen[r] = {"rel": r, "file": os.path.basename(f), "path": f,
                           "category": t["category"], "pdfs": []}
                items.append(seen[r])
            if t["name"] not in seen[r]["pdfs"]: seen[r]["pdfs"].append(t["name"])
    return plan, items


_FP_CACHE = {}
def fingerprint(full):
    """dHash + blur score (variance of Laplacian at 512px), adapted
    from PDF Maker. Cached by path+mtime+size."""
    st = os.stat(full)
    key = f"{os.path.realpath(full)}|{st.st_mtime_ns}|{st.st_size}"
    if key in _FP_CACHE: return _FP_CACHE[key]
    from PIL import Image, ImageOps, ImageFilter
    with Image.open(full) as im:
        im = ImageOps.exif_transpose(im)
        w, h = im.size
        gray = im.convert("L")
        small = gray.resize((17, 16), Image.Resampling.BILINEAR)
        px = list(small.getdata()); bits = 0
        for row in range(16):
            for col in range(16):
                bits = (bits << 1) | (1 if px[row*17+col] > px[row*17+col+1] else 0)
        bw = min(512, gray.width)
        bg = gray.resize((bw, max(1, round(gray.height*bw/gray.width))),
                         Image.Resampling.BILINEAR) if gray.width > bw else gray
        lap = bg.filter(ImageFilter.Kernel((3,3),(0,1,0,1,-4,1,0,1,0),scale=1,offset=128))
        data = list(lap.getdata()); mean = sum(data)/len(data) if data else 0
        blur = sum((v-mean)**2 for v in data)/len(data) if data else 0
        thumb = bytes(gray.resize((64,64), Image.Resampling.BILINEAR).getdata())
    out = {"size": st.st_size, "dhash": bits, "aspect": (w/h if h else 0),
           "blur": round(float(blur),1), "thumb": thumb, "sha": None}
    if len(_FP_CACHE) > 4000: _FP_CACHE.clear()
    _FP_CACHE[key] = out
    return out


def blur_level(score):
    return "blurry" if score < 160 else ("soft" if score < 400 else "sharp")


def find_duplicates(items):
    """Exact (same bytes) + near (dHash<=14/256, same aspect, pixels
    match) duplicate groups. First item is the keeper."""
    fps = []
    for e in items:
        try: fps.append(fingerprint(e["path"]))
        except Exception: fps.append(None)
    parent = list(range(len(items)))
    def find(x):
        while parent[x] != x: parent[x] = parent[parent[x]]; x = parent[x]
        return x
    def union(a,b):
        ra,rb = find(a),find(b)
        if ra != rb: parent[max(ra,rb)] = min(ra,rb)
    by_size = {}
    for i,fp in enumerate(fps):
        if fp and fp["size"]: by_size.setdefault(fp["size"],[]).append(i)
    for idxs in by_size.values():
        if len(idxs) < 2: continue
        by_sha = {}
        for i in idxs:
            fp = fps[i]
            if not fp["sha"]:
                h = hashlib.sha256()
                with open(items[i]["path"],"rb") as f:
                    for ch in iter(lambda: f.read(262144), b""): h.update(ch)
                fp["sha"] = h.hexdigest()
            by_sha.setdefault(fp["sha"],[]).append(i)
        for same in by_sha.values():
            for j in same[1:]: union(same[0], j)
    for i in range(len(items)):
        if not fps[i]: continue
        for j in range(i+1, len(items)):
            if not fps[j] or find(i)==find(j): continue
            a,b = fps[i]["aspect"], fps[j]["aspect"]
            if not a or not b or abs(a-b)/max(a,b) > 0.02: continue
            if bin(fps[i]["dhash"] ^ fps[j]["dhash"]).count("1") > 14: continue
            ta,tb = fps[i]["thumb"], fps[j]["thumb"]
            if sum(abs(x-y) for x,y in zip(ta,tb))/len(ta) > 3: continue
            union(i,j)
    groups = {}
    for i in range(len(items)): groups.setdefault(find(i),[]).append(i)
    out = []
    for idxs in groups.values():
        if len(idxs) < 2: continue
        shas = {fps[i]["sha"] for i in idxs if fps[i]}
        out.append({"kind": "exact" if len(shas)==1 and None not in shas else "near",
                    "keep": items[idxs[0]]["rel"],
                    "extras": [items[i]["rel"] for i in idxs[1:]],
                    "items": [items[i]["rel"] for i in idxs]})
    return out


def apply_order(plan, day_folder, order=None, exclude=None):
    """Reorder each PDF's pages by the user's drag order (rels not in
    the order keep newspaper order after), drop excluded clips."""
    rank = {r:i for i,r in enumerate(order or [])}
    excl = set(exclude or [])
    out = []
    for t in plan:
        files = [f for f in t["files"] if _rel(day_folder,f) not in excl]
        files.sort(key=lambda f: rank.get(_rel(day_folder,f), 10**9))
        if files: out.append({**t, "files": files})
    return out


def build_tasks(day_folder, cfg, order=None, exclude=None):
    comp = cfg.get("compress_enabled", True)
    smart = cfg.get("smart_compression", True)
    qual = int(cfg.get("manual_quality", 65) or 65)
    plan = apply_order(build_plan(day_folder, cfg), day_folder, order, exclude)
    if plan:
        os.makedirs(os.path.join(day_folder, "OutputPDF"), exist_ok=True)
    return [(t["files"], t["out"], comp, smart, qual) for t in plan]

def render_pdf(task):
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
        c.setTitle(os.path.splitext(name)[0])
        pages = 0
        for jpg in files:
            try:
                do, tw, tq = False, 1600, 65
                if comp:
                    if smart:
                        do = os.path.getsize(jpg) > 400 * 1024
                    else:
                        do, tq = True, qual
                        tw = 2500 if qual > 80 else (1600 if qual > 50 else 1000)
                if do:
                    with Image.open(jpg) as im:
                        im = im.convert("RGB") if im.mode != "RGB" else im
                        w, h = im.size
                        if w > tw:
                            im = im.resize((tw, max(1, int(h * tw / float(w)))), Image.Resampling.LANCZOS)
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


class Tool:
    def __init__(self, engine):
        self.e = engine
        self.running = False
        self.lock = threading.Lock()

    def _emit(self, **kw):
        self.e.hub.emit("tool", tool="pdf", **kw)

    def _day_path(self, d):
        return os.path.join(self.e.base_root, d.strftime("%Y"), d.strftime("%B"), d.strftime("%d-%m-%Y"))

    def api_days(self, a):
        """Day folders that exist in the archive, newest first (last ~45), with how many images each has."""
        out, seen = [], set()
        today = _dt.date.today()
        for i in range(0, 45):
            d = today - _dt.timedelta(days=i)
            p = self._day_path(d)
            if os.path.isdir(p):
                out.append({"path": p, "label": d.strftime("%a %d %b %Y"), "date": d.isoformat(), "pdf": os.path.isdir(os.path.join(p, "OutputPDF"))})
                seen.add(p)
        return {"ok": True, "days": out, "today": self._day_path(today), "base": self.e.base_root}

    def api_preview(self, a):
        p = (a.get("path") or "").strip().strip('"')
        if not os.path.isdir(p):
            return {"ok": False, "error": "That folder doesn't exist."}
        try:
            tasks = build_tasks_dry(p, load_config())
        except Exception as e:
            return {"ok": False, "error": str(e)}
        return {"ok": True, "items": tasks}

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
        return {"ok": save_config(DEFAULT_CONFIG), "cfg": DEFAULT_CONFIG}

    def api_scan(self, a):
        """Reorder screen: clips + duplicate/blur flags + PDF plan."""
        p = (a.get("path") or "").strip().strip('"')
        if not os.path.isdir(p):
            return {"ok": False, "error": "That folder doesn't exist."}
        cfg = load_config()
        plan, items = scan_items(p, cfg)
        quality = {}
        for it in items:
            try:
                fp = fingerprint(it["path"])
                quality[it["rel"]] = {"blur": fp["blur"], "level": blur_level(fp["blur"])}
            except Exception:
                quality[it["rel"]] = {"blur": None, "level": "unknown"}
        dups = find_duplicates(items)
        dup_rels = {r for g in dups for r in g["extras"]}
        for it in items:
            it["blur_level"] = quality[it["rel"]]["level"]
            it["duplicate"] = it["rel"] in dup_rels
        return {"ok": True, "items": items, "duplicates": dups,
                "pdfs": [{"name": t["name"], "pages": len(t["files"]),
                          "category": t["category"], "kind": t["kind"]} for t in plan]}

    def api_start(self, a):
        return self._start(a)

    def api_quick(self, a):
        """Quick PDF — build every ready PDF in one click."""
        return self._start(a)

    def api_save_one(self, a):
        """Save builds only the named PDF (reorder-first workflow)."""
        return self._start(a, only=(a.get("name") or "").strip())

    def _start(self, a, only=""):
        p = (a.get("path") or "").strip().strip('"')
        if not os.path.isdir(p):
            return {"ok": False, "error": "That folder doesn't exist."}
        with self.lock:
            if self.running:
                return {"ok": False, "error": "A PDF job is already running."}
            self.running = True
        threading.Thread(target=self._work,
                         args=(p, a.get("order") or [], a.get("exclude") or [], only),
                         daemon=True, name="NAB-PDF").start()
        return {"ok": True}

    def _work(self, folder, order=None, exclude=None, only=""):
        t0 = time.time()
        ok = done = 0
        try:
            cfg = load_config()
            self._emit(ev="scan", text="Scanning folder…")
            tasks = build_tasks(folder, cfg, order, exclude)
            if only:
                tasks = [t for t in tasks if os.path.basename(t[1]) == only]
            total = len(tasks)
            if not total:
                self._emit(ev="done", ok=0, total=0, msg="No PDFs to create — check the folder, Categories and Blacklist in Settings.")
                return
            self._emit(ev="begin", total=total)
            workers = max(1, min(4, (os.cpu_count() or 2)))
            with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
                futs = [ex.submit(render_pdf, t) for t in tasks]
                for f in concurrent.futures.as_completed(futs):
                    done += 1
                    try:
                        r = f.result()
                    except Exception as e:
                        r = (False, f"Worker crashed: {e}", 0)
                    good, msg = r[0], r[1]
                    lvl = "warn" if (len(r) > 3 and r[3] == "warn") else ("ok" if good else "bad")
                    if good:
                        ok += 1
                    self._emit(ev="item", n=done, total=total, ok=good, level=lvl, msg=msg)
            out = os.path.join(folder, "OutputPDF")
            self._emit(ev="done", ok=ok, total=total, secs=round(time.time() - t0, 1), out=out)
            if cfg.get("auto_open", True) and ok and os.path.isdir(out):
                self.e.reveal(out)
        except Exception as e:
            logging.exception("pdf job")
            self._emit(ev="done", ok=ok, total=0, msg=f"Failed: {e}")
        finally:
            self.running = False

    def api_open(self, a):
        return self.e.reveal(a.get("path"))


def build_tasks_dry(folder, cfg):
    """Preview: what would be made, without writing anything."""
    return [{"name": t["name"], "pages": len(t["files"])} for t in build_plan(folder, cfg)]
