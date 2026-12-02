"""The game screen: six clues, the guess bar and the letter grid."""

from __future__ import annotations

import math
import random

import pygame

from . import game, ui
from .game import GONE, IN_GRID, Round
from .ui import H, W, Button, Screen, Widget

PRAISE = [
    "awesome", "bonzer", "champion", "excellent", "exceptional", "fab", "fabulous",
    "fantastic", "first-rate", "magic", "magnificent", "marvellous", "outstanding",
    "ripper", "smashing", "spiffing", "sterling", "success", "superb", "supreme",
    "terrific", "wizard", "wonderful",
]
ASK_FRIEND = 'I\'m stumped on Clever Clues! "{clue}" ({n} letters)'

CLUE_TOP = 134
CLUE_ROW = 70
GUESS_Y = 566
GUESS_H = 90
GRID_Y = GUESS_Y + GUESS_H
GRID_H = H - GRID_Y
PRAISE_SECONDS = 2.0


def spell(word: str) -> str:
    return " ".join(word)


def spoken(word: str) -> str:
    """An answer as a word to speak whole (all caps can make speech spell it out)."""
    return word.capitalize()


class Heading(Widget):
    """The category title, e.g. "5 Letter Words", exposed as a heading."""

    role = "heading"
    group = "top"

    def __init__(self, screen):
        super().__init__((96, 40, 384, 80), lambda: screen.title)

    def draw(self, surf, focused):
        ui.text(surf, self.label, (285, 81), 44, ui.WHITE, anchor="center", max_width=380)
        if focused:
            ui.focus_ring(surf, self.rect)


class ClueRow(Widget):
    role = "button"
    group = "clues"

    def __init__(self, screen, index):
        super().__init__((10, CLUE_TOP + index * CLUE_ROW, W - 20, CLUE_ROW))
        self.screen, self.index = screen, index

    @property
    def r(self) -> Round:
        return self.screen.round

    @property
    def label(self):
        return self.r.clue_text(self.index)

    def state(self):
        parts = [f"clue {self.index + 1} of {len(self.r.clues)}"]
        if self.r.solved[self.index]:
            parts.append(f"solved, the answer was {spoken(self.r.answer(self.index))}")
        return ", ".join(parts)

    def describe(self):
        return f"{self.label}, {self.state()}"

    def activate(self):
        self.screen.hint(self.index)

    def context(self):
        self.screen.app.copy(ASK_FRIEND.format(clue=self.label, n=self.r.word_length))
        return True

    def draw(self, surf, focused):
        r = self.rect
        solved = self.r.solved[self.index]
        color = ui.BLACK if solved else ui.WHITE
        ui.text(surf, self.label, (r.x + 10, r.centery), 34, color, anchor="midleft",
                max_width=440)
        if solved:
            ui.text(surf, self.r.answer(self.index), (r.right - 10, r.centery), 36,
                    ui.BLACK, kind="condensed", anchor="midright")
        if self.index < len(self.r.clues) - 1:
            ui.dotted_line(surf, r.bottom - 1, r.x + 10, r.right - 10)
        if focused:
            ui.focus_ring(surf, r.inflate(-4, -6))


