"""Check clue pack files, as the game would load them.

    uv run python tools/validate_packs.py packs/*.json

Used by the pull request check for packs/: exits non-zero and explains why if
a file wouldn't load in the game.
"""

import json
import shutil
import sys
import tempfile
from pathlib import Path

from cleverclues.custom import CustomClues, kind_of


def main(paths: list[str]) -> int:
    failed = 0
    for name in paths:
        path = Path(name)
        if path.suffix != ".json":
            continue
        try:
            raw = json.loads(path.read_text("utf-8"))
        except (OSError, ValueError) as e:
            print(f"::error file={path}::not valid JSON: {e}")
            failed += 1
            continue
        if kind_of(raw) is None:
            print(f"::error file={path}::not a Clever Clues clue pack or category")
            failed += 1
            continue
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "packs"
            folder.mkdir()
            shutil.copy(path, folder)
            store = CustomClues(folder)
        if store.problems:
            for problem in store.problems:
                print(f"::error file={path}::{problem}")
            failed += 1
        elif not store.packs and kind_of(raw) == "cleverclues.pack":
            print(f"::error file={path}::no clue pack could be read")
            failed += 1
        else:
            clues = sum(len(p.clues) for p in store.packs.values())
            print(f"ok {path.name}: {len(store.packs)} pack(s), {clues} clues")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
