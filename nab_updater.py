"""nab_updater.exe - NAB update helper (one-folder install).
Called by NAB:  nab_updater.exe <app_dir> <new_dir> <nab_pid>
  app_dir  the install folder (NAB.exe, NAB_Launcher.exe, _internal, ...)
  new_dir  the unpacked new version (same layout)
Waits for NAB to exit, swaps the files with a rollback copy, reopens NAB.
If the new version never reports a good start, only processes running from
this install folder are stopped and the old files are put back.
Legacy single-file mode (<current_exe> <new_exe> <pid>) is still understood.
Build: pyinstaller --onefile --noconsole --name nab_updater nab_updater.py
"""
import sys, os, time, json, subprocess, shutil, ctypes, datetime

LOGDIR = [None]
MANIFEST = "_nab_manifest.json"
# Names the updater itself owns inside app_dir. A package containing one of these
# is malformed/hostile (e.g. "_update" holds the unpacked package being swapped in,
# "_old" is the rollback copy) and must never be swapped over the real thing.
RESERVED_NAMES = {"_old", "_update", "_failed", "update_ok.flag", "nab_update.log"}

def log(msg):
    try:
        with open(os.path.join(LOGDIR[0] or os.path.dirname(sys.executable), "nab_update.log"), "a", encoding="utf-8") as f:
            f.write(datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S") + " " + msg + "\n")
    except Exception:
        pass

def _wait_result_alive(result):
    """WaitForSingleObject: WAIT_TIMEOUT (0x102) = still running, WAIT_OBJECT_0 (0) =
    exited, WAIT_FAILED (0xFFFFFFFF) = bad handle, i.e. not a live process we can wait on."""
    return result == 0x00000102

def pid_alive(pid):
    if not pid or pid <= 0 or os.name != "nt":
        return False
    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.OpenProcess.restype = ctypes.c_void_p
        h = kernel32.OpenProcess(0x00100000, False, pid)   # SYNCHRONIZE
        if not h:
            return False
        try:
            return _wait_result_alive(kernel32.WaitForSingleObject(ctypes.c_void_p(h), 0))
        finally:
            kernel32.CloseHandle(ctypes.c_void_p(h))
    except Exception:
        return False

def wait_pid(pid, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        if not pid_alive(pid):
            return True
        time.sleep(0.25)
    return not pid_alive(pid)

def retry(fn, tries=40, delay=0.5):
    """Files can stay locked for a moment after NAB closes (antivirus, child processes)."""
    last = None
    for _ in range(tries):
        try:
            return fn()
        except Exception as e:
            last = e
            time.sleep(delay)
    raise last

def rm(path):
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path, ignore_errors=True)
    elif os.path.lexists(path):
        try:
            os.remove(path)
        except Exception:
            pass

def rm_strict(path):
    """rm() that raises if the path is still there afterwards. Rollback/restore use this:
    silently leaving a new file in place and then failing to move the old one back is how
    an install ends up half new, half old."""
    if not os.path.lexists(path):
        return
    def _once():
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)
        else:
            os.remove(path)
    retry(_once)
    if os.path.lexists(path):
        raise OSError("could not remove " + path)

# ───────────────────────────── process scope ─────────────────────────────
# Rollback must stop the broken new version, but ONLY this install's processes.
# "taskkill /IM NAB.exe" would also kill another copy of NAB (other folder/user)
# that has nothing to do with this update.

def _norm(path):
    return os.path.normcase(os.path.abspath(path)) if path else ""

def _is_under(path, folder):
    p, f = _norm(path), _norm(folder)
    return bool(p and f) and (p == f or p.startswith(f + os.sep))

def processes_in_dir(app_dir, procs):
    """Pids from [(pid, exe_path), ...] whose executable lives inside app_dir."""
    return [pid for pid, exe in procs
            if pid and pid != os.getpid() and exe and _is_under(exe, app_dir)]

