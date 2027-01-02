# nab_update.py — GitHub auto-update system
import os
import sys
import json
import time
import hashlib
import logging
import subprocess
import urllib.request as _urllib_req
import urllib.parse as _urllib_parse
from nab_constants import *
import nab_constants as _nab_constants_mod
globals().update({k: v for k, v in vars(_nab_constants_mod).items() if not k.startswith('__')})
from nab_telegram import *
import nab_telegram as _nab_telegram_mod
globals().update({k: v for k, v in vars(_nab_telegram_mod).items() if not k.startswith('__')})

GITHUB_REPO          = "usersajeeb-orochi/new-update"   # public repo: updates need no token
GITHUB_CHECK_INTERVAL = 300    # seconds between checks (5 min)

def _github_token():
    """Optional token from the environment only (never hardcode/commit one: this file ships
    inside the app). Unset in normal use — the repo is public. It only helps against the
    api.github.com rate limit, or if a fork of the repo is made private."""
    return (os.environ.get("NAB_GITHUB_TOKEN") or os.environ.get("GITHUB_TOKEN") or "").strip()

_nab_app_ref = None

def _ver(v):
    try: return tuple(int(x) for x in str(v).strip().split("."))
    except: return (0,)

def _is_frozen():
    return getattr(sys, "frozen", False)

def _current_exe():
    if _is_frozen():
        return sys.executable
    # NOTE: __file__ here would resolve to this module's own path
    # (nab_update.py), not the actual entry script — use sys.argv[0],
    # which reflects however the app was actually launched (NAB_entry.pyw).
    return os.path.abspath(sys.argv[0])

def _github_headers(url=None):
    """Headers for a GitHub request. The optional env token is sent ONLY to api.github.com,
    never to the download host (github.com / objects.githubusercontent.com) or anywhere else."""
    h = {"User-Agent": "NAB/" + APP_VERSION, "Accept": "application/vnd.github+json"}
    host = _urllib_parse.urlparse(url).hostname if url else "api.github.com"
    token = _github_token()
    if token and host == "api.github.com":
        h["Authorization"] = "Bearer " + token
    return h

_DIGEST_HEX_LEN = {"sha256": 64, "sha384": 96, "sha512": 128}

def _parse_asset_digest(digest):
    """GitHub release assets carry e.g. "sha256:<hex>". Returns (algo, hex) or None when
    absent/unusable. Only strong hashes count; a bare hex string is matched by length."""
    if not digest or not isinstance(digest, str):
        return None
    d = digest.strip().lower()
    if ":" in d:
        algo, _, hexpart = d.partition(":")
    else:
        hexpart = d
        algo = next((a for a, n in _DIGEST_HEX_LEN.items() if n == len(d)), "")
    if algo not in _DIGEST_HEX_LEN or len(hexpart) != _DIGEST_HEX_LEN[algo]:
        return None
    try:
        int(hexpart, 16)
    except ValueError:
        return None
    return algo, hexpart

def _release_via_api():
    """Latest release from the REST API: {version, url, digest, size} or None.
    This is the only path that knows the asset digest/size."""
    url = "https://api.github.com/repos/" + GITHUB_REPO + "/releases/latest"
    req = _urllib_req.Request(url, headers=_github_headers(url))
    resp = _urllib_req.urlopen(req, context=_SSL_CTX, timeout=10)
    data = json.loads(resp.read().decode())
    tag = str(data.get("tag_name", "")).lstrip("v")
    want = "NAB_win.zip" if _is_frozen() else "NAB_entry.pyw"
    assets = [a for a in data.get("assets", []) if isinstance(a, dict)]
    picked = next((a for a in assets if str(a.get("name", "")).lower() == want.lower()), None)
    if picked is None and not _is_frozen():
        picked = next((a for a in assets if str(a.get("name", "")).lower().endswith(".pyw")), None)
    if not tag or picked is None or not picked.get("browser_download_url"):
        return {"version": tag or None, "url": None, "digest": None, "size": None}
    size = picked.get("size")
    return {"version": tag, "url": picked["browser_download_url"],
            "digest": picked.get("digest"), "size": size if isinstance(size, int) and size > 0 else None}

