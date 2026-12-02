"""Custom clue packs: edits to built-in packs, and packs and categories you make.

Everything lives as plain JSON files in one folder, the *Clue Packs* folder in
the user's data folder (O on Choose a Game opens it). The game reads every
``.json`` file there, so sharing is just copying files: put a file someone gives
you into the folder and it shows up in Choose a Game, no importing needed. The
folder is scanned again whenever Choose a Game is shown or the window regains
focus.

There are two kinds of file:

* a **clue pack** (``"kind": "cleverclues.pack"``): one pack. If its ``key`` is a
  built-in pack's key it is an edited copy of that pack; otherwise it joins the
  category named by ``category`` (a built-in category or a custom one), or
  *Other Clue Packs* when it names none.
* a **category** (``"kind": "cleverclues.category"``): a custom category and all
  its clue packs, including no packs at all.

The editor writes changes straight back to the file a pack came from.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from .data import Clue, builtin_pack_keys, builtin_section_titles, save_dir

log = logging.getLogger(__name__)

VERSION = 1
LOCALES = ("en_GB", "en_US")
PACK_KIND = "cleverclues.pack"
CATEGORY_KIND = "cleverclues.category"
FOLDER_NAME = "Clue Packs"
OTHER_TITLE = "Other Clue Packs"


# ---------------------------------------------------------------------------
# Clue and answer helpers
# ---------------------------------------------------------------------------


def normalize_answer(text: str) -> str:
    """The form used for comparing answers: letters only, upper case."""
    return "".join(str(text).split()).upper()


def clue_answer(clue: Clue, loc: str) -> str:
    return clue.answers.get(loc) or clue.answers.get("en_GB") or ""


def other_locale(loc: str) -> str:
    return "en_US" if loc == "en_GB" else "en_GB"


def variant_name(loc: str) -> str:
    return "US" if loc == "en_US" else "UK"


def localized_values(loc: str, value: str, alternate: str | None = None) -> dict:
    """A clue or answer in both variants; ``alternate`` overrides the other one."""
    return {loc: value, other_locale(loc): value if alternate is None else alternate}


def duplicate_of(clues, answer: str, exclude_id: str | None = None) -> Clue | None:
    """Another clue in ``clues`` with the same answer, in any locale.

    Two clues with the same answer would both be solved by one guess whenever
    they appear together, so a pack must never contain both.
    """
    target = normalize_answer(answer)
    for clue in clues:
        if clue.id == exclude_id:
            continue
        if any(normalize_answer(a) == target for a in clue.answers.values()):
            return clue
    return None


def validate_answer(clues, answer: str, length: int, exclude_id: str | None = None,
                    loc: str = "en_GB") -> str | None:
    """A spoken problem with ``answer`` for a pack, or None if it is fine."""
    answer = normalize_answer(answer)
    if not answer:
        return "Type an answer."
    if not answer.isalpha():
        return "The answer can only contain letters."
    if len(answer) != length:
        return (f"The answer must be {length} letters. "
                f"This one is {len(answer)}.")
    other = duplicate_of(clues, answer, exclude_id)
    if other is not None:
        return (f"That answer is already used by the clue "
                f"{other.clue(loc)!r}. Choose a different answer.")
    return None


def validate_pack(pack: "Pack") -> str | None:
    """A short reason a pack read from a file can't be used, or None."""
    if not pack.name.strip():
        return "a clue pack has no name"
    if not 1 <= pack.length <= 30:
        return f"{pack.name} has an invalid answer length"
    ids = set()
    for i, clue in enumerate(pack.clues, 1):
        if not clue.texts or not any(t.strip() for t in clue.texts.values()):
            return f"clue {i} in {pack.name} has no clue text"
        answers = clue.answers or {}
        if not answers:
            return f"clue {i} in {pack.name} has no answer"
        for answer in answers.values():
            if len(answer) != pack.length:
                return (f"clue {i} in {pack.name} has a {len(answer)} letter answer; "
                        f"the pack uses {pack.length} letters")
            if not answer.isalpha():
                return f"clue {i} in {pack.name} uses something other than letters"
        if duplicate_of(pack.clues, clue_answer(clue, "en_GB"), clue.id):
            return f"{pack.name} uses the same answer for two clues"
        if clue.id in ids:
            return f"{pack.name} uses the same clue id twice"
        ids.add(clue.id)
    return None


