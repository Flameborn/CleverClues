"""Clue data (extracted from the original app) and the persistent save file."""

from __future__ import annotations

import functools
import json
import locale
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

from . import speech

PKG_DIR = Path(__file__).resolve().parent


def resource(*parts: str) -> Path:
    return PKG_DIR.joinpath(*parts)


@dataclass(frozen=True)
class Clue:
    id: str
    texts: dict  # locale -> clue text
    answers: dict  # locale -> upper-case answer

    def clue(self, loc: str) -> str:
        return self.texts.get(loc) or self.texts["en_GB"]

    def answer(self, loc: str) -> str:
        return self.answers.get(loc) or self.answers["en_GB"]


@dataclass(frozen=True)
class WordList:
    key: str
    names: dict
    length: int
    clues: tuple
    section_id: str = ""
    builtin: bool = True  # False for a pack made in the clue editor
    edited: bool = False  # a built-in pack changed in the clue editor

    def name(self, loc: str) -> str:
        return self.names.get(loc) or self.names["en_GB"]


@dataclass(frozen=True)
class Section:
    title: str
    lists: tuple  # of WordList
    id: str = ""
    builtin: bool = True  # False for a category made in the clue editor


@functools.lru_cache(maxsize=4)
def _load_builtin(path: str) -> dict:
    return json.loads(Path(path).read_text("utf-8"))


def builtin_raw(path: Path | None = None) -> dict:
    """The parsed built-in clue data (read once and cached)."""
    return _load_builtin(str(path or resource("data", "clues.json")))


def builtin_section_titles() -> list[str]:
    return [s["title"] for s in builtin_raw()["sections"]]


def builtin_pack_keys() -> set[str]:
    return set(builtin_raw()["lists"])


class ClueBank:
    """Built-in clues, with the user's edits and custom packs applied."""

    def __init__(self, path: Path | None = None, custom=None) -> None:
        raw = builtin_raw(path)
        self.custom = custom
        self.base_lists: dict[str, WordList] = {}
        for key, wl in raw["lists"].items():
            clues = tuple(Clue(c["id"], c["clue"], c["answer"]) for c in wl["clues"])
            self.base_lists[key] = WordList(key, wl["name"], wl["length"], clues)
        self._base_sections = [(s["title"], tuple(s["lists"])) for s in raw["sections"]]
        self.lists: dict[str, WordList] = {}
        self.sections: tuple = ()
        self.build()

    @property
    def builtin_keys(self) -> set[str]:
        return set(self.base_lists)

    @staticmethod
    def _custom_wordlist(pack, section_id: str, builtin: bool) -> WordList:
        return WordList(pack.key, pack.names(), pack.length, tuple(pack.clues),
                        section_id, builtin, False)

    def build(self) -> None:
        """(Re)build the merged sections from the built-in data and custom packs."""
        self.lists = {}
        sections = []
        for title, keys in self._base_sections:
            section_id = f"builtin:{title}"
            lists = []
            for key in keys:
                base = self.base_lists[key]
                override = self.custom.override(key) if self.custom else None
                if override is None:
                    wl = WordList(base.key, base.names, base.length, base.clues,
                                  section_id, True, False)
                else:
                    wl = WordList(key, override.names(), override.length,
                                  tuple(override.clues), section_id, True, True)
                self.lists[key] = wl
                lists.append(wl)
            if self.custom:
                for pack in self.custom.packs_in(section_id):
                    wl = self._custom_wordlist(pack, section_id, False)
                    self.lists[wl.key] = wl
                    lists.append(wl)
            sections.append(Section(title, tuple(lists), section_id, True))
        if self.custom:
            for category in self.custom.categories:
                lists = [self._custom_wordlist(pack, category["id"], False)
                         for pack in self.custom.packs_in(category["id"])]
                for wl in lists:
                    self.lists[wl.key] = wl
                sections.append(Section(category["title"], tuple(lists),
                                        category["id"], False))
        self.sections = tuple(sections)

    @property
    def total(self) -> int:
        return sum(len(wl.clues) for wl in self.lists.values())

    def unsolved(self, solved: set) -> int:
        """Clues still to solve. Solved ids of packs that are gone don't count."""
        return sum(1 for wl in self.lists.values() for c in wl.clues if c.id not in solved)


def default_variant() -> str:
    """US spelling for US locales, otherwise UK (the original's two variants)."""
    try:
        loc = locale.getlocale()[0] or os.environ.get("LANG", "")
    except ValueError:
        loc = ""
    return "en_US" if loc and ("US" in loc or "United States" in loc) else "en_GB"


def save_dir() -> Path:
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "Clever Clues"


@dataclass
class Settings:
    sounds: bool = True
    variant: str = field(default_factory=default_variant)
    tile_alphabetically: bool = False
    speech_mode: str = speech.ALWAYS
    grid_flick: bool = False  # letter grid: skip blanks and wrap (VoiceOver flick style)
    show_solved: bool = False  # games list header: solved count vs clues left
    check_updates: bool = True  # look for game and community pack updates at start


class Store:
    """Solved clues and settings, saved as JSON in the user's data folder."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or save_dir() / "save.json"
        self.solved: set[str] = set()
        self.settings = Settings()
        self.load()

    def load(self) -> None:
        try:
            raw = json.loads(self.path.read_text("utf-8"))
        except (OSError, ValueError):
            return
        self.solved = set(raw.get("solved", []))
        for k, v in raw.get("settings", {}).items():
            if hasattr(self.settings, k) and isinstance(v, type(getattr(self.settings, k))):
                setattr(self.settings, k, v)
        if self.settings.variant not in ("en_US", "en_GB"):
            self.settings.variant = default_variant()
        if self.settings.speech_mode not in speech.MODES:
            self.settings.speech_mode = speech.ALWAYS

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(
                {"solved": sorted(self.solved), "settings": vars(self.settings)},
                indent=1,
            ),
            "utf-8",
        )
        os.replace(tmp, self.path)

    def solved_in(self, wl: WordList) -> int:
        return sum(1 for c in wl.clues if c.id in self.solved)

    def mark_solved(self, clue: Clue) -> None:
        self.solved.add(clue.id)
        self.save()

    def reset(self) -> None:
        self.solved.clear()
        self.save()
