"""Clever Clues round logic, independent of any UI.

Rules (from the original app's help text and the user's recollection):

* A round shows up to 6 unsolved clues from one word list. All answers in a
  list have the same length.
* The letter grid holds every letter of every answer on screen, shuffled, or
  sorted alphabetically if that setting is on.
* Tapping tiles builds a guess. When the guess has as many letters as the
  answers, it is checked against every unsolved clue on screen. A match solves
  that clue and its letters leave the grid; otherwise the letters go back.
* When every clue on screen is solved, another round starts.
* Tapping a clue gives a hint: one letter. After 120 solved clues a second tap
  gives a second letter, and after 240 a third (the "hint upgrade").
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

from .data import Clue

CLUES_PER_ROUND = 6
HINT_UPGRADES = (120, 240)  # total solved clues needed for 2nd and 3rd hint letters

# Tile states
IN_GRID = "grid"
IN_GUESS = "guess"
GONE = "gone"


def hint_level(total_solved: int) -> int:
    return 1 + sum(1 for t in HINT_UPGRADES if total_solved >= t)


def grid_columns(n_tiles: int) -> int:
    """6 columns (as in the original 6x5 grid), widening for long words."""
    return 6 if n_tiles <= 36 else math.ceil(n_tiles / 6)


@dataclass
class Tile:
    letter: str
    state: str = IN_GRID


@dataclass
class GuessResult:
    correct: bool
    clue_index: int | None = None
    word: str = ""


@dataclass
class Round:
    clues: list  # of Clue
    variant: str
    tiles: list = field(default_factory=list)
    guess: list = field(default_factory=list)  # tile indices in typed order
    solved: list = field(default_factory=list)  # bool per clue
    hints: list = field(default_factory=list)  # letters revealed per clue

    @classmethod
    def deal(
        cls,
        unsolved: list,
        variant: str,
        alphabetical: bool = False,
        rng: random.Random | None = None,
    ) -> "Round":
        rng = rng or random.Random()
        clues = rng.sample(unsolved, min(CLUES_PER_ROUND, len(unsolved)))
        letters = [ch for c in clues for ch in c.answer(variant)]
        if alphabetical:
            letters.sort()
        else:
            rng.shuffle(letters)
        return cls(
            clues=clues,
            variant=variant,
            tiles=[Tile(ch) for ch in letters],
            solved=[False] * len(clues),
            hints=[0] * len(clues),
        )

    # -- queries ----------------------------------------------------------

    @property
    def word_length(self) -> int:
        return len(self.clues[0].answer(self.variant)) if self.clues else 0

    @property
    def complete(self) -> bool:
        return bool(self.clues) and all(self.solved)

    @property
    def guess_text(self) -> str:
        return "".join(self.tiles[i].letter for i in self.guess)

    @property
    def columns(self) -> int:
        return grid_columns(len(self.tiles))

    def answer(self, i: int) -> str:
        return self.clues[i].answer(self.variant)

    def clue_text(self, i: int) -> str:
        return self.clues[i].clue(self.variant)

    def grid_letters_left(self) -> int:
        return sum(1 for t in self.tiles if t.state == IN_GRID)

    # -- actions ----------------------------------------------------------

    def pick(self, index: int) -> GuessResult | None | bool:
        """Move a grid tile into the guess.

        Returns False if the tile can't be picked, None if the guess is not yet
        full, or the GuessResult once the guess has been checked.
        """
        if not (0 <= index < len(self.tiles)) or self.tiles[index].state != IN_GRID:
            return False
        if len(self.guess) >= self.word_length:
            return False
        self.tiles[index].state = IN_GUESS
        self.guess.append(index)
        if len(self.guess) == self.word_length:
            return self._check()
        return None

    def find_letter(self, letter: str) -> int | None:
        """The grid tile to use when the player types ``letter``."""
        letter = letter.upper()
        for i, t in enumerate(self.tiles):
            if t.state == IN_GRID and t.letter == letter:
                return i
        return None

    def delete_last(self) -> int | None:
        if not self.guess:
            return None
        i = self.guess.pop()
        self.tiles[i].state = IN_GRID
        return i

    def clear_guess(self) -> None:
        while self.guess:
            self.delete_last()

    def _check(self) -> GuessResult:
        word = self.guess_text
        for ci, clue in enumerate(self.clues):
            if not self.solved[ci] and clue.answer(self.variant) == word:
                self.solved[ci] = True
                for ti in self.guess:
                    self.tiles[ti].state = GONE
                self.guess.clear()
                return GuessResult(True, ci, word)
        self.clear_guess()
        return GuessResult(False, None, word)

    def hint(self, i: int, total_solved: int) -> str:
        """Reveal the next hint letter for clue ``i`` (up to the hint level).

        Returns the revealed prefix of the answer, or "" if the clue is solved.
        """
        if self.solved[i]:
            return ""
        level = min(hint_level(total_solved), self.word_length)
        if self.hints[i] < level:
            self.hints[i] += 1
        return self.answer(i)[: self.hints[i]]

    def hint_tile(self, i: int) -> int | None:
        """Grid tile holding the most recently revealed hint letter of clue ``i``."""
        n = self.hints[i]
        if not n or self.solved[i]:
            return None
        return self.find_letter(self.answer(i)[n - 1])


def step_letter(tiles, cursor: int, step: int) -> int | None:
    """Next/previous tile still in the grid from ``cursor``, wrapping around.

    Used by the flick navigation mode, which skips blank cells like VoiceOver
    flicking does. Returns None if the grid is empty.
    """
    n = len(tiles)
    for k in range(1, n + 1):
        i = (cursor + step * k) % n
        if tiles[i].state == IN_GRID:
            return i
    return None


def unsolved_clues(clues, solved_ids: set) -> list[Clue]:
    return [c for c in clues if c.id not in solved_ids]