# ---------------------------------------------------------------------------
# Pack model and JSON conversion
# ---------------------------------------------------------------------------


@dataclass
class Pack:
    key: str
    name: str
    length: int
    clues: list = field(default_factory=list)  # of Clue
    category: str | None = None  # section id; None = an edit of a built-in pack
    source: Path | None = None  # the file it was read from / is written to
    description: str = ""  # shown in Community Clue Packs
    author: str = ""  # GitHub name of whoever shared it

    def names(self) -> dict:
        return {loc: self.name for loc in LOCALES}


def _locale_dict(value) -> dict | None:
    if isinstance(value, str):
        text = value.strip()
        return {loc: text for loc in LOCALES} if text else None
    if isinstance(value, dict):
        out = {str(k): str(v).strip() for k, v in value.items()
               if isinstance(v, (str, int, float))}
        if "en_GB" not in out and "en_US" not in out:
            return None
        for loc in LOCALES:
            out.setdefault(loc, out.get("en_GB") or out.get("en_US"))
        return out
    return None


def clue_from_raw(raw, default_id: str | None = None) -> Clue | None:
    """A clue from JSON. ``default_id`` keeps progress for clues without an id."""
    if not isinstance(raw, dict):
        return None
    texts = _locale_dict(raw.get("clue"))
    answers = _locale_dict(raw.get("answer"))
    if not texts or not answers:
        return None
    answers = {k: normalize_answer(v) for k, v in answers.items()}
    clue_id = str(raw.get("id") or default_id or f"custom-{uuid.uuid4().hex[:10]}")
    return Clue(clue_id, texts, answers)


def clue_to_raw(clue: Clue) -> dict:
    return {"id": clue.id, "clue": dict(clue.texts), "answer": dict(clue.answers)}


def pack_from_raw(key: str, raw: dict) -> Pack | None:
    if not isinstance(raw, dict):
        return None
    try:
        length = int(raw.get("length", 0))
    except (TypeError, ValueError):
        return None
    items = raw.get("clues") if isinstance(raw.get("clues"), list) else []
    clues = [c for c in (clue_from_raw(x, f"{key}#{i}") for i, x in enumerate(items)) if c]
    name = str(raw.get("name") or "").strip()
    return Pack(key, name, length, clues, description=_text(raw.get("description")),
                author=_text(raw.get("author")))


def _text(value) -> str:
    return " ".join(value.split())[:300] if isinstance(value, str) else ""


def _about(obj) -> dict:
    """The optional description and author fields of a pack or category."""
    return {k: v for k, v in (("description", obj.description), ("author", obj.author)) if v}


def pack_to_raw(pack: Pack) -> dict:
    return {"key": pack.key, "name": pack.name, "length": pack.length, **_about(pack),
            "clues": [clue_to_raw(c) for c in pack.clues]}


def safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9 _()-]+", "", name).strip()
    return (cleaned or "clue pack")[:60]


def unique_name(taken: set[str], name: str) -> str:
    candidate = name.strip() or "Untitled"
    if candidate.casefold() not in taken:
        return candidate
    n = 2
    while f"{candidate} ({n})".casefold() in taken:
        n += 1
    return f"{candidate} ({n})"


def new_key() -> str:
    return f"custom-{uuid.uuid4().hex[:10]}"


def stable_key(path: Path, index: int) -> str:
    """A key for a pack whose file doesn't give one, stable while the file is."""
    digest = hashlib.sha1(f"{path.name}|{index}".encode()).hexdigest()[:10]
    return f"file-{digest}"


def kind_of(raw) -> str | None:
    if not isinstance(raw, dict):
        return None
    if raw.get("kind") == CATEGORY_KIND or ("packs" in raw and "title" in raw):
        return CATEGORY_KIND
    if raw.get("kind") == PACK_KIND or "clues" in raw:
        return PACK_KIND
    return None