def pid_exe_path(pid):
    """Full executable path for a pid (Windows), or None when it cannot be read."""
    if os.name != "nt" or not pid:
        return None
    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.OpenProcess.restype = ctypes.c_void_p
        h = kernel32.OpenProcess(0x1000, False, pid)       # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return None
        try:
            buf = ctypes.create_unicode_buffer(32768)
            size = ctypes.c_ulong(len(buf))
            if kernel32.QueryFullProcessImageNameW(ctypes.c_void_p(h), 0, buf, ctypes.byref(size)):
                return buf.value
            return None
        finally:
            kernel32.CloseHandle(ctypes.c_void_p(h))
    except Exception:
        return None

def list_processes():
    """[(pid, exe_path), ...] for running processes (Windows; [] elsewhere/on failure)."""
    if os.name != "nt":
        return []
    try:
        kernel32 = ctypes.windll.kernel32

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [("dwSize", ctypes.c_ulong), ("cntUsage", ctypes.c_ulong),
                        ("th32ProcessID", ctypes.c_ulong), ("th32DefaultHeapID", ctypes.c_size_t),
                        ("th32ModuleID", ctypes.c_ulong), ("cntThreads", ctypes.c_ulong),
                        ("th32ParentProcessID", ctypes.c_ulong), ("pcPriClassBase", ctypes.c_long),
                        ("dwFlags", ctypes.c_ulong), ("szExeFile", ctypes.c_wchar * 260)]

        kernel32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
        snap = kernel32.CreateToolhelp32Snapshot(0x00000002, 0)     # TH32CS_SNAPPROCESS
        if not snap or snap == ctypes.c_void_p(-1).value:
            return []
        pids = []
        try:
            entry = PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            ok = kernel32.Process32FirstW(ctypes.c_void_p(snap), ctypes.byref(entry))
            while ok:
                if entry.th32ProcessID:
                    pids.append(entry.th32ProcessID)
                ok = kernel32.Process32NextW(ctypes.c_void_p(snap), ctypes.byref(entry))
        finally:
            kernel32.CloseHandle(ctypes.c_void_p(snap))
        return [(pid, pid_exe_path(pid)) for pid in pids]
    except Exception:
        return []

def _taskkill(pid):
    flags = 0x08000000 if os.name == "nt" else 0            # CREATE_NO_WINDOW
    return subprocess.call(["taskkill", "/F", "/T", "/PID", str(pid)], creationflags=flags)

def kill_app_processes(app_dir, started_pid=None, timeout=10, lister=None, runner=None, alive=None):
    """Stop this install's processes: anything running from app_dir, plus the process
    tree we started (the launcher spawns NAB.exe, hence /T). Never image-name-wide.
    A started_pid whose executable is known to live elsewhere is left alone (the pid
    was reused after our process exited). Returns True when none are left."""
    lister = lister or list_processes
    runner = runner or _taskkill
    alive = alive or pid_alive

    def targets():
        procs = lister()
        found = set(processes_in_dir(app_dir, procs))
        if started_pid and started_pid != os.getpid() and alive(started_pid):
            exe = dict(procs).get(started_pid)
            if not exe or _is_under(exe, app_dir):
                found.add(started_pid)
        return found

    end = time.time() + timeout
    while True:
        found = targets()
        if not found:
            return True
        for pid in sorted(found):
            log("stopping pid %s (this install only)" % pid)
            try:
                runner(pid)
            except Exception as e:
                log("ERROR stopping pid %s: %r" % (pid, e))
        if time.time() >= end:
            return not targets()
        time.sleep(0.25)

# ───────────────────────────── swap / rollback ─────────────────────────────

