import json

from cleverclues.custom import (CATEGORY_KIND, OTHER_TITLE, PACK_KIND, CustomClues,
                                Pack, clue_from_raw, clue_to_raw, duplicate_of,
                                localized_values, other_locale, validate_answer,
                                validate_pack, variant_name)
from cleverclues.data import Clue, ClueBank


def clue(i, answer, text=None, gb=None):
    return Clue(f"t#{i}", {"en_GB": text or f"clue {i}", "en_US": text or f"clue {i}"},
                {"en_GB": gb or answer, "en_US": answer})


def custom(tmp_path):
    return CustomClues(tmp_path / "Clue Packs")


def test_edit_builtin_pack_is_an_override_and_restores(tmp_path):
    store = custom(tmp_path)
    bank = ClueBank(custom=store)
    key = "3letterlist"
    base = bank.lists[key]
    first = base.clues[0]

    store.save_override(key, base.name("en_GB"), 3,
                        [clue(0, "CAT", text="a small pet")])
    edited = ClueBank(custom=store)
    wl = edited.lists[key]
    assert wl.edited and wl.builtin and len(wl.clues) == 1
    assert wl.clues[0].clue("en_GB") == "a small pet"
    # It keeps its place in its built-in section.
    section = next(s for s in edited.sections if s.title == "Clever Clues")
    assert key in [w.key for w in section.lists]

    store.restore_override(key)
    restored = ClueBank(custom=store)
    assert not restored.lists[key].edited
    assert restored.lists[key].clues[0].id == first.id


def test_custom_pack_can_join_a_builtin_category(tmp_path):
    store = custom(tmp_path)
    pack = store.add_pack("builtin:Clever Clues", "Extra", 5)
    store.save_pack(pack.key, "builtin:Clever Clues", "Extra", 5, [clue(0, "HELLO")])
    bank = ClueBank(custom=store)
    section = next(s for s in bank.sections if s.id == "builtin:Clever Clues")
    assert section.lists[-1].key == pack.key
    assert bank.lists[pack.key].section_id == "builtin:Clever Clues"
    assert not bank.lists[pack.key].builtin


def test_custom_category_and_pack_appear_in_bank(tmp_path):
    store = custom(tmp_path)
    category = store.add_category("My Clues")
    pack = store.add_pack(category["id"], "Animals", 4)
    store.save_pack(pack.key, category["id"], "Animals", 4,
                    [clue(0, "BEAR"), clue(1, "WOLF")])

    bank = ClueBank(custom=store)
    section = next(s for s in bank.sections if s.id == category["id"])
    assert not section.builtin and section.title == "My Clues"
    assert [w.name("en_GB") for w in section.lists] == ["Animals"]
    assert bank.lists[pack.key].clues[1].answer("en_GB") == "WOLF"
    assert bank.total == 3780 + 2

    # Persists across reloads, including an empty pack.
    store.add_pack(category["id"], "Not started", 5)
    again = custom(tmp_path)
    assert len([p for p in again.packs_in(category["id"])]) == 2


def test_variant_values_can_share_or_differ():
    assert other_locale("en_GB") == "en_US"
    assert other_locale("en_US") == "en_GB"
    assert variant_name("en_GB") == "UK" and variant_name("en_US") == "US"
    assert localized_values("en_GB", "COLOUR") == {
        "en_GB": "COLOUR", "en_US": "COLOUR"}
    assert localized_values("en_GB", "COLOUR", "COLOR") == {
        "en_GB": "COLOUR", "en_US": "COLOR"}
    assert localized_values("en_US", "COLOR", "COLOUR") == {
        "en_US": "COLOR", "en_GB": "COLOUR"}


def test_variant_clue_roundtrips_and_validates():
    original = Clue(
        "variant#1",
        {"en_GB": "a UK clue", "en_US": "a US clue"},
        {"en_GB": "VOCALISE", "en_US": "VOCALIZE"},
    )
    loaded = clue_from_raw(clue_to_raw(original))
    assert loaded.clue("en_GB") == "a UK clue"
    assert loaded.clue("en_US") == "a US clue"
    assert loaded.answer("en_GB") == "VOCALISE"
    assert loaded.answer("en_US") == "VOCALIZE"
    assert validate_pack(Pack("k", "Variants", 8, [loaded])) is None
    assert duplicate_of([loaded], "vocalize") is loaded
    assert duplicate_of([loaded], "vocalise") is loaded


def test_duplicate_answers_are_reported_in_any_locale(tmp_path):
    clues = [clue(0, "COLOR", gb="COLOUR")]
    assert duplicate_of(clues, "COLOR") is clues[0]
    assert duplicate_of(clues, "colour") is clues[0]
    assert duplicate_of(clues, "OTHER") is None
    assert validate_answer(clues, "COLOUR", 6) is not None
    assert "already used" in validate_answer(clues, "color", 5)
    assert validate_answer(clues, "SHORT", 5) is None
    assert validate_answer(clues, "TOOLONG", 5).startswith("The answer must be 5")
    assert validate_answer([], "MIX3D", 5).startswith("The answer can only")


def test_pack_validation_rejects_duplicates_and_bad_lengths():
    ok = Pack("k", "Good", 3, [clue(0, "CAT"), clue(1, "DOG")])
    assert validate_pack(ok) is None
    duplicate = Pack("k", "Dupes", 3, [clue(0, "CAT"), clue(1, "CAT", text="another")])
    assert validate_pack(duplicate) is not None
    wrong = Pack("k", "Wrong", 4, [clue(0, "CAT")])
    assert "5" not in (validate_pack(wrong) or "")
    assert validate_pack(wrong) is not None