EDITED_TITLE = "Edited Built-in Packs"


def describe_document(raw) -> str:
    """A short spoken description of a clue pack file's contents."""
    kind = kind_of(raw)
    if kind == CATEGORY_KIND:
        packs = raw.get("packs")
        n = len(packs) if isinstance(packs, list) else 0
        text = (f"Category, {raw.get('title') or 'untitled'}, "
                f"{n} clue pack{'s' if n != 1 else ''}")
    elif kind == PACK_KIND:
        clues = raw.get("clues")
        n = len(clues) if isinstance(clues, list) else 0
        where = raw.get("category")
        if raw.get("key") in builtin_pack_keys():
            where = "edited built-in pack"
        text = f"Clue pack, {raw.get('name') or 'untitled'}, {n} clue{'s' if n != 1 else ''}"
        if where:
            text = f"{text}, {where}"
    else:
        return "Not a Clever Clues file"
    if _text(raw.get("author")):
        text += f", by {_text(raw.get('author'))}"
    if _text(raw.get("description")):
        text += f". {_text(raw.get('description'))}"
    return text


def document_category(raw) -> str:
    """The category a shared file belongs under in Community Clue Packs."""
    kind = kind_of(raw)
    if kind == CATEGORY_KIND:
        return _text(raw.get("title")) or OTHER_TITLE
    if kind == PACK_KIND and raw.get("key") in builtin_pack_keys():
        return EDITED_TITLE
    return _text(raw.get("category")) if kind == PACK_KIND and _text(
        raw.get("category")) else OTHER_TITLE


def section_id_for(title: str) -> str:
    """The section a category title belongs to: built-in, or a custom one."""
    folded = title.casefold()
    for builtin in builtin_section_titles():
        if builtin.casefold() == folded:
            return f"builtin:{builtin}"
    return f"cat:{folded}"


def dumps(document: dict) -> str:
    return json.dumps(document, indent=1, ensure_ascii=False) + "\n"


# ---------------------------------------------------------------------------
# The folder store
# ---------------------------------------------------------------------------


@dataclass
class _CategoryFile:
    title: str
    path: Path
    keys: list  # pack keys, in file order
    description: str = ""
    author: str = ""


