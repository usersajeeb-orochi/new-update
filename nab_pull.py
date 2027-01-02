# nab_pull.py — one-click pull of teammate clips from a shared folder.
# Source is any folder the PC can see: Google Drive for Desktop, OneDrive,
# a network share, or a plain folder. Copies new clip images into the local
# Monitoring folder preserving structure; duplicates skipped by content hash
# (anywhere in the destination) and by identical path+hash.
import hashlib
import os
import shutil

CLIP_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def _hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _inside(child, parent):
    child, parent = os.path.realpath(child), os.path.realpath(parent)
    return child == parent or child.startswith(parent + os.sep)


def _free_name(dest):
    if not os.path.exists(dest):
        return dest
    stem, ext = os.path.splitext(dest)
    n = 2
    while os.path.exists(f"{stem}_{n}{ext}"):
        n += 1
    return f"{stem}_{n}{ext}"


def pull_clips(source, dest, progress=None):
    """Copy new clips source -> dest. Returns report dict."""
    source = os.path.expandvars(os.path.expanduser((source or "").strip()))
    dest = os.path.expandvars(os.path.expanduser((dest or "").strip()))
    if not source:
        return {"ok": False, "error": "Set the shared team folder first."}
    if not os.path.isdir(source):
        return {"ok": False, "error": f"Shared folder not found: {source}"}
    if not dest:
        return {"ok": False, "error": "No local Monitoring folder set."}
    if _inside(dest, source) or _inside(source, dest):
        return {"ok": False, "error": "Shared folder and Monitoring folder must be separate (neither inside the other)."}
    os.makedirs(dest, exist_ok=True)

    # Index destination hashes once so a clip already filed under another
    # category is still recognised as a duplicate.
    known = set()
    for root, _dirs, files in os.walk(dest):
        for name in files:
            if os.path.splitext(name)[1].lower() in CLIP_EXTS:
                try:
                    known.add(_hash(os.path.join(root, name)))
                except OSError:
                    pass

    todo = []
    for root, dirs, files in os.walk(source):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for name in sorted(files):
            if os.path.splitext(name)[1].lower() in CLIP_EXTS:
                todo.append(os.path.join(root, name))

    report = {"ok": True, "source": source, "dest": dest, "total": len(todo),
              "copied": 0, "skipped": 0, "renamed": 0, "failed": 0, "errors": []}
    for i, src in enumerate(todo, 1):
        rel = os.path.relpath(src, source)
        try:
            digest = _hash(src)
            if digest in known:
                report["skipped"] += 1
            else:
                target = os.path.join(dest, rel)
                os.makedirs(os.path.dirname(target), exist_ok=True)
                final = _free_name(target)
                if final != target:
                    report["renamed"] += 1
                tmp = final + ".pulltmp"
                shutil.copy2(src, tmp)
                os.replace(tmp, final)
                known.add(digest)
                report["copied"] += 1
        except Exception as e:  # keep pulling the rest
            report["failed"] += 1
            if len(report["errors"]) < 10:
                report["errors"].append(f"{rel}: {e}")
        if progress:
            progress(i, len(todo), rel, dict(report))
    return report