def _github_get_latest_release_info():
    """Latest release as {version, url, digest, size} (fields None when unknown).
    Frozen builds check the web redirect first (not rate limited: the API allows only
    60 calls/hour per office IP and a shared network used them up). The API is then asked
    for the asset digest only when the web tag is actually newer, so routine checks stay
    off the API; if that call fails the update still proceeds, just unverified."""
    empty = {"version": None, "url": None, "digest": None, "size": None}
    if not GITHUB_REPO:
        return empty
    web = None
    if _is_frozen():
        try:
            req = _urllib_req.Request("https://github.com/" + GITHUB_REPO + "/releases/latest", method="HEAD",
                                      headers={"User-Agent": "NAB/" + APP_VERSION})
            final = _urllib_req.urlopen(req, context=_SSL_CTX, timeout=12).geturl()
            tag = final.rstrip("/").rsplit("/", 1)[-1]
            if "/releases/tag/" in final and tag:
                web = {"version": tag.lstrip("v"),
                       "url": "https://github.com/" + GITHUB_REPO + "/releases/download/" + tag + "/NAB_win.zip",
                       "digest": None, "size": None}
                if _ver(web["version"]) <= _ver(APP_VERSION):
                    return web          # nothing to download: don't spend an API call
        except Exception as e:
            logging.error("latest release (web): " + str(e))
    try:
        info = _release_via_api()
        if info["url"] and (web is None or info["version"] == web["version"]):
            return info
        if web is not None:
            logging.warning("release asset/digest lookup did not match the web tag; "
                            "downloading without checksum verification")
            return web
        return info
    except Exception as e:
        logging.error("_github_get_latest_release: " + str(e))
        if web is not None:
            logging.warning("could not fetch the asset digest (%s); "
                            "downloading without checksum verification" % e)
            return web
        return empty

def _github_get_latest_release():
    """Fetch latest GitHub release. Returns (version_str, download_url) or (None, None)."""
    info = _github_get_latest_release_info()
    return info["version"], info["url"]

def _github_download_silently(download_url, dest_path, progress_cb=None,
                              expected_digest=None, expected_size=None):
    """Download the update package to dest_path. Called in background thread.
    Streams to dest_path + ".part" (hashing as it goes) and only replaces dest_path once
    the size — and the GitHub asset digest, when one was available — checks out, so a
    corrupt/truncated download never clobbers a good package or gets applied.
    Returns (True, None) on success or (False, error_str) on failure."""
    part = dest_path + ".part"
    try:
        parsed = _parse_asset_digest(expected_digest)
        if expected_digest and parsed is None:
            raise ValueError("unusable asset digest %r; refusing unverified download" % (expected_digest,))
        hasher = hashlib.new(parsed[0]) if parsed else None
        req = _urllib_req.Request(download_url, headers=_github_headers(download_url))
        resp = _urllib_req.urlopen(req, context=_SSL_CTX, timeout=120)
        total = int(resp.headers.get("Content-Length", 0) or 0)
        received = 0
        os.makedirs(os.path.dirname(os.path.abspath(dest_path)), exist_ok=True)
        with open(part, "wb") as f:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                f.write(chunk)
                if hasher:
                    hasher.update(chunk)
                received += len(chunk)
                if progress_cb and total:
                    progress_cb(int(received / total * 100))
        if received < 10000:
            raise ValueError("Downloaded file too small (" + str(received) + " bytes)")
        if expected_size and received != expected_size:
            raise ValueError("Downloaded size %d does not match the release asset size %d"
                             % (received, expected_size))
        if hasher and hasher.hexdigest() != parsed[1]:
            raise ValueError("Checksum mismatch: downloaded %s %s, release asset says %s"
                             % (parsed[0], hasher.hexdigest(), parsed[1]))
        os.replace(part, dest_path)
        return True, None
    except Exception as e:
        try:
            os.remove(part)
        except Exception:
            pass
        logging.error("_github_download_silently: " + str(e))
        return False, str(e)

def _app_dir():
    return os.path.dirname(_current_exe())

def _update_zip_path():
    """Where the downloaded update package is kept (inside the install folder)."""
    d = os.path.join(_app_dir(), "_update")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "NAB_win.zip")