class CustomClues:
    def __init__(self, folder: Path | None = None) -> None:
        self.folder = Path(folder) if folder else save_dir() / FOLDER_NAME
        self.packs: dict[str, Pack] = {}
        self.categories: list[dict] = []  # custom categories: {"id", "title"}
        self.problems: list[str] = []  # files or packs that couldn't be used
        self._category_files: dict[str, _CategoryFile] = {}  # section id -> file
        self._signature = None
        self._migrate()
        self.load()

    # -- reading ------------------------------------------------------------

    def signature(self):
        try:
            return tuple(sorted((p.name, p.stat().st_mtime_ns, p.stat().st_size)
                                for p in self.folder.glob("*.json")))
        except OSError:
            return ()

    def reload_if_changed(self) -> bool:
        """Read the folder again if any file was added, changed or removed."""
        if self.signature() == self._signature:
            return False
        self.load()
        return True

    def load(self) -> None:
        self.packs, self.categories, self.problems = {}, [], []
        self._category_files = {}
        builtin_keys = builtin_pack_keys()
        titles: dict[str, str] = {}  # custom section id -> title
        try:
            files = sorted(self.folder.glob("*.json"), key=lambda p: p.name.casefold())
        except OSError:
            files = []
        for path in files:
            try:
                raw = json.loads(path.read_text("utf-8"))
            except (OSError, ValueError):
                self.problems.append(f"{path.name} could not be read")
                continue
            kind = kind_of(raw)
            if kind == CATEGORY_KIND:
                title = " ".join(str(raw.get("title") or "").split()) or path.stem
                section = section_id_for(title)
                if section in self._category_files:
                    other = self._category_files[section].path.name
                    self.problems.append(f"{path.name} repeats the category in {other}")
                    continue
                cat = _CategoryFile(title, path, [], _text(raw.get("description")),
                                    _text(raw.get("author")))
                self._category_files[section] = cat
                if not section.startswith("builtin:"):
                    titles.setdefault(section, title)
                items = raw.get("packs") if isinstance(raw.get("packs"), list) else []
                for i, praw in enumerate(items):
                    key = str(praw.get("key") or "") if isinstance(praw, dict) else ""
                    pack = self._add(path, key or stable_key(path, i), praw,
                                     section, builtin_keys)
                    if pack is not None:
                        cat.keys.append(pack.key)
            elif kind == PACK_KIND:
                key = str(raw.get("key") or "") or stable_key(path, 0)
                title = " ".join(str(raw.get("category") or "").split()) or OTHER_TITLE
                section = section_id_for(title)
                pack = self._add(path, key, raw, section, builtin_keys)
                if pack is not None and pack.category and not section.startswith("builtin:"):
                    titles.setdefault(section, title)
            else:
                self.problems.append(f"{path.name} is not a Clever Clues file")
        self.categories = [{"id": sid, "title": title}
                           for sid, title in sorted(titles.items(),
                                                    key=lambda kv: kv[1].casefold())]
        self._signature = self.signature()

    def _add(self, path: Path, key: str, raw, section: str,
             builtin_keys: set[str]) -> Pack | None:
        pack = pack_from_raw(key, raw)
        if pack is None:
            self.problems.append(f"{path.name} has an unreadable clue pack")
            return None
        problem = validate_pack(pack)
        if problem is not None:
            self.problems.append(f"{path.name}: {problem}")
            return None
        pack.source = path
        if key in builtin_keys:
            if self.override(key) is not None:
                self.problems.append(
                    f"{path.name} edits {pack.name}, which another file already edits")
                return None
            pack.category = None
        else:
            if key in self.packs:
                # A copied file: give the copy its own key and progress.
                suffix = hashlib.sha1(path.name.encode()).hexdigest()[:6]
                pack.key = f"{key}~{suffix}"
                pack.clues = [Clue(f"{c.id}~{suffix}", c.texts, c.answers)
                              for c in pack.clues]
            pack.category = section
        self.packs[pack.key] = pack
        return pack

    # -- queries ------------------------------------------------------------

    def override(self, key: str) -> Pack | None:
        pack = self.packs.get(key)
        return pack if pack is not None and pack.category is None else None

    def get(self, key: str) -> Pack | None:
        return self.packs.get(key)

    def packs_in(self, section_id: str) -> list[Pack]:
        packs = [p for p in self.packs.values() if p.category == section_id]
        cat = self._category_files.get(section_id)
        order = {k: i for i, k in enumerate(cat.keys)} if cat else {}
        return sorted(packs, key=lambda p: (p.key not in order, order.get(p.key, 0),
                                            p.name.casefold()))

    def category(self, category_id: str) -> dict | None:
        return next((c for c in self.categories if c["id"] == category_id), None)

    def section_title(self, section_id: str) -> str:
        if section_id.startswith("builtin:"):
            return section_id.split(":", 1)[1]
        category = self.category(section_id)
        return category["title"] if category else OTHER_TITLE

    def names_in(self, section_id: str) -> set[str]:
        return {p.name.casefold() for p in self.packs_in(section_id)}

    # -- writing ------------------------------------------------------------

    def _write(self, path: Path, document: dict) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(dumps(document), "utf-8")
        os.replace(tmp, path)

    def _new_path(self, name: str) -> Path:
        stem = safe_filename(name)
        path = self.folder / f"{stem}.json"
        n = 2
        while path.exists():
            path = self.folder / f"{stem} {n}.json"
            n += 1
        return path

    def _owner(self, pack: Pack) -> _CategoryFile | None:
        """The category file a pack is stored in, if it isn't a file of its own."""
        for cat in self._category_files.values():
            if pack.key in cat.keys and cat.path == pack.source:
                return cat
        return None

    def pack_document(self, pack: Pack) -> dict:
        document = {"kind": PACK_KIND, "version": VERSION, **pack_to_raw(pack)}
        if pack.category is not None:
            document["category"] = self.section_title(pack.category)
        return document

    def category_document(self, section_id: str) -> dict | None:
        cat = self._category_files.get(section_id)
        title = cat.title if cat else (self.category(section_id) or {}).get("title")
        if title is None:
            return None
        return {"kind": CATEGORY_KIND, "version": VERSION, "title": title,
                **(_about(cat) if cat else {}),
                "packs": [pack_to_raw(p) for p in self.packs_in(section_id)]}

    def _store(self, pack: Pack) -> None:
        """Write ``pack`` (and its category file, if it lives in one)."""
        cat = self._owner(pack)
        if cat is not None:
            self._write_category(cat)
        else:
            if pack.source is None:
                label = pack.name if pack.category else f"{pack.name} (edited)"
                pack.source = self._new_path(label)
            self._write(pack.source, self.pack_document(pack))
        self._signature = self.signature()

    def _write_category(self, cat: _CategoryFile) -> None:
        packs = [self.packs[k] for k in cat.keys if k in self.packs]
        self._write(cat.path, {"kind": CATEGORY_KIND, "version": VERSION,
                               "title": cat.title, **_about(cat),
                               "packs": [pack_to_raw(p) for p in packs]})

    def _discard(self, pack: Pack) -> None:
        del self.packs[pack.key]
        cat = self._owner(pack)
        if cat is not None:
            cat.keys.remove(pack.key)
            self._write_category(cat)
        elif pack.source is not None:
            try:
                pack.source.unlink()
            except FileNotFoundError:
                pass
        self._signature = self.signature()

    # -- edits to packs -----------------------------------------------------

    def save_override(self, key: str, name: str, length: int, clues) -> None:
        old = self.override(key)
        pack = Pack(key, name, length, list(clues), None, old.source if old else None,
                    old.description if old else "", old.author if old else "")
        self.packs[key] = pack
        self._store(pack)

    def save_pack(self, key: str, section_id: str, name: str, length: int, clues) -> None:
        old = self.packs.get(key)
        pack = Pack(key, name, length, list(clues), section_id,
                    old.source if old else None,
                    old.description if old else "", old.author if old else "")
        self.packs[key] = pack
        self._store(pack)

    def restore_override(self, key: str) -> None:
        pack = self.override(key)
        if pack is not None:
            self._discard(pack)

    def remove_pack(self, key: str) -> None:
        pack = self.packs.get(key)
        if pack is not None:
            self._discard(pack)

    def add_pack(self, section_id: str, name: str, length: int) -> Pack:
        pack = Pack(new_key(), name.strip(), length, [], section_id)
        cat = self._category_files.get(section_id)
        if cat is not None:
            pack.source = cat.path
            cat.keys.append(pack.key)
        self.packs[pack.key] = pack
        self._store(pack)
        return pack

    # -- categories ---------------------------------------------------------

    def add_category(self, title: str) -> dict:
        title = " ".join(title.split())
        section = section_id_for(title)
        existing = self.category(section)
        if existing is not None or section.startswith("builtin:"):
            return existing or {"id": section, "title": title}
        cat = _CategoryFile(title, self._new_path(title), [])
        self._category_files[section] = cat
        self._write_category(cat)
        category = {"id": section, "title": title}
        self.categories.append(category)
        self.categories.sort(key=lambda c: c["title"].casefold())
        self._signature = self.signature()
        return category

    def rename_category(self, category_id: str, title: str) -> str:
        """Rename a custom category; returns its new id."""
        title = " ".join(title.split())
        new_id = section_id_for(title)
        if new_id.startswith("builtin:") or (new_id != category_id
                                             and self.category(new_id) is not None):
            raise ValueError("That name is already used by another category.")
        packs = self.packs_in(category_id)
        cat = self._category_files.pop(category_id, None)
        for pack in packs:
            pack.category = new_id
        if cat is not None:
            cat.title = title
            stem = safe_filename(title)
            target = self.folder / f"{stem}.json"
            if not target.exists() or target == cat.path:
                try:
                    cat.path.rename(target)
                    for pack in packs:
                        if pack.source == cat.path:
                            pack.source = target
                    cat.path = target
                except OSError:
                    pass
            self._category_files[new_id] = cat
            self._write_category(cat)
        self.categories = [c for c in self.categories if c["id"] != category_id]
        self.categories.append({"id": new_id, "title": title})
        self.categories.sort(key=lambda c: c["title"].casefold())
        for pack in packs:
            if self._owner(pack) is None:
                self._store(pack)
        self._signature = self.signature()
        return new_id

    def remove_category(self, category_id: str) -> None:
        for pack in self.packs_in(category_id):
            if self._owner(pack) is None and pack.source is not None:
                try:
                    pack.source.unlink()
                except FileNotFoundError:
                    pass
            del self.packs[pack.key]
        cat = self._category_files.pop(category_id, None)
        if cat is not None:
            try:
                cat.path.unlink()
            except FileNotFoundError:
                pass
        self.categories = [c for c in self.categories if c["id"] != category_id]
        self._signature = self.signature()

    # -- sharing ------------------------------------------------------------

    @staticmethod
    def share_id(key: str | None = None, section_id: str | None = None) -> str:
        """What identifies a shared pack or category across shares."""
        return f"category:{section_id}" if section_id is not None else f"pack:{key}"

    def description_of(self, key: str | None = None, section_id: str | None = None) -> str:
        if section_id is not None:
            cat = self._category_files.get(section_id)
            return cat.description if cat else ""
        pack = self.packs.get(key)
        return pack.description if pack else ""

    def set_about(self, key: str | None = None, section_id: str | None = None,
                  description: str | None = None, author: str | None = None) -> None:
        """Store a pack's or category's description and author in its file."""
        target = (self._category_files.get(section_id) if section_id is not None
                  else self.packs.get(key))
        if target is None:
            return
        if description is not None:
            target.description = _text(description)
        if author is not None:
            target.author = _text(author)
        if section_id is not None:
            self._write_category(target)
            self._signature = self.signature()
        else:
            self._store(target)

    def share_document(self, key: str | None = None,
                       section_id: str | None = None) -> tuple[str, dict] | None:
        """(file name, document) for sharing a pack, or a whole custom category."""
        if section_id is not None:
            document = self.category_document(section_id)
            if document is None:
                return None
            return f"{safe_filename(document['title'])}.json", document
        pack = self.packs.get(key)
        if pack is None:
            return None
        name = pack.name if pack.category is not None else f"{pack.name} (edited)"
        return f"{safe_filename(name)}.json", self.pack_document(pack)

    # -- migration ----------------------------------------------------------

    def _migrate(self) -> None:
        """Move packs from the old single ``clues/custom.json`` into files."""
        old = self.folder.parent / "clues" / "custom.json"
        if not old.exists():
            return
        try:
            raw = json.loads(old.read_text("utf-8"))
        except (OSError, ValueError):
            return
        titles = {c.get("id"): c.get("title") for c in raw.get("categories") or []
                  if isinstance(c, dict)}
        by_category: dict[str, list] = {cid: [] for cid in titles}
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            for key, data in (raw.get("packs") or {}).items():
                if not isinstance(data, dict):
                    continue
                category = data.get("category")
                body = {"key": key, **{k: v for k, v in data.items() if k != "category"}}
                if category in by_category:
                    by_category[category].append(body)
                    continue
                document = {"kind": PACK_KIND, "version": VERSION, **body}
                label = f"{data.get('name') or key} (edited)"
                if isinstance(category, str) and category.startswith("builtin:"):
                    document["category"] = category.split(":", 1)[1]
                    label = str(data.get("name") or key)
                self._write(self._new_path(label), document)
            for cid, packs in by_category.items():
                title = titles[cid]
                self._write(self._new_path(title), {
                    "kind": CATEGORY_KIND, "version": VERSION, "title": title,
                    "packs": packs})
            os.replace(old, old.with_name("custom.json.migrated"))
        except OSError:
            log.exception("could not migrate %s", old)
