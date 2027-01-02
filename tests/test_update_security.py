"""Update-path security: no shipped GitHub token, asset-digest verification,
zip-slip-safe extraction, and an updater whose rollback/kill stay scoped to
this install. nab_update imports the GUI constants/telegram modules, so those
are stubbed just long enough to import it."""
import hashlib
import io
import json
import os
import re
import sys
import types
import zipfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def _import_nab_update():
    if "nab_update" in sys.modules:
        return sys.modules["nab_update"]
    stubs = {}
    if "nab_constants" not in sys.modules:
        m = types.ModuleType("nab_constants")
        m.APP_VERSION = "3.0.97"
        stubs["nab_constants"] = m
    if "nab_telegram" not in sys.modules:
        m = types.ModuleType("nab_telegram")
        m._SSL_CTX = None
        m.PC_NAME = "test-pc"
        m._get_cloud_url = lambda: ""
        stubs["nab_telegram"] = m
    sys.modules.update(stubs)
    try:
        import nab_update
        return nab_update
    finally:
        for name in stubs:            # don't leave stubs for other test modules
            sys.modules.pop(name, None)


U = _import_nab_update()
import nab_updater as UPD


def _src(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


# ───────────────────────────── token handling ─────────────────────────────

def test_no_hardcoded_github_token_anywhere_in_update_path():
    for name in ("nab_update.py", "nab_updater.py", "nab_engine_host.py"):
        src = _src(name)
        assert not re.search(r"(ghp|gho|ghs)_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}", src), name
        assert not re.search(r'GITHUB_TOKEN\s*=\s*["\']', src), name
    assert '"/IM"' not in _src("nab_updater.py")     # never kill by image name


def test_public_repo_sends_no_token_by_default(monkeypatch):
    monkeypatch.delenv("NAB_GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    assert "Authorization" not in U._github_headers("https://api.github.com/repos/x/y/releases/latest")


def test_env_token_only_goes_to_the_api_host(monkeypatch):
    monkeypatch.setenv("NAB_GITHUB_TOKEN", "env-only-value")
    api = U._github_headers("https://api.github.com/repos/x/y/releases/latest")
    assert api["Authorization"] == "Bearer env-only-value"
    for url in ("https://github.com/x/y/releases/download/v1/NAB_win.zip",
                "https://objects.githubusercontent.com/whatever",
                "https://evil.example/api.github.com"):
        assert "Authorization" not in U._github_headers(url), url


# ───────────────────────────── digest parsing ─────────────────────────────

def test_parse_asset_digest():
    h = "a" * 64
    assert U._parse_asset_digest("sha256:" + h) == ("sha256", h)
    assert U._parse_asset_digest(h.upper()) == ("sha256", h)
    assert U._parse_asset_digest("sha512:" + "b" * 128)[0] == "sha512"
    for bad in (None, "", "sha256:xyz", "md5:" + "c" * 32, "sha1:" + "d" * 40, 12345):
        assert U._parse_asset_digest(bad) is None, bad


# ───────────────────────────── release lookup ─────────────────────────────

class FakeResp:
    def __init__(self, body=b"", url="", headers=None):
        self._buf = io.BytesIO(body)
        self._url = url
        self.headers = headers or {}

    def read(self, n=-1):
        return self._buf.read(n)

    def geturl(self):
        return self._url


def _api_body(tag="v9.9.9", digest="sha256:" + "e" * 64, size=123456):
    return json.dumps({"tag_name": tag, "assets": [
        {"name": "other.txt", "browser_download_url": "https://example/other"},
        {"name": "NAB_win.zip", "browser_download_url": "https://example/NAB_win.zip",
         "digest": digest, "size": size},
        {"name": "NAB_entry.pyw", "browser_download_url": "https://example/NAB_win.zip",
         "digest": digest, "size": size},
    ]}).encode()


def test_release_info_carries_asset_digest_and_size(monkeypatch):
    monkeypatch.setattr(U, "_is_frozen", lambda: False)
    monkeypatch.setattr(U._urllib_req, "urlopen",
                        lambda req, **k: FakeResp(_api_body()))
    info = U._github_get_latest_release_info()
    assert info == {"version": "9.9.9", "url": "https://example/NAB_win.zip",
                    "digest": "sha256:" + "e" * 64, "size": 123456}
    assert U._github_get_latest_release() == ("9.9.9", "https://example/NAB_win.zip")


def test_frozen_check_stays_off_api_when_nothing_newer(monkeypatch):
    calls = []

    def fake(req, **k):
        calls.append(req.full_url)
        return FakeResp(url="https://github.com/x/y/releases/tag/v" + U.APP_VERSION)

    monkeypatch.setattr(U, "_is_frozen", lambda: True)
    monkeypatch.setattr(U._urllib_req, "urlopen", fake)
    info = U._github_get_latest_release_info()
    assert info["version"] == U.APP_VERSION and info["digest"] is None
    assert len(calls) == 1 and "api.github.com" not in calls[0]


def test_frozen_newer_release_fetches_digest_from_api(monkeypatch):
    def fake(req, **k):
        if "api.github.com" in req.full_url:
            return FakeResp(_api_body())
        return FakeResp(url="https://github.com/x/y/releases/tag/v9.9.9")

    monkeypatch.setattr(U, "_is_frozen", lambda: True)
    monkeypatch.setattr(U._urllib_req, "urlopen", fake)
    info = U._github_get_latest_release_info()
    assert info["digest"] == "sha256:" + "e" * 64 and info["size"] == 123456


def test_frozen_newer_release_survives_api_failure_unverified(monkeypatch):
    def fake(req, **k):
        if "api.github.com" in req.full_url:
            raise OSError("rate limited")
        return FakeResp(url="https://github.com/x/y/releases/tag/v9.9.9")

    monkeypatch.setattr(U, "_is_frozen", lambda: True)
    monkeypatch.setattr(U._urllib_req, "urlopen", fake)
    info = U._github_get_latest_release_info()
    assert info["version"] == "9.9.9" and info["url"].endswith("/v9.9.9/NAB_win.zip")
    assert info["digest"] is None


# ───────────────────────────── download verification ─────────────────────────────

PAYLOAD = b"NAB-update-payload" * 1000          # > 10000 bytes
DIGEST = "sha256:" + hashlib.sha256(PAYLOAD).hexdigest()


def _serve(monkeypatch, body=PAYLOAD):
    monkeypatch.setattr(U._urllib_req, "urlopen",
                        lambda req, **k: FakeResp(body, headers={"Content-Length": str(len(body))}))


def test_download_with_matching_digest_and_size(monkeypatch, tmp_path):
    _serve(monkeypatch)
    dest = str(tmp_path / "NAB_win.zip")
    ok, err = U._github_download_silently("https://example/NAB_win.zip", dest,
                                          expected_digest=DIGEST, expected_size=len(PAYLOAD))
    assert (ok, err) == (True, None)
    assert open(dest, "rb").read() == PAYLOAD
    assert not os.path.exists(dest + ".part")


def test_download_checksum_mismatch_keeps_existing_file(monkeypatch, tmp_path):
    _serve(monkeypatch, b"tampered" * 2000)
    dest = tmp_path / "NAB_win.zip"
    dest.write_bytes(b"previous good package")
    ok, err = U._github_download_silently("https://example/NAB_win.zip", str(dest),
                                          expected_digest=DIGEST)
    assert not ok and "Checksum mismatch" in err
    assert dest.read_bytes() == b"previous good package"
    assert not os.path.exists(str(dest) + ".part")


def test_download_size_mismatch_is_rejected(monkeypatch, tmp_path):
    _serve(monkeypatch)
    ok, err = U._github_download_silently("https://example/NAB_win.zip",
                                          str(tmp_path / "NAB_win.zip"),
                                          expected_size=len(PAYLOAD) + 1)
    assert not ok and "size" in err


def test_download_refuses_unusable_digest_without_fetching(monkeypatch, tmp_path):
    def boom(req, **k):
        raise AssertionError("must not fetch when the digest is unusable")

    monkeypatch.setattr(U._urllib_req, "urlopen", boom)
    ok, err = U._github_download_silently("https://example/NAB_win.zip",
                                          str(tmp_path / "NAB_win.zip"),
                                          expected_digest="md5:" + "c" * 32)
    assert not ok and "digest" in err


def test_download_without_digest_still_works(monkeypatch, tmp_path):
    _serve(monkeypatch)
    dest = str(tmp_path / "NAB_win.zip")
    ok, _ = U._github_download_silently("https://example/NAB_win.zip", dest)
    assert ok and open(dest, "rb").read() == PAYLOAD


# ───────────────────────────── zip-slip-safe extraction ─────────────────────────────

def _zip(tmp_path, members):
    path = tmp_path / "pkg.zip"
    with zipfile.ZipFile(path, "w") as z:
        for name, data in members:
            z.writestr(name, data)
    return str(path)


def test_safe_extract_normal_package(tmp_path):
    pkg = _zip(tmp_path, [("NAB.exe", b"exe"), ("_internal/lib.dll", b"dll")])
    out = tmp_path / "out"
    out.mkdir()
    seen = []
    with zipfile.ZipFile(pkg) as z:
        U._safe_extract_zip(z, str(out), progress_cb=lambda d, t: seen.append((d, t)))
    assert (out / "NAB.exe").read_bytes() == b"exe"
    assert (out / "_internal" / "lib.dll").read_bytes() == b"dll"
    assert seen and seen[-1][0] == seen[-1][1]


@pytest.mark.parametrize("evil", [
    "../evil.exe", "a/../../evil.exe", "/abs/evil.exe", "\\abs\\evil.exe",
    "C:/evil.exe", "C:\\evil.exe", "..\\evil.exe", "_internal/../../evil.exe",
])
def test_safe_extract_rejects_zip_slip(tmp_path, evil):
    pkg = _zip(tmp_path, [("NAB.exe", b"exe"), (evil, b"evil")])
    out = tmp_path / "out"
    out.mkdir()
    with zipfile.ZipFile(pkg) as z:
        with pytest.raises(ValueError):
            U._safe_extract_zip(z, str(out))
    assert list(out.iterdir()) == []            # validated before writing anything
    assert not (tmp_path / "evil.exe").exists()


def test_safe_extract_rejects_symlink_and_duplicates(tmp_path):
    pkg = tmp_path / "link.zip"
    with zipfile.ZipFile(pkg, "w") as z:
        info = zipfile.ZipInfo("link.dll")
        info.create_system = 3
        info.external_attr = 0o120777 << 16
        z.writestr(info, "/etc/passwd")
    out = tmp_path / "out"
    out.mkdir()
    with zipfile.ZipFile(pkg) as z:
        with pytest.raises(ValueError):
            U._safe_extract_zip(z, str(out))

    dup = _zip(tmp_path, [("NAB.exe", b"one"), ("nab.EXE", b"two")])
    with zipfile.ZipFile(dup) as z:
        with pytest.raises(ValueError):
            U._safe_extract_zip(z, str(out))


def test_extract_update_rejects_slip_package(tmp_path):
    pkg = _zip(tmp_path, [("NAB.exe", b"exe"), ("_internal/x", b"x"), ("../evil", b"e")])
    with pytest.raises(ValueError):
        U._extract_update(pkg)
    assert not (tmp_path / "evil").exists()


# ───────────────────────────── updater swap / rollback ─────────────────────────────

@pytest.fixture
def install(tmp_path):
    app = tmp_path / "app"
    new = tmp_path / "new"
    (app / "_internal").mkdir(parents=True)
    (new / "_internal").mkdir(parents=True)
    (app / "NAB.exe").write_bytes(b"old exe")
    (app / "_internal" / "lib.dll").write_bytes(b"old dll")
    (app / "keep.txt").write_bytes(b"user file")
    (new / "NAB.exe").write_bytes(b"new exe")
    (new / "_internal" / "lib.dll").write_bytes(b"new dll")
    (new / "added.txt").write_bytes(b"brand new")
    return app, new


def test_swap_then_restore_round_trip(install):
    app, new = install
    assert UPD.swap_folder(str(app), str(new))
    assert (app / "NAB.exe").read_bytes() == b"new exe"
    assert (app / "added.txt").exists() and (app / "keep.txt").exists()
    assert UPD.restore_old(str(app))
    assert (app / "NAB.exe").read_bytes() == b"old exe"
    assert (app / "_internal" / "lib.dll").read_bytes() == b"old dll"
    assert not (app / "added.txt").exists()     # added by the update, removed again
    assert (app / "keep.txt").read_bytes() == b"user file"
    assert not (app / "_old").exists() and not (app / "_failed").exists()


@pytest.mark.parametrize("reserved", ["_old", "_update", "update_ok.flag"])
def test_swap_refuses_reserved_names_without_touching_install(install, reserved):
    app, new = install
    (new / reserved).mkdir(exist_ok=True) if "." not in reserved else (new / reserved).write_bytes(b"x")
    assert not UPD.swap_folder(str(app), str(new))
    assert (app / "NAB.exe").read_bytes() == b"old exe"
    assert not (app / "added.txt").exists()


def test_swap_failure_rolls_back_exactly(install, monkeypatch):
    app, new = install
    monkeypatch.setattr(UPD, "retry", lambda fn, **k: fn())
    real_move = UPD.shutil.move

    def flaky_move(src, dst):
        if os.path.basename(src) == "added.txt":
            raise OSError("disk full")
        return real_move(src, dst)

    monkeypatch.setattr(UPD.shutil, "move", flaky_move)
    assert not UPD.swap_folder(str(app), str(new))
    assert (app / "NAB.exe").read_bytes() == b"old exe"
    assert (app / "_internal" / "lib.dll").read_bytes() == b"old dll"
    assert not (app / "added.txt").exists()
    assert (app / "keep.txt").read_bytes() == b"user file"


def test_restore_failure_puts_new_version_back(install, monkeypatch):
    app, new = install
    assert UPD.swap_folder(str(app), str(new))
    monkeypatch.setattr(UPD, "retry", lambda fn, **k: fn())
    real_replace = os.replace

    def flaky_replace(src, dst):
        if os.path.basename(os.path.dirname(src)) == "_old" and os.path.basename(src) == "_internal":
            raise OSError("locked")
        return real_replace(src, dst)

    monkeypatch.setattr(os, "replace", flaky_replace)
    assert not UPD.restore_old(str(app))
    # never half-mixed: the (broken but complete) new version is back in place
    assert (app / "NAB.exe").read_bytes() == b"new exe"
    assert (app / "_internal" / "lib.dll").read_bytes() == b"new dll"
    assert (app / "added.txt").exists()


# ───────────────────────────── kill scope ─────────────────────────────

def test_processes_in_dir_scopes_to_this_install(tmp_path):
    app = str(tmp_path / "app")
    procs = [(1, os.path.join(app, "NAB.exe")),
             (2, os.path.join(str(tmp_path / "other"), "NAB.exe")),
             (3, os.path.join(app, "_internal", "helper.exe")),
             (4, None),
             (os.getpid(), os.path.join(app, "NAB.exe"))]
    assert UPD.processes_in_dir(app, procs) == [1, 3]


def test_kill_only_this_install_and_started_tree(tmp_path):
    app = str(tmp_path / "app")
    state = {"procs": [(111, os.path.join(app, "NAB.exe")),
                       (222, os.path.join(str(tmp_path / "other"), "NAB.exe")),
                       (333, os.path.join(app, "NAB_Launcher.exe"))]}
    killed = []

    def runner(pid):
        killed.append(pid)
        state["procs"] = [(p, e) for p, e in state["procs"] if p != pid]

    ok = UPD.kill_app_processes(app, started_pid=444, timeout=5,
                                lister=lambda: list(state["procs"]), runner=runner,
                                alive=lambda pid: pid == 444 and 444 not in killed)
    assert ok
    assert sorted(killed) == [111, 333, 444]
    assert 222 not in killed                    # another install's NAB.exe untouched


def test_kill_spares_reused_started_pid(tmp_path):
    app = str(tmp_path / "app")
    other = os.path.join(str(tmp_path / "other"), "NAB.exe")
    killed = []
    ok = UPD.kill_app_processes(app, started_pid=222, timeout=5,
                                lister=lambda: [(222, other)],
                                runner=killed.append, alive=lambda pid: True)
    assert ok and killed == []                  # pid reused by another install


def test_wait_result_alive():
    assert UPD._wait_result_alive(0x102)        # WAIT_TIMEOUT: still running
    assert not UPD._wait_result_alive(0)        # WAIT_OBJECT_0: exited
    assert not UPD._wait_result_alive(0xFFFFFFFF)   # WAIT_FAILED