def swap_folder(app_dir, new_dir):
    """Move every top-level item of the new version into app_dir; the old copy of each goes to
    app_dir\\_old first. Anything not in the new version (the user's own files) stays untouched.
    If a step fails everything is put back exactly as it was."""
    old = os.path.join(app_dir, "_old")
    names = sorted(os.listdir(new_dir))
    for name in names:                       # validate before touching the install
        if name.lower() in RESERVED_NAMES:
            log("ERROR: update package contains reserved name %r - refusing to swap" % name)
            return False
        if os.path.islink(os.path.join(new_dir, name)):
            log("ERROR: update package contains a link %r - refusing to swap" % name)
            return False
    try:
        rm_strict(old)                       # a stale backup must not mix with this one
        os.makedirs(old)
        done = []                            # [name, had_old, state] state: pending|backed_up|installed
        for name in names:
            done.append([name, os.path.lexists(os.path.join(app_dir, name)), "pending"])
        with open(os.path.join(old, MANIFEST), "w", encoding="utf-8") as f:
            json.dump({"added": [n for n, had, _ in done if not had],
                       "replaced": [n for n, had, _ in done if had]}, f)
    except Exception as e:
        log("ERROR preparing swap: %r" % (e,))
        return False
    try:
        for entry in done:
            name, had = entry[0], entry[1]
            dst = os.path.join(app_dir, name)
            if had:
                retry(lambda dst=dst, name=name: os.replace(dst, os.path.join(old, name)))
            entry[2] = "backed_up"           # from here dst is absent or (partially) new
            retry(lambda name=name, dst=dst: shutil.move(os.path.join(new_dir, name), dst))
            entry[2] = "installed"
        return True
    except Exception as e:
        log("ERROR during swap: %r - rolling back" % (e,))
        for name, had, state in reversed(done):
            if state == "pending":
                continue                     # never touched: the original is still in place
            dst = os.path.join(app_dir, name)
            try:
                rm_strict(dst)
                if had:
                    retry(lambda name=name, dst=dst: os.replace(os.path.join(old, name), dst))
            except Exception as e2:
                log("ROLLBACK problem for %s: %r" % (name, e2))
        return False

def restore_old(app_dir):
    """Put the _old copy back (the new version failed to start). Transactional like the
    swap: the current (new) files are first moved to _failed, then the old ones move in;
    if that fails the new files are put back, so the install is never left half-mixed.
    Items the update added (per the swap manifest) are removed again."""
    old = os.path.join(app_dir, "_old")
    failed = os.path.join(app_dir, "_failed")
    if not os.path.isdir(old):
        log("ERROR: no _old backup to restore from")
        return False
    added = []
    try:
        with open(os.path.join(old, MANIFEST), encoding="utf-8") as f:
            added = [n for n in json.load(f).get("added", [])
                     if isinstance(n, str) and n.lower() not in RESERVED_NAMES]
    except Exception:
        pass                                 # old-style backup: restore what is there
    names = [n for n in sorted(os.listdir(old))
             if n != MANIFEST and n.lower() not in RESERVED_NAMES]
    try:
        rm_strict(failed)
        os.makedirs(failed)
    except Exception as e:
        log("ERROR preparing restore: %r" % (e,))
        return False
    moved = []                               # [name, had_current, moved_to_failed]
    restored = []
    try:
        for name in names + [n for n in added if n not in names]:
            entry = [name, os.path.lexists(os.path.join(app_dir, name)), False]
            moved.append(entry)
            if entry[1]:
                retry(lambda name=name: os.replace(os.path.join(app_dir, name),
                                                   os.path.join(failed, name)))
                entry[2] = True
        for name in names:
            retry(lambda name=name: os.replace(os.path.join(old, name),
                                               os.path.join(app_dir, name)))
            restored.append(name)
    except Exception as e:
        log("ERROR during restore: %r - putting the new version back" % (e,))
        for name in reversed(restored):
            try:
                rm_strict(os.path.join(app_dir, name))
            except Exception as e2:
                log("RESTORE-ROLLBACK problem removing %s: %r" % (name, e2))
        for name, had, was_moved in reversed(moved):
            if not was_moved:
                continue
            try:
                rm_strict(os.path.join(app_dir, name))
                retry(lambda name=name: os.replace(os.path.join(failed, name),
                                                   os.path.join(app_dir, name)))
            except Exception as e2:
                log("RESTORE-ROLLBACK problem for %s: %r (kept in _failed)" % (name, e2))
        return False
    rm(failed)
    rm(old)
    return True