class GuessBar(Widget):
    role = ""
    group = "guess"

    def __init__(self, screen):
        super().__init__((0, GUESS_Y, 540, GUESS_H), "Your guess")
        self.screen = screen

    def state(self):
        g = self.screen.round.guess_text
        return spell(g) if g else "empty"

    def describe(self):
        g = self.screen.round.guess_text
        return f"Your guess: {spell(g)}" if g else "Your guess is empty"

    def activate(self):
        self.screen.app.say(self.describe())

    def draw(self, surf, focused):
        r = self.screen.round
        pygame.draw.rect(surf, ui.GUESS_BG, (0, GUESS_Y, W, GUESS_H))
        if not r.guess:
            ui.text(surf, "Your Guess", (30, GUESS_Y + GUESS_H // 2), 34,
                    (255, 255, 255), anchor="midleft")
        tw = min(48, 480 // max(1, r.word_length) - 6)
        for i, ti in enumerate(r.guess):
            rect = pygame.Rect(24 + i * (tw + 6), GUESS_Y + 14, tw, 62)
            pygame.draw.rect(surf, (120, 0, 15), rect.move(2, 3), border_radius=4)
            pygame.draw.rect(surf, ui.TILE_RED, rect, border_radius=4)
            ui.text(surf, r.tiles[ti].letter, rect.center, 34, ui.WHITE, anchor="center")
        flash = self.screen.flash
        if flash:
            img = ui.image(flash[0])
            surf.blit(img, img.get_rect(midright=(530, GUESS_Y + GUESS_H // 2)))
        if focused:
            ui.focus_ring(surf, self.rect.inflate(-10, -10))


class LetterGrid(Widget):
    role = ""
    group = "grid"

    def __init__(self, screen):
        super().__init__((0, GRID_Y, W, GRID_H), "Letter grid")
        self.screen = screen
        self.cursor = 0

    @property
    def r(self) -> Round:
        return self.screen.round

    def layout(self):
        n = len(self.r.tiles)
        cols = self.r.columns
        rows = max(1, math.ceil(n / cols))
        cw, ch = W / cols, GRID_H / rows
        return cols, rows, cw, ch

    def tile_rect(self, i):
        cols, _, cw, ch = self.layout()
        x, y = i % cols, i // cols
        return pygame.Rect(int(x * cw) + 2, GRID_Y + int(y * ch) + 2,
                           int(cw) - 4, int(ch) - 4)

    def tile_name(self, i):
        t = self.r.tiles[i]
        return t.letter if t.state == IN_GRID else "blank"

    def describe(self):
        left = self.r.grid_letters_left()
        cols, rows, _, _ = self.layout()
        self.cursor = min(self.cursor, len(self.r.tiles) - 1)
        if self.r.tiles[self.cursor].state != IN_GRID:
            nxt = next((i for i, t in enumerate(self.r.tiles) if t.state == IN_GRID), None)
            if nxt is not None:
                self.cursor = nxt
        if self.flick:
            return f"Letter grid, {left} letters. {self.tile_name(self.cursor)}"
        return (f"Letter grid, {left} letters, {rows} rows by {cols} columns. "
                f"{self.position_text()}")

    def position_text(self):
        cols = self.r.columns
        return (f"{self.tile_name(self.cursor)}, row {self.cursor // cols + 1}, "
                f"column {self.cursor % cols + 1}")

    def move(self, dx, dy):
        cols = self.r.columns
        n = len(self.r.tiles)
        x, y = self.cursor % cols, self.cursor // cols
        nx, ny = x + dx, y + dy
        if not (0 <= nx < cols) or ny < 0 or ny * cols + nx >= n:
            self.screen.app.say(f"Edge. {self.tile_name(self.cursor)}")
            return
        self.cursor = ny * cols + nx
        self.screen.app.say(self.tile_name(self.cursor))

    @property
    def flick(self) -> bool:
        return self.screen.app.store.settings.grid_flick

    def flick_to(self, start, step):
        i = game.step_letter(self.r.tiles, start, step)
        if i is None:
            self.screen.app.say("No letters left")
            return
        self.cursor = i
        self.screen.app.say(self.tile_name(i))

    def key(self, ev):
        k = ev.key
        if self.flick:
            if k in (pygame.K_RIGHT, pygame.K_DOWN):
                self.flick_to(self.cursor, 1)
                return True
            if k in (pygame.K_LEFT, pygame.K_UP):
                self.flick_to(self.cursor, -1)
                return True
            if k == pygame.K_HOME:
                self.flick_to(-1, 1)
                return True
            if k == pygame.K_END:
                self.flick_to(len(self.r.tiles), -1)
                return True
        moves = {pygame.K_LEFT: (-1, 0), pygame.K_RIGHT: (1, 0),
                 pygame.K_UP: (0, -1), pygame.K_DOWN: (0, 1)}
        if k in moves:
            self.move(*moves[k])
            return True
        if k in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            self.screen.pick(self.cursor)
            return True
        if k == pygame.K_HOME:
            self.cursor = self.cursor - self.cursor % self.r.columns
            self.screen.app.say(self.position_text())
            return True
        if k == pygame.K_END:
            cols = self.r.columns
            self.cursor = min(len(self.r.tiles) - 1, self.cursor - self.cursor % cols + cols - 1)
            self.screen.app.say(self.position_text())
            return True
        return False

    def click(self, pos):
        for i in range(len(self.r.tiles)):
            if self.tile_rect(i).collidepoint(pos):
                self.cursor = i
                self.screen.pick(i)
                return

    def draw(self, surf, focused):
        pygame.draw.rect(surf, ui.GRID_BG, self.rect)
        self.screen.pattern.draw(surf, self.rect, alpha=70)
        hint_tile = self.screen.hint_tile
        for i, t in enumerate(self.r.tiles):
            if t.state != IN_GRID:
                continue
            rect = self.tile_rect(i)
            size = min(rect.w, rect.h)
            if i == hint_tile:
                tile = pygame.Surface(rect.size, pygame.SRCALPHA)
                tile.fill(ui.TILE_HINT)
                ui.text(tile, t.letter, (rect.w // 2, rect.h // 2), int(size * 0.45),
                        ui.WHITE, anchor="center", italic=True)
                tile = pygame.transform.rotozoom(tile, -12, 1.0)
                shadow = tile.copy()
                shadow.fill((0, 0, 0, 120), special_flags=pygame.BLEND_RGBA_MULT)
                surf.blit(shadow, shadow.get_rect(center=(rect.centerx + 4, rect.centery + 6)))
                surf.blit(tile, tile.get_rect(center=rect.center))
            else:
                pygame.draw.rect(surf, (110, 0, 14), rect.move(0, 3))
                pygame.draw.rect(surf, ui.TILE_RED, rect)
                ui.text(surf, t.letter, rect.center, int(size * 0.42), ui.WHITE,
                        anchor="center")
            if focused and i == self.cursor:
                ui.focus_ring(surf, rect.inflate(-6, -6))
        if focused and self.r.tiles and self.r.tiles[self.cursor].state != IN_GRID:
            ui.focus_ring(surf, self.tile_rect(self.cursor).inflate(-6, -6))


class GameScreen(Screen):
    def __init__(self, app, wordlist, quick=False):
        super().__init__(app)
        self.wl = wordlist
        self.quick = quick  # Quick Play: a new random category after every round
        self.pattern = ui.Patterned()
        self.rng = random.Random()
        self.flash = None  # (image name, seconds left)
        self.praise = None  # (image name, seconds left)
        self.hint_tile = None
        self.finished = False
        self.round: Round = Round([], self.variant)
        self.back_btn = Button((0, 40, 88, 80), "Back", self.back, icon="icon-back.png",
                               hint="Return to games list")
        self.help_btn = Button((486, 40, 80, 80), "Help", app.open_help, icon="icon-help.png")
        self.new_btn = Button((566, 38, 74, 80), "New Game", self.confirm_new_game,
                              icon="icon-reset.png", hint="Loads new clues")
        self.heading = Heading(self)
        for w in (self.back_btn, self.help_btn, self.new_btn):
            w.group = "top"
        self._group_last["top"] = self.heading
        self.guess_bar = GuessBar(self)
        self.delete_btn = Button((552, GUESS_Y + 5, 80, 80), "Delete last letter",
                                 self.delete, icon="icon-delete.png")
        self.delete_btn.group = "guess"
        self.grid = LetterGrid(self)
        self.deal()

    @property
    def variant(self):
        return self.app.store.settings.variant

    @property
    def title(self):
        return self.wl.name(self.variant)

    # -- round management ---------------------------------------------------

    def deal(self):
        unsolved = game.unsolved_clues(self.wl.clues, self.app.store.solved)
        self.hint_tile = None
        if not unsolved:
            self.finished = True
            self.round = Round([], self.variant)
        else:
            self.finished = False
            self.round = Round.deal(unsolved, self.variant,
                                    self.app.store.settings.tile_alphabetically, self.rng)
        self.clue_rows = [ClueRow(self, i) for i in range(len(self.round.clues))]
        self.grid.cursor = 0
        self.rebuild_widgets()

    def rebuild_widgets(self):
        self.widgets = [self.back_btn, self.heading, self.help_btn, self.new_btn]
        if self.finished:
            return
        self.widgets += [*self.clue_rows, self.guess_bar, self.delete_btn, self.grid]

    def first_clue_index(self):
        return self.focusables().index(self.clue_rows[0]) if self.clue_rows else 0

    def on_enter(self, announce=True):
        self.focus = self.first_clue_index()
        if announce:
            self.announce_round(prefix=self.title)

    def announce_round(self, prefix=""):
        if self.finished:
            self.focus = 0
            self.app.say(f"{prefix}. You've solved every clue in {self.title}! "
                         "Choose another game.")
            return
        n = len(self.round.clues)
        self.app.say(f"{prefix}. {n} clues, {self.round.word_length} letters each. "
                     f"{self.focused.describe()}")

    def confirm_new_game(self):
        from .screens import ConfirmScreen
        what = "a new random category" if self.quick else "new clues"
        self.app.push(ConfirmScreen(
            self.app, "New Game",
            f"Start a new game with {what}? Your current clues and guess will be replaced.",
            "New Game", self.new_game))

    def switch_category(self) -> bool:
        """Quick Play: move to another random category. False if none is left."""
        wl = self.app.random_list(exclude=self.wl)
        if wl is None:
            return False
        self.wl = wl
        self.app._set_caption()
        return True

    def new_game(self):
        if self.quick and not self.switch_category():
            self.all_done()
            return
        self.deal()
        self.focus = self.first_clue_index()
        self.announce_round(prefix=f"New clues. {self.title}" if self.quick else "New clues")

    def all_done(self):
        """Quick Play ran out of clues everywhere: back to the welcome screen."""
        self.app.pop(resume=False)
        scr = self.app.screen
        self.app.say("You've solved every clue! Reset clues in Settings to play again. "
                     f"{scr.title}. {scr.focused.describe()}")

    def back(self):
        self.app.pop()

    # -- actions ------------------------------------------------------------

    def pick(self, index):
        if self.praise or self.finished:
            return
        r = self.round
        t = r.tiles[index]
        if t.state != IN_GRID:
            self.app.say("blank")
            return
        result = r.pick(index)
        if result is False:
            return
        self.app.play("tap")
        if index == self.hint_tile:
            self.hint_tile = None
        if result is None:
            self.app.say(t.letter)
        else:
            self.after_guess(result)

    def type_letter(self, ch):
        i = self.round.find_letter(ch)
        if i is None:
            self.app.say(f"No {ch.upper()} in the grid")
            return
        self.grid.cursor = i
        self.pick(i)

    def after_guess(self, res: game.GuessResult):
        if res.correct:
            clue = self.round.clues[res.clue_index]
            before = len(self.app.store.solved)
            self.app.store.mark_solved(clue)
            after = len(self.app.store.solved)
            upgrade = next((t for t in game.HINT_UPGRADES if before < t <= after), None)
            self.hint_tile = None
            self.flash = ("right.png", 0.8)
            if self.round.complete:
                self.app.play("star")
                word = self.rng.choice(PRAISE)
                self.praise = (f"text-{word}.png", PRAISE_SECONDS)
                pretty = word.replace("-", " ").capitalize()
                msg = f"Correct! {spoken(res.word)}. {pretty}! All clues solved."
            else:
                self.app.play("correct")
                left = self.round.solved.count(False)
                msg = (f"Correct! {spoken(res.word)}, "
                       f"{self.round.clue_text(res.clue_index)}. "
                       f"{left} {'clue' if left == 1 else 'clues'} left.")
            if upgrade is None:
                self.app.say(msg)
            else:
                self.show_upgrade(upgrade, msg)
        else:
            self.flash = ("wrong.png", 0.8)
            self.app.say("Incorrect")

    def show_upgrade(self, solved, intro):
        from .screens import AlertScreen
        level = game.hint_level(solved)
        nth = {2: "second", 3: "third"}.get(level, f"{level}th")
        message = (f"You've solved {solved} clues and unlocked a hint upgrade! "
                   f"Now you can click on a clue a {nth} time to reveal "
                   f"its {nth} letter.")
        self.app.push(AlertScreen(self.app, "Hint Upgrade", message, intro=intro))

    def delete(self):
        i = self.round.delete_last()
        if i is None:
            self.app.say("Your guess is empty")
        else:
            g = self.round.guess_text
            self.app.say(f"Deleted {self.round.tiles[i].letter}. "
                         + (f"Your guess: {spell(g)}" if g else "Your guess is empty"))

    def clear(self):
        self.round.clear_guess()
        self.app.say("Guess cleared")

    def hint(self, i):
        if self.praise or i >= len(self.round.clues):
            return
        r = self.round
        if r.solved[i]:
            self.app.say(f"Already solved, the answer was {spoken(r.answer(i))}")
            return
        total = len(self.app.store.solved)
        before = r.hints[i]
        letters = r.hint(i, total)
        self.hint_tile = r.hint_tile(i)
        msg = f"Hint: {', '.join(letters)}"
        if len(letters) == 1:
            msg = f"Hint: the first letter is {letters}"
        elif len(letters) > 1:
            msg = f"Hint: the first {len(letters)} letters are {', '.join(letters)}"
        if before == r.hints[i]:
            level = game.hint_level(total)
            nxt = next((t for t in game.HINT_UPGRADES if total < t), None)
            if nxt is not None and level < r.word_length:
                msg += f". Solve {nxt} clues for a hint upgrade."
        self.app.say(msg)

    # -- input --------------------------------------------------------------

    def key(self, ev):
        k, mods = ev.key, ev.mod
        cmd = mods & (pygame.KMOD_CTRL | pygame.KMOD_META)
        if cmd and k == pygame.K_n:
            self.confirm_new_game()
            return
        if cmd:
            return
        if not self.finished:
            if pygame.K_a <= k <= pygame.K_z and not mods & pygame.KMOD_ALT:
                self.type_letter(chr(k))
                return
            if pygame.K_1 <= k <= pygame.K_6:
                self.hint(k - pygame.K_1)
                return
            if k == pygame.K_BACKSPACE:
                if mods & pygame.KMOD_SHIFT:
                    self.clear()
                else:
                    self.delete()
                return
            if k == pygame.K_F2:
                self.guess_bar.activate()
                return
            if k == pygame.K_F3:
                left = [self.round.clue_text(i) for i, s in enumerate(self.round.solved)
                        if not s]
                self.app.say(f"{len(left)} clues left: " + ". ".join(left))
                return
            if k == pygame.K_F4:
                letters = sorted(t.letter for t in self.round.tiles if t.state == IN_GRID)
                self.app.say(f"{len(letters)} letters left: " + " ".join(letters))
                return
        super().key(ev)

    # -- frame --------------------------------------------------------------

    def update(self, dt):
        if self.flash:
            name, t = self.flash
            self.flash = (name, t - dt) if t - dt > 0 else None
        if self.praise:
            name, t = self.praise
            if t - dt > 0:
                self.praise = (name, t - dt)
            else:
                self.praise = None
                if self.quick:
                    self.new_game()  # next random category
                    return
                self.deal()
                if self.finished:
                    # Category complete: back to the games list, as the original did.
                    self.app.pop(resume=False)
                    lst = self.app.screen
                    lst._last_section = None
                    self.app.say(f"You've solved every clue in {self.title}! "
                                 f"{lst.title}. {lst._describe(lst.focused)}")
                    return
                self.focus = self.first_clue_index()
                self.announce_round(prefix="New clues")

    def draw_background(self, surf):
        surf.fill(ui.CLUE_BG)

    def draw(self, surf):
        super().draw(surf)
        if self.finished:
            pygame.draw.rect(surf, ui.GRID_BG, (0, GRID_Y - GUESS_H, W, GRID_H + GUESS_H))
            self.pattern.draw(surf, (0, GRID_Y - GUESS_H, W, GRID_H + GUESS_H), alpha=70)
            ui.text(surf, "All clues solved!", (W // 2, 330), 48, ui.WHITE, anchor="center")
            ui.text(surf, "Choose another game.", (W // 2, 400), 34, ui.WHITE,
                    anchor="center")
        if self.praise:
            name, t = self.praise
            img = ui.image(name).copy()
            alpha = int(255 * min(1.0, t / 0.5, (PRAISE_SECONDS - t) / 0.3 + 0.2))
            img.set_alpha(max(0, min(255, alpha)))
            surf.blit(img, img.get_rect(center=(W // 2, GRID_Y + GRID_H // 2)))
