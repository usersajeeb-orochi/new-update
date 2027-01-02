"""No emoji anywhere in NAB source: UI, toasts and dialogs use SVG icons
(nab_ui/icons.js) or plain text. Guards against emoji creeping back in."""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EMOJI = re.compile(
    "[\U0001F000-\U0001FAFF\u2300-\u23FF\u2600-\u27BF\u2B00-\u2BFF\uFE0F]"
)
EXTS = (".py", ".js", ".html", ".css", ".txt", ".md", ".pyw", ".json", ".bat")


def test_no_emoji_in_source():
    bad = []
    for root, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for name in files:
            if not name.endswith(EXTS):
                continue
            path = os.path.join(root, name)
            with open(path, encoding="utf-8", errors="ignore") as fh:
                found = EMOJI.findall(fh.read())
            if found:
                bad.append((os.path.relpath(path, ROOT), "".join(sorted(set(found)))))
    assert not bad, f"emoji found in source: {bad}"


def test_icons_js_has_generic_fallback():
    with open(os.path.join(ROOT, "nab_ui", "icons.js"), encoding="utf-8") as fh:
        src = fh.read()
    assert "GEN" in src and "ICONS" in src