def start_app(app_dir):
    """Start NAB from app_dir; returns the Popen (so rollback can stop exactly that
    process tree) or None."""
    for exe in ("NAB_Launcher.exe", "NAB.exe"):
        p = os.path.join(app_dir, exe)
        if os.path.exists(p):
            try:
                proc = subprocess.Popen([p], cwd=app_dir)
                log("started %s (pid %s)" % (exe, proc.pid))
                return proc
            except Exception as e:
                log("ERROR start %s: %r" % (exe, e))
    return None

def main_folder(app_dir, new_dir, pid):
    LOGDIR[0] = app_dir
    log("Updater started (folder mode) pid=%s" % pid)
    if not os.path.exists(os.path.join(new_dir, "NAB.exe")):
        log("ERROR: new version incomplete: " + new_dir)
        start_app(app_dir)
        return 1
    if pid and not wait_pid(pid, 40):
        # NAB was told to close for the update and is hung. Stop only this install's
        # processes; if even that fails, do not swap files under a running app.
        log("WARNING: NAB did not exit in time, stopping this install's processes")
        kill_app_processes(app_dir, started_pid=pid, timeout=10)
        if pid_alive(pid):
            log("ERROR: NAB is still running - update aborted, old version left as is")
            return 1
    time.sleep(0.8)
    flag = os.path.join(app_dir, "update_ok.flag")
    rm(flag)
    ok = swap_folder(app_dir, new_dir)
    log("swap " + ("complete" if ok else "FAILED (old version kept)"))
    if not ok:
        start_app(app_dir)
        rm(os.path.join(app_dir, "_update"))
        return 1
    proc = start_app(app_dir)
    # the new version must report that it started. If it never does, go back to the old files
    # (this is only a safety net for a broken build; the update is still required).
    started_ok = False
    if proc is not None:
        end = time.time() + 75
        while time.time() < end:
            if os.path.exists(flag):
                started_ok = True
                break
            time.sleep(1)
        started_ok = started_ok or os.path.exists(flag)
    if started_ok:
        log("new version started fine")
        rm(os.path.join(app_dir, "_old"))
        rm(os.path.join(app_dir, "_update"))
        return 0
    log("ERROR: new version did not start - restoring the old version")
    kill_app_processes(app_dir, started_pid=proc.pid if proc else None, timeout=10)
    if restore_old(app_dir):
        log("old version restored")
    else:
        log("RESTORE FAILED - starting whatever version is in place")
    start_app(app_dir)
    return 1

def main_single(current, new, pid):
    d = os.path.dirname(current)
    LOGDIR[0] = d
    log("Updater started (single-file mode) pid=%s" % pid)
    if not os.path.exists(new):
        log("ERROR: new file missing: " + new)
        return 1
    if pid:
        if not wait_pid(pid, 30):
            kill_app_processes(d, started_pid=pid, timeout=10)
            if pid_alive(pid):
                log("ERROR: NAB is still running - update aborted")
                return 1
    else:
        time.sleep(2)
    time.sleep(0.5)
    old = current + ".old"
    try:
        rm_strict(old)
        os.rename(current, old)
        os.rename(new, current)
        log("Swap complete")
    except Exception as e:
        log("ERROR swap: " + str(e))
        try:
            if not os.path.exists(current) and os.path.exists(old):
                os.rename(old, current)
        except Exception:
            pass
        return 1
    time.sleep(0.3)
    try:
        subprocess.Popen([current])
        return 0
    except Exception as e:
        log("ERROR launch: " + str(e) + " - restoring the old file")
        try:
            rm_strict(current)
            os.rename(old, current)
            subprocess.Popen([current])
        except Exception as e2:
            log("RESTORE FAILED: %r" % (e2,))
        return 1

def main():
    if len(sys.argv) < 3:
        sys.exit(1)
    a, b = sys.argv[1], sys.argv[2]
    pid = int(sys.argv[3]) if len(sys.argv) >= 4 and sys.argv[3].isdigit() else 0
    if os.path.isdir(a) and os.path.isdir(b):
        sys.exit(main_folder(a, b, pid))
    sys.exit(main_single(a, b, pid))

if __name__ == "__main__":
    main()
