import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import nab_pull


def _w(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)


def test_pull_copies_structure_and_skips_duplicates(tmp_path):
    src, dst = tmp_path / "shared", tmp_path / "Monitoring"
    _w(src / "2027/January/02-01-2027/Telecom/GP/a.jpg", b"aaa")
    _w(src / "2027/January/02-01-2027/BAT/b.png", b"bbb")
    _w(src / "notes.txt", b"ignore")
    _w(dst / "2027/January/02-01-2027/Other/a-copy.jpg", b"aaa")  # same hash elsewhere
    seen = []
    r = nab_pull.pull_clips(str(src), str(dst), progress=lambda i, t, rel, rep: seen.append(i))
    assert r["ok"] and r["total"] == 2 and r["copied"] == 1 and r["skipped"] == 1
    assert (dst / "2027/January/02-01-2027/BAT/b.png").read_bytes() == b"bbb"
    assert seen == [1, 2]
    r2 = nab_pull.pull_clips(str(src), str(dst))
    assert r2["copied"] == 0 and r2["skipped"] == 2


def test_pull_same_name_different_content_renames(tmp_path):
    src, dst = tmp_path / "s", tmp_path / "d"
    _w(src / "Cat/a.jpg", b"new")
    _w(dst / "Cat/a.jpg", b"old")
    r = nab_pull.pull_clips(str(src), str(dst))
    assert r["copied"] == 1 and r["renamed"] == 1
    assert (dst / "Cat/a.jpg").read_bytes() == b"old"
    assert (dst / "Cat/a_2.jpg").read_bytes() == b"new"


def test_pull_rejects_bad_folders(tmp_path):
    assert not nab_pull.pull_clips("", str(tmp_path))["ok"]
    assert not nab_pull.pull_clips(str(tmp_path / "nope"), str(tmp_path))["ok"]
    assert not nab_pull.pull_clips(str(tmp_path), str(tmp_path / "in"))["ok"]