def _safe_extract_zip(zf, out_dir, progress_cb=None):
    """Extract an update zip into out_dir, refusing anything that could land outside it
    (zip slip): absolute paths, drive letters, ".." parts (either slash), symlinks and
    other non-regular unix entries, and duplicate names (a second NAB.exe overwriting the
    first; case-insensitive because the target filesystem is Windows). Every member is
    validated before the first byte is written. progress_cb(done_bytes, total_bytes)."""
    import shutil, stat
    out_real = os.path.realpath(out_dir)
    plan, seen = [], set()
    for info in zf.infolist():
        name = info.filename
        if not name or name in (".", "./"):
            continue
        parts = name.replace("\\", "/").split("/")
        if (name.startswith(("/", "\\")) or (len(name) > 1 and name[1] == ":")
                or any(p == ".." for p in parts)):
            raise ValueError("update package has an unsafe path: %r" % name)
        rel = os.path.join(*[p for p in parts if p not in ("", ".")])
        target = os.path.realpath(os.path.join(out_real, rel))
        if target != out_real and not target.startswith(out_real + os.sep):
            raise ValueError("update package path escapes the target folder: %r" % name)
        key = rel.lower()
        if key in seen:
            raise ValueError("update package has a duplicate entry: %r" % name)
        seen.add(key)
        if info.create_system == 3:            # unix entry: only dirs and regular files
            mode = (info.external_attr >> 16) & 0xFFFF
            # many zips carry permission bits with no file-type bits; only judge typed entries
            if stat.S_IFMT(mode) and not (stat.S_ISDIR(mode) or stat.S_ISREG(mode)):
                raise ValueError("update package has a link/special entry: %r" % name)
        plan.append((info, target))
    total = sum(i.file_size for i, _ in plan) or 1
    done = 0
    for info, target in plan:
        if info.is_dir():
            os.makedirs(target, exist_ok=True)
            continue
        parent = os.path.dirname(target)
        # a pre-existing symlinked folder inside out_dir must not redirect the write
        if os.path.realpath(parent) != parent and not os.path.realpath(parent).startswith(out_real + os.sep):
            raise ValueError("update package path escapes the target folder: %r" % info.filename)
        os.makedirs(parent, exist_ok=True)
        if os.path.islink(target):
            os.remove(target)
        with zf.open(info) as src, open(target, "wb") as dst:
            shutil.copyfileobj(src, dst, 65536)
        done += info.file_size
        if progress_cb:
            progress_cb(done, total)
    return out_dir

def _extract_update(zip_path):
    """Unpack the package next to the app and return the folder that holds NAB.exe."""
    import zipfile, shutil
    out = os.path.join(os.path.dirname(zip_path), "new")
    if os.path.islink(out):
        os.remove(out)
    elif os.path.isdir(out):
        shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        if z.testzip() is not None:
            raise ValueError("update package is damaged")
        _safe_extract_zip(z, out)
    root = out
    if not os.path.exists(os.path.join(root, "NAB.exe")):
        subs = [x for x in os.listdir(out) if os.path.isdir(os.path.join(out, x))]
        if len(subs) == 1 and os.path.exists(os.path.join(out, subs[0], "NAB.exe")):
            root = os.path.join(out, subs[0])
    if not os.path.exists(os.path.join(root, "NAB.exe")) or not os.path.isdir(os.path.join(root, "_internal")):
        raise ValueError("update package is incomplete (NAB.exe / _internal missing)")
    return root

def _apply_update_and_restart(current_exe, new_path):
    """Unpack the downloaded package, then start a copy of nab_updater.exe (from the
    temp folder, so it can replace itself too) and exit. The helper waits for NAB to
    close, swaps the files, and reopens NAB. Needed because Windows locks running files."""
    import shutil, tempfile
    app_dir = os.path.dirname(current_exe)
    try:
        if str(new_path).lower().endswith(".zip"):
            new_dir = _extract_update(new_path)
        else:
            new_dir = new_path            # legacy single-file update
        src = os.path.join(app_dir, "nab_updater.exe")
        if not os.path.exists(src):
            logging.error("nab_updater.exe not found at: " + src)
            return False
        run = os.path.join(tempfile.gettempdir(), "NAB_updater_run.exe")
        shutil.copy2(src, run)
        pid = str(os.getpid())
        subprocess.Popen([run, app_dir if os.path.isdir(new_dir) else current_exe, new_dir, pid])
        time.sleep(0.3)
        sys.exit(0)
    except SystemExit:
        raise
    except Exception as e:
        logging.error("_apply_update_and_restart: " + str(e))
        return False


_hb_extra = {}      # filled by the running app: {"owner": "1", "user": "...", "authorized": "1"}


def _cloud_heartbeat_post(app_version):
    """POST heartbeat to cloud bot (kept for Telegram bot commands)."""
    cloud_url = _get_cloud_url()
    if not cloud_url:
        return []
    try:
        data = _urllib_parse.urlencode(dict({"pc": PC_NAME, "version": app_version}, **_hb_extra)).encode()
        try:
            import nab_remote
            hdr = nab_remote.sign_headers(PC_NAME)
        except Exception:
            hdr = {}
        req  = _urllib_req.Request(f"{cloud_url}/heartbeat", data=data, method="POST", headers=hdr)
        resp = _urllib_req.urlopen(req, context=_SSL_CTX, timeout=10)
        return json.loads(resp.read().decode()).get("commands", [])
    except Exception as e:
        logging.error(f"_cloud_heartbeat_post: {e}")
        return []

# ─────────────────────────────────────────────
# ACCESS LOG & BLOCKED PC MANAGEMENT
# ─────────────────────────────────────────────
