"""Extract game data and assets from the original Clever Clues IPA.

Usage::

    uv run python tools/extract_assets.py path/to/552781624_1.3.6.zip

Writes ``src/cleverclues/data/clues.json`` and the converted images/sounds in
``src/cleverclues/assets``. The outputs are checked in, so this only needs to
be re-run if the extraction logic changes.
"""

from __future__ import annotations

import json
import plistlib
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import cgbi  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "src" / "cleverclues"
APP = "Payload/CleverClues.app/"

SOUNDS = ["correct.aiff", "star.aiff", "tap.aiff"]
ICON = "AppIcon76x76@2x~ipad.png"


def build_data(z: zipfile.ZipFile) -> dict:
    def plist(name: str):
        return plistlib.loads(z.read(APP + name))

    names = {n[len(APP):] for n in z.namelist() if n.startswith(APP)}

    # Map list keys -> word files and display names via every product plist.
    files_for: dict[str, list[str]] = {}
    meta: dict[str, dict] = {}
    for n in sorted(names):
        if not re.fullmatch(r"product-[a-z]+\d*\.plist", n):
            continue
        d = plist(n)
        if not isinstance(d, dict) or "wordfiles" not in d:
            continue
        for wf in d["wordfiles"]:
            files_for.setdefault(wf["listkey"], []).append(wf["file"])
        for wl in d["wordlists"]:
            meta[wl["key"]] = {
                "name": wl["localizedNames"],
                "length": wl["numberofletters"],
            }

    lists = {}
    for key, files in files_for.items():
        clues = []
        for f in sorted(files):
            for i, e in enumerate(plist(f + ".plist")):
                clues.append(
                    {
                        "id": f"{f}#{i}",
                        "clue": e["clue"],
                        "answer": {k: v.upper() for k, v in e["answer"].items()},
                    }
                )
        lists[key] = {**meta[key], "clues": clues}

    sections = []
    for sec in plist("games-list-sections.plist"):
        ((title, keys),) = sec.items()
        sections.append({"title": title, "lists": keys})
    return {"sections": sections, "lists": lists}


def wanted_images(names: set[str]) -> list[str]:
    """Pick the highest resolution iPhone variant of every image."""
    out = []
    for n in sorted(names):
        if "/" in n or not n.endswith(".png") or n.startswith(("AppIcon", "LaunchImage")):
            continue
        if "ipad" in n.lower() or n.endswith("@2x.png"):
            continue
        hi = n[:-4] + "@2x.png"
        out.append(hi if hi in names else n)
    return out


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    with zipfile.ZipFile(argv[1]) as z:
        names = {n[len(APP):] for n in z.namelist() if n.startswith(APP)}
        data = build_data(z)
        out = PKG / "data" / "clues.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
        total = sum(len(v["clues"]) for v in data["lists"].values())
        print(f"wrote {out} ({total} clues, {len(data['lists'])} lists)")

        img = PKG / "assets" / "images"
        img.mkdir(parents=True, exist_ok=True)
        for n in wanted_images(names):
            dest = img / n.replace("@2x", "")
            dest.write_bytes(cgbi.convert(z.read(APP + n)))
        (PKG / "assets" / "icon.png").write_bytes(cgbi.convert(z.read(APP + ICON)))
        snd = PKG / "assets" / "sounds"
        snd.mkdir(parents=True, exist_ok=True)
        for n in SOUNDS:
            (snd / n).write_bytes(z.read(APP + n))
        print(f"wrote images to {img} and sounds to {snd}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