def write(folder, name, document):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(json.dumps(document), "utf-8")


def test_dropped_pack_file_appears_without_importing(tmp_path):
    store = custom(tmp_path)
    assert not store.reload_if_changed()
    write(store.folder, "Birds.json", {
        "kind": PACK_KIND, "version": 1, "name": "Birds", "length": 3,
        "category": "Clever Clues",
        "clues": [clue_to_raw(clue(0, "OWL")), clue_to_raw(clue(1, "EMU"))]})
    assert store.reload_if_changed()
    bank = ClueBank(custom=store)
    section = next(s for s in bank.sections if s.id == "builtin:Clever Clues")
    assert section.lists[-1].name("en_GB") == "Birds"
    assert bank.total == 3780 + 2


def test_pack_without_category_goes_to_other_and_keeps_stable_ids(tmp_path):
    store = custom(tmp_path)
    raw = {"name": "Loose", "length": 3,
           "clues": [{"clue": "a pet", "answer": "cat"}]}
    write(store.folder, "Loose.json", raw)
    store.load()
    pack = next(iter(store.packs.values()))
    assert store.section_title(pack.category) == OTHER_TITLE
    again = custom(tmp_path)
    assert again.get(pack.key).clues[0].id == pack.clues[0].id


def test_editing_writes_back_to_the_file_it_came_from(tmp_path):
    store = custom(tmp_path)
    category = store.add_category("Mine")
    pack = store.add_pack(category["id"], "Birds", 3)
    store.save_pack(pack.key, category["id"], "Birds", 3, [clue(0, "OWL")])
    files = list(store.folder.glob("*.json"))
    assert [f.name for f in files] == ["Mine.json"]
    raw = json.loads(files[0].read_text("utf-8"))
    assert raw["kind"] == CATEGORY_KIND and raw["packs"][0]["clues"][0]["answer"]["en_GB"] == "OWL"
    # The same file, copied to another player's folder, gives the same packs.
    other = CustomClues(tmp_path / "other")
    write(other.folder, "Mine.json", raw)
    other.load()
    assert other.get(pack.key).clues[0].answer("en_GB") == "OWL"


def test_edited_builtin_pack_is_a_shareable_file(tmp_path):
    store = custom(tmp_path)
    store.save_override("3letterlist", "3 Letter Words", 3,
                        [clue(0, "CAT", text="a small pet")])
    name, document = store.share_document(key="3letterlist")
    assert name == "3 Letter Words (edited).json" and "category" not in document
    other = CustomClues(tmp_path / "other")
    write(other.folder, name, document)
    other.load()
    assert other.override("3letterlist") is not None
    store.restore_override("3letterlist")
    assert not list(store.folder.glob("*.json"))


def test_invalid_files_are_reported_not_loaded(tmp_path):
    store = custom(tmp_path)
    write(store.folder, "bad.json", {"name": "Dupes", "length": 3, "clues": [
        clue_to_raw(clue(0, "CAT")), clue_to_raw(clue(1, "CAT", text="x"))]})
    (store.folder / "junk.json").write_text("{not json", "utf-8")
    store.load()
    assert not store.packs and len(store.problems) == 2


def test_copied_file_gets_its_own_key(tmp_path):
    store = custom(tmp_path)
    category = store.add_category("Mine")
    pack = store.add_pack(category["id"], "Birds", 3)
    store.save_pack(pack.key, category["id"], "Birds", 3, [clue(0, "OWL")])
    name, document = store.share_document(key=pack.key)
    write(store.folder, name, document)
    store.load()
    assert len(store.packs_in(category["id"])) == 2
    ids = [p.clues[0].id for p in store.packs_in(category["id"])]
    assert len(set(ids)) == 2


def test_rename_category_renames_its_file(tmp_path):
    store = custom(tmp_path)
    category = store.add_category("Old")
    store.add_pack(category["id"], "P", 4)
    new_id = store.rename_category(category["id"], "New")
    assert [f.name for f in store.folder.glob("*.json")] == ["New.json"]
    assert store.category(new_id)["title"] == "New"
    assert len(custom(tmp_path).packs_in(new_id)) == 1


def test_migrates_old_custom_json(tmp_path):
    old = tmp_path / "clues" / "custom.json"
    old.parent.mkdir()
    old.write_text(json.dumps({"version": 1, "categories": [{"id": "cat-1", "title": "Mine"}],
                               "packs": {
                                   "custom-a": {"name": "A", "length": 3, "category": "cat-1",
                                                "clues": [clue_to_raw(clue(0, "OWL"))]},
                                   "3letterlist": {"name": "3 Letter Words", "length": 3,
                                                   "clues": [clue_to_raw(clue(1, "CAT"))]}}}),
                   "utf-8")
    store = custom(tmp_path)
    assert store.override("3letterlist") is not None
    assert store.get("custom-a").category == "cat:mine"
    assert not old.exists()


def test_removing_category_removes_its_packs(tmp_path):
    store = custom(tmp_path)
    category = store.add_category("Gone")
    pack = store.add_pack(category["id"], "P", 4)
    store.remove_category(category["id"])
    assert store.category(category["id"]) is None
    assert store.get(pack.key) is None
