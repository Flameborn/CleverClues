import random

from cleverclues import game
from cleverclues.data import Clue, ClueBank, Store


def clue(i, answer, gb=None):
    return Clue(f"t#{i}", {"en_GB": f"clue {i}", "en_US": f"clue {i}"},
                {"en_GB": gb or answer, "en_US": answer})


def make_round(answers, alphabetical=False):
    clues = [clue(i, a) for i, a in enumerate(answers)]
    return game.Round.deal(clues, "en_US", alphabetical, random.Random(1))


def type_word(r, word):
    res = None
    for ch in word:
        res = r.pick(r.find_letter(ch))
    return res


def test_bank_matches_device_count():
    bank = ClueBank()
    assert bank.total == 3780
    for wl in bank.lists.values():
        for c in wl.clues:
            assert len(c.answer("en_US")) == wl.length
            assert len(c.answer("en_GB")) == wl.length
            assert c.answer("en_GB").isalpha() and c.answer("en_GB").isupper()


def test_grid_holds_all_letters():
    r = make_round(["HAIKU", "SQUID", "LARGE", "GAUGE", "FROCK", "DUSKY"])
    assert sorted(t.letter for t in r.tiles) == sorted("HAIKUSQUIDLARGEGAUGEFROCKDUSKY")
    assert r.columns == 6 and len(r.tiles) == 30


def test_alphabetical_tiles():
    r = make_round(["CAT", "DOG"], alphabetical=True)
    assert [t.letter for t in r.tiles] == sorted("CATDOG")


def test_round_has_at_most_six_clues():
    clues = [clue(i, "ABC") for i in range(20)]
    r = game.Round.deal(clues, "en_US", rng=random.Random(0))
    assert len(r.clues) == 6


def test_guess_matches_any_clue_on_screen():
    r = make_round(["CAT", "DOG", "EMU"])
    res = type_word(r, "DOG")
    assert res.correct and r.answer(res.clue_index) == "DOG"
    assert r.grid_letters_left() == 6
    assert r.guess == []


def test_wrong_guess_returns_letters():
    r = make_round(["CAT", "DOG"])
    res = type_word(r, "COD")
    assert res is not None and not res.correct
    assert r.grid_letters_left() == 6 and r.guess == []


def test_delete_and_clear():
    r = make_round(["CAT", "DOG"])
    r.pick(r.find_letter("C"))
    r.pick(r.find_letter("A"))
    assert r.guess_text == "CA"
    r.delete_last()
    assert r.guess_text == "C"
    r.clear_guess()
    assert r.guess_text == "" and r.grid_letters_left() == 6


def test_round_complete():
    r = make_round(["CAT", "DOG"])
    type_word(r, "CAT")
    assert not r.complete
    type_word(r, "DOG")
    assert r.complete


def test_hint_levels():
    assert game.hint_level(0) == 1
    assert game.hint_level(119) == 1
    assert game.hint_level(120) == 2
    assert game.hint_level(240) == 3
    r = make_round(["HAIKU"])
    assert r.hint(0, 0) == "H"
    assert r.hint(0, 0) == "H"  # no upgrade yet
    assert r.hint(0, 130) == "HA"
    assert r.hint(0, 300) == "HAI"
    assert r.hint(0, 300) == "HAI"


def test_variant_answers():
    clues = [clue(0, "COLOR", gb="COLOUR")]
    r = game.Round.deal(clues, "en_GB", rng=random.Random(0))
    assert sorted(t.letter for t in r.tiles) == sorted("COLOUR")


def test_store_roundtrip(tmp_path):
    s = Store(tmp_path / "save.json")
    s.solved.add("x#1")
    s.settings.sounds = False
    s.save()
    s2 = Store(tmp_path / "save.json")
    assert s2.solved == {"x#1"} and s2.settings.sounds is False


def test_flick_skips_blanks_and_wraps():
    r = make_round(["CAT", "DOG"], alphabetical=True)  # A C D G O T
    type_word(r, "CAT")  # A, C, T now gone
    letters = lambda i: r.tiles[i].letter
    i = game.step_letter(r.tiles, 0, 1)
    assert letters(i) == "D"
    i = game.step_letter(r.tiles, i, 1)
    assert letters(i) == "G"
    i = game.step_letter(r.tiles, i, 1)
    assert letters(i) == "O"
    i = game.step_letter(r.tiles, i, 1)  # skips T, wraps past A/C
    assert letters(i) == "D"
    assert letters(game.step_letter(r.tiles, i, -1)) == "O"  # wraps backwards
    type_word(r, "DOG")
    assert game.step_letter(r.tiles, 0, 1) is None
