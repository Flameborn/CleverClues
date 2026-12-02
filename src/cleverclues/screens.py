"""Welcome, Choose a Game, Help (How to Play), Settings and confirmation screens."""

from __future__ import annotations

import sys

import pygame

from . import __version__, speech
from . import ui
from .ui import H, W, Button, Choice, Screen, Switch, TextItem, Widget

BRAG = "I've solved {n} clues in @CleverCluesGame!"
TELL_FRIENDS = (
    "I'm playing Clever Clues, a word game where you solve clues by "
    "unscrambling a grid of letters. Can you beat my score?"
)


def back_button(screen, label="Back", hint=""):
    return Button((0, 50, 88, 80), label, screen.back, icon="icon-back.png", hint=hint)


# ---------------------------------------------------------------------------
# Welcome
# ---------------------------------------------------------------------------


class WelcomeScreen(Screen):
    title = "Welcome to Clever Clues"

    def __init__(self, app):
        super().__init__(app)
        self.pattern = ui.Patterned()
        self.widgets = [
            Button((40, 430, 560, 140), "Choose a Game", app.open_games_list,
                   caption="CHOOSE A GAME", style="big", size=52,
                   hint="Shows the games list"),
            Button((40, 610, 560, 140), "Quick Play", self.quick_play,
                   caption="QUICK PLAY", style="big", size=52,
                   hint="Plays a random game"),
            Button((40, 1010, 88, 88), "Help", app.open_help, icon="icon-help.png"),
            Button((512, 1010, 88, 88), "Settings", app.open_settings, icon="icon-settings.png"),
        ]

    def on_enter(self, announce=True):
        self.app.play("correct")
        super().on_enter(announce)

    def announce_title(self):
        left = self.app.bank.unsolved(self.app.store.solved)
        self.app.say(
            f"{self.title}. You have {left} clues left to solve. "
            f"{self.focused.describe()}. Press F1 for help at any time."
        )

    def quick_play(self):
        wl = self.app.random_list()
        if wl is None:
            self.app.say("You've solved every clue. Reset clues in Settings to play again.")
            return
        self.app.open_game(wl, quick=True)

    def on_focus_gained(self):
        self.app.refresh_packs()

    def back(self):
        keys = "Command Q" if sys.platform == "darwin" else "Alt F4"
        self.app.say(f"Press {keys} to quit.")

    def draw_background(self, surf):
        ui.red_background(surf, self.pattern)
        ui.text(surf, "Clever Clues", (W // 2, 230), 80, ui.WHITE, kind="georgia",
                bold=True, italic=True, anchor="center")


# ---------------------------------------------------------------------------
# Choose a Game
# ---------------------------------------------------------------------------


class GameRow(Widget):
    role = "button"
    scrolls = True
    group = "games"

    def __init__(self, rect, screen, wl, section):
        super().__init__(rect)
        self.screen, self.wl, self.section = screen, wl, section

    @property
    def section_title(self):
        return self.section.title

    @property
    def label(self):
        loc = self.screen.app.store.settings.variant
        return self.wl.name(loc)

    def counts(self):
        return self.screen.app.store.solved_in(self.wl), len(self.wl.clues)

    def state(self):
        solved, total = self.counts()
        if total == 0:
            return "empty, press E to add clues"
        text = f"all {total} solved" if solved == total else f"{solved} of {total} solved"
        if self.wl.edited:
            text += ", edited"
        if not self.wl.builtin:
            text += ", custom"
        if self.wl.edited or not self.wl.builtin:
            from .sharing import share_status
            shared = share_status(self.screen.app, key=self.wl.key)
            if shared:
                text += f", {shared}"
        return text

    def activate(self):
        solved, total = self.counts()
        if total == 0:
            self.screen.app.say(f"{self.label} has no clues yet. Press E to edit it.")
            return
        if solved == total:
            self.screen.app.say(f"You've solved all {total} clues in {self.label}.")
            return
        self.screen.app.open_game(self.wl)

    def context(self):
        text = ("Pack actions: E edits it, R restores a built-in pack, "
                "N adds a clue pack to this category, U shares it on GitHub.")
        if not self.section.builtin:
            text += (" Category actions: Shift E renames it, Shift U shares it, "
                     "Shift Delete removes it.")
        text += " O opens the Clue Packs folder. G gets community clue packs."
        self.screen.app.say(text)
        return True

    def draw(self, surf, focused):
        r = self.rect
        if focused:
            pygame.draw.rect(surf, ui.SCORE_BG, r)
        solved, total = self.counts()
        if solved == total:
            ui_img = ui.image("check.png")
            surf.blit(pygame.transform.smoothscale(ui_img, (36, 36)), (r.x + 14, r.centery - 18))
        ui.text(surf, self.label, (r.x + 62, r.centery), 34, ui.WHITE, anchor="midleft",
                max_width=380)
        ui.text(surf, f"{solved} / {total}", (r.right - 20, r.centery), 32, ui.WHITE,
                anchor="midright")
        ui.dotted_line(surf, r.bottom - 1, r.x + 14, r.right - 14)
        if focused:
            ui.focus_ring(surf, r.inflate(-12, -8))


class SectionHeader(Widget):
    """The visual heading for a category.

    It is deliberately not focusable: like the built-in categories, the title is
    spoken as the group name when the arrows move into the first clue pack (or
    the empty placeholder).
    """

    role = "group"
    scrolls = True

    def __init__(self, rect, screen, section):
        super().__init__(rect, section.title)
        self.screen, self.section = screen, section
        self.focusable = False

    def draw(self, surf, focused):
        pygame.draw.rect(surf, ui.SCORE_BG, self.rect)
        ui.text(surf, self.label, (self.rect.x + 20, self.rect.centery), 32, ui.WHITE,
                anchor="midleft", bold=True, max_width=560)


class EmptyCategoryRow(Widget):
    """The focusable placeholder in a custom category that has no clue packs."""

    role = "button"
    group = "games"
    scrolls = True

    def __init__(self, rect, screen, section):
        super().__init__(rect, "Empty")
        self.screen, self.section = screen, section

    @property
    def section_title(self):
        return self.section.title

    def state(self):
        return "No clue packs yet. Press N to add the first clue pack."

    def activate(self):
        self.screen.new_pack(self)

    def context(self):
        self.screen.app.say(
            "Category actions: N adds the first clue pack, E renames the category, "
            "Delete removes it. O opens the Clue Packs folder.")
        return True

    def draw(self, surf, focused):
        r = self.rect
        if focused:
            pygame.draw.rect(surf, ui.SCORE_BG, r)
        ui.text(surf, "Empty", (r.x + 20, r.centery), 30, ui.WHITE, anchor="midleft")
        ui.text(surf, "Press N to add a clue pack", (r.right - 20, r.centery), 22,
                ui.DOTS, anchor="midright", max_width=360)
        ui.dotted_line(surf, r.bottom - 1, r.x + 14, r.right - 14)
        if focused:
            ui.focus_ring(surf, r.inflate(-12, -8))


class ScoreLabel(Widget):
    role = "button"

    def __init__(self, rect, screen):
        super().__init__(rect, hint="Press Enter to toggle; context menu to share")
        self.screen = screen

    @property
    def label(self):
        st = self.screen.app.store
        if st.settings.show_solved:
            return f"You've solved {len(st.solved)} clues"
        left = self.screen.app.bank.unsolved(st.solved)
        return f"You have {left} clues left to solve"

    def activate(self):
        st = self.screen.app.store
        st.settings.show_solved = not st.settings.show_solved
        st.save()
        self.screen.app.say(self.label)

    def context(self):
        self.screen.app.copy(BRAG.format(n=len(self.screen.app.store.solved)))
        return True

    def draw(self, surf, focused):
        pygame.draw.rect(surf, ui.SCORE_BG, self.rect)
        ui.text(surf, self.label, (self.rect.x + 30, self.rect.centery), 36, ui.WHITE,
                anchor="midleft")
        if focused:
            ui.focus_ring(surf, self.rect.inflate(-8, -6))


class GamesListScreen(Screen):
    title = "Choose a Game"

    def __init__(self, app):
        super().__init__(app)
        self.pattern = ui.Patterned()
        self.scroll_area = pygame.Rect(0, 210, W, H - 210)
        self.build()
        self._last_section = None

    def build(self):
        self.widgets = [back_button(self, hint="Return to welcome screen"),
                        ScoreLabel((0, 124, W, 80), self)]
        for w in self.widgets:
            w.group = "top"
        y = self.scroll_area.y
        for sec in self.app.bank.sections:
            self.widgets.append(SectionHeader((0, y, W, 60), self, sec))
            y += 60
            if not sec.lists and not sec.builtin:
                self.widgets.append(EmptyCategoryRow((0, y, W, 90), self, sec))
                y += 90
            for wl in sec.lists:
                self.widgets.append(GameRow((0, y, W, 90), self, wl, sec))
                y += 90
        self.content_height = y - self.scroll_area.y

    def _focused_key(self):
        w = self.focused
        if isinstance(w, GameRow):
            return ("pack", w.wl.key)
        if isinstance(w, EmptyCategoryRow):
            return ("empty", w.section.id)
        if isinstance(w, SectionHeader):
            return ("section", w.section.id)
        return None

    def rebuild(self):
        key = self._focused_key()
        scroll = self.scroll
        self.build()
        self.scroll = scroll
        self.clamp_scroll()
        if key is not None:
            kind, value = key
            for w in self.focusables():
                if kind == "pack" and isinstance(w, GameRow) and w.wl.key == value:
                    self.set_focus(w, speak=False)
                    break
                if (kind == "section" and isinstance(w, SectionHeader)
                        and w.section.id == value):
                    self.set_focus(w, speak=False)
                    break
                if (kind == "empty" and isinstance(w, EmptyCategoryRow)
                        and w.section.id == value):
                    self.set_focus(w, speak=False)
                    break
        self.focus = max(0, min(self.focus, len(self.focusables()) - 1))
        self.ensure_visible(self.focused)

    def focus_section(self, section_id):
        for w in self.focusables():
            if (isinstance(w, (GameRow, EmptyCategoryRow))
                    and w.section.id == section_id):
                self.set_focus(w)
                return
        self.rebuild()

    def focus_first_pack(self, section):
        for w in self.focusables():
            if (isinstance(w, (GameRow, EmptyCategoryRow))
                    and w.section.id == section.id):
                self.set_focus(w)
                return
        self.app.say(f"{section.title} has no clue packs yet. Press N to add one.")

    def refresh(self, announce=False) -> bool:
        """Pick up changes in the Clue Packs folder; True if anything changed."""
        if not self.app.refresh_packs():
            return False
        self.rebuild()
        problems = self.app.custom.problems
        if announce:
            text = "Clue packs updated."
            if problems:
                text += f" {self._problem_text()}"
            self.app.say(f"{text} {self._describe(self.focused)}")
        return True

    def _problem_text(self):
        problems = self.app.custom.problems
        n = len(problems)
        return (f"{n} clue pack{' was' if n == 1 else 's were'} skipped: "
                + "; ".join(problems) + ".")

    def on_focus_gained(self):
        self.refresh(announce=True)

    def on_enter(self, announce=True):
        self.app.refresh_packs()
        self.build()
        # Start on the first game rather than the back button.
        self.focus = 2
        self.ensure_visible(self.focused)
        super().on_enter(announce)

    def announce_title(self):
        problems = f" {self._problem_text()}" if self.app.custom.problems else ""
        self.app.say(f"{self.title}. {self.widgets[1].label}.{problems} "
                     f"{self._describe(self.focused)}")

    def _describe(self, w):
        text = w.describe() if w else ""
        if isinstance(w, (GameRow, EmptyCategoryRow)):
            if w.section_title != self._last_section:
                heading = w.section_title
                if not w.section.builtin:
                    from .sharing import share_status
                    shared = share_status(self.app, section_id=w.section.id)
                    if shared:
                        heading += f", category {shared}"
                text = f"{heading}. {text}"
            self._last_section = w.section_title
        else:
            self._last_section = None
        return text

    def set_focus(self, widget_or_index, speak=True, interrupt=True):
        super().set_focus(widget_or_index, speak=False)
        if speak:
            self.app.say(self._describe(self.focused), interrupt)

    def on_resume(self):
        self.app.refresh_packs()
        self.rebuild()
        self._last_section = None
        self.app.say(f"{self.title}. {self._describe(self.focused)}")

    # -- edit actions -------------------------------------------------------

    def _section_of(self, w):
        if isinstance(w, (GameRow, EmptyCategoryRow, SectionHeader)):
            return w.section
        return None

    def _custom_section(self, w):
        section = self._section_of(w)
        return section if section is not None and not section.builtin else None

    def edit_category(self, section):
        from .editor import CategoryFormScreen
        category = self.app.custom.category(section.id)
        if category is not None:
            self.app.push(CategoryFormScreen(self.app, category))

    def edit(self, w):
        from .editor import CluePackEditorScreen
        if isinstance(w, GameRow):
            self.app.push(CluePackEditorScreen(self.app, w.wl))
        elif isinstance(w, EmptyCategoryRow):
            self.edit_category(w.section)
        else:
            self.app.say("Focus a game to edit it.")

    def restore(self, w):
        if not isinstance(w, GameRow):
            self.app.say("Focus a built-in clue pack to restore it.")
            return
        if not w.wl.builtin:
            self.app.say("This is a custom clue pack. Open it with E and use Delete Pack.")
            return
        if self.app.custom.override(w.wl.key) is None:
            self.app.say(f"{w.wl.name(self.app.store.settings.variant)} is already original.")
            return
        name = w.wl.name(self.app.store.settings.variant)

        def do_restore():
            self.app.custom.restore_override(w.wl.key)
            self.app.reload_bank()
            self.rebuild()
            self.app.say(f"Restored the original {name}.")

        self.app.push(ConfirmScreen(
            self.app, "Restore Original",
            f"Restore the original {name}? Your edits, including any clues you added, "
            "will be lost.", "Restore", do_restore))

    def new_pack(self, w):
        from .editor import PackFormScreen
        section = self._section_of(w)
        if section is None:
            self.app.say("Focus a game or category first.")
            return
        self.app.push(PackFormScreen(self.app, section.id, section.title))

    def new_category(self):
        from .editor import CategoryFormScreen
        self.app.push(CategoryFormScreen(self.app))

    def delete_category(self, section):
        def do_delete():
            name = section.title
            self.app.custom.remove_category(section.id)
            self.app.reload_bank()
            self.rebuild()
            self.app.say(f"Deleted the category {name} and its clue packs.")

        self.app.push(ConfirmScreen(
            self.app, "Delete Category",
            f"Delete the category {section.title} and all its clue packs? "
            "This can't be undone.", "Delete", do_delete))

    def share(self, w, category=False):
        from .sharing import share
        section = self._custom_section(w)
        if category:
            if section is None:
                self.app.say("Focus a clue pack in a custom category to share the category.")
            else:
                share(self.app, section_id=section.id)
        elif isinstance(w, GameRow):
            if w.wl.builtin and not w.wl.edited:
                self.app.say("This is an original built-in pack. Edit it with E first, "
                             "then share your edited copy.")
            else:
                share(self.app, key=w.wl.key)
        elif isinstance(w, EmptyCategoryRow):
            self.app.say("Add a clue pack with clues before sharing this category.")
        else:
            self.app.say("Focus a clue pack to share it.")

    def key(self, ev):
        k, mods = ev.key, ev.mod
        cmd = mods & (pygame.KMOD_CTRL | pygame.KMOD_META | pygame.KMOD_ALT)
        w = self.focused
        if not cmd:
            if k == pygame.K_e:
                section = self._custom_section(w)
                if mods & pygame.KMOD_SHIFT:
                    if section is not None:
                        self.edit_category(section)
                    else:
                        self.app.say("Focus a clue pack in a custom category to rename it.")
                else:
                    self.edit(w)
                return
            if k == pygame.K_r:
                self.restore(w)
                return
            if k == pygame.K_n:
                if mods & pygame.KMOD_SHIFT:
                    self.new_category()
                else:
                    self.new_pack(w)
                return
            if k == pygame.K_o:
                self.app.open_packs_folder()
                return
            if k == pygame.K_g:
                self.app.open_community()
                return
            if k == pygame.K_u:
                self.share(w, category=bool(mods & pygame.KMOD_SHIFT))
                return
            if k == pygame.K_DELETE:
                section = self._custom_section(w)
                if mods & pygame.KMOD_SHIFT and section is not None:
                    self.delete_category(section)
                    return
                if isinstance(w, EmptyCategoryRow):
                    self.delete_category(w.section)
                    return
        rows = [r for r in self.focusables()
                if isinstance(r, (GameRow, EmptyCategoryRow))]
        if k in (pygame.K_PAGEDOWN, pygame.K_PAGEUP) and rows:
            # Jump to the first game of the next/previous section.
            cur = self.focused
            secs = []
            for r in rows:
                if not secs or secs[-1][0] != r.section.id:
                    secs.append((r.section.id, r))
            current = (cur.section.id
                       if isinstance(cur, (GameRow, EmptyCategoryRow, SectionHeader))
                       else None)
            idx = next((i for i, (sid, _) in enumerate(secs) if sid == current), -1)
            idx = idx + (1 if k == pygame.K_PAGEDOWN else -1)
            idx = max(0, min(idx, len(secs) - 1))
            self.set_focus(secs[idx][1])
            return
        super().key(ev)

    def draw_background(self, surf):
        ui.red_background(surf, self.pattern)

    def draw(self, surf):
        super().draw(surf)
        ui.header(surf, "Choose a Game")
        for w in self.widgets[:2]:
            w.draw(surf, w is self.focused and self.app.show_focus)


# ---------------------------------------------------------------------------
# Help / How to Play
# ---------------------------------------------------------------------------

HELP = [
    ("Select the game you want to play, or Quick Play for a random category each round. "
     "Each round will have 6 clues you need to solve.", None),
    (None, ("clues.png", "Image of clue list")),
    ("Use the letter grid to type out an answer. If your answer is correct those letters "
     "will disappear. When you've answered all the questions on screen, another round "
     "will start.", None),
    ("Use the delete button to remove the last letter from your guess, or press "
     "Shift+Backspace to clear all the letters.", None),
    (None, ("letters.png", "Image of letter grid")),
    ("You can click on a clue, or press Enter on it, to reveal a hint. Answer enough "
     "questions and you'll receive a hint upgrade!", None),
    (None, ("hint.png", "Image of hint being revealed")),
    ("Right-click a clue, or press the context menu key or Shift+F10 on it, to copy a "
     "message asking your friends for help.", None),
    ("On the Choose a Game screen you can click on your score to toggle the display. "
     "Page Up and Page Down jump to the previous or next category; this works in "
     "Community Clue Packs too.", None),
    ("You can also make your own clues. On Choose a Game, press E on a game to open the "
     "clue editor. Every change is saved straight away, and a built-in game keeps its "
     "place in the list; press R to restore its original clues. Press N to add a new "
     "clue pack to the selected category, or Shift+N to make a new category. "
     "Categories are spoken as groups when you move into their clue packs. An empty "
     "custom category has an Empty item; press N on it to add the first clue pack.",
     None),
    ("In the editor, press Add Clue to type a clue and its answer, Enter or E to edit "
     "a clue, and Delete to remove it. A pack's answers all have the same number of "
     "letters, and no two clues in a pack may share an answer. The clue form follows "
     "the English variant in Settings. If the clue or answer is different in the other "
     "variant, turn on Different US clue or Different US answer (or Different UK when "
     "using US spelling). Otherwise the same wording is used for both.", None),
    ("Your clue packs are files in the Clue Packs folder; press O on Choose a Game to "
     "open it. To share a pack, give someone its file. Files you put in the folder "
     "appear in Choose a Game straight away, with no importing. To manage a custom "
     "category from one of its packs, press Shift+E to rename it or Shift+Delete to "
     "remove it.", None),
    ("Press G on Choose a Game for Community Clue Packs: packs shared by other "
     "players, grouped by category, which you can install and update with Enter, or "
     "remove with Delete. When the game starts it tells you about new community "
     "packs and updates to the ones you have.", None),
    ("Press U on one of your packs, or Shift+U for its whole category, to share it "
     "with everyone on GitHub. You can add a short description for other players. "
     "The first time, the game shows a code to enter in your browser to sign in. "
     "Sharing the same pack again updates your pull request while it is waiting for "
     "review. Your packs then say whether they are waiting for review, shared, or "
     "changed since you shared them, and the game tells you when one is accepted.",
     None),
    (None, ("score1.png", "Image of clues remaining counter")),
    (None, ("score2.png", "Image of solved clues score")),
    ("Right-click your score to copy a message showing your friends how clever you are.",
     None),
    ("Keyboard: Tab and Shift+Tab move between groups, such as the clues, your guess and "
     "the letter grid. The arrow keys move between items. Enter or Space "
     "activates. Escape goes back. F1 opens this help.", None),
    ("In a game, just type letters to pick them from the grid. Backspace deletes the last "
     "letter and Shift+Backspace clears your guess. Number keys 1 to 6 give a hint for that "
     "clue. Control+N starts a new game, after asking you to confirm. F2 reads your guess, F3 reads the clues left and F4 "
     "reads the letters left in the grid. In the letter grid, the arrow keys move between "
     "tiles and Enter picks the tile. Set Letter grid navigation to Flick in Settings "
     "to skip blank tiles and wrap around, like flicking with VoiceOver.", None),
    ("Enjoy!", None),
]

CREDITS = [
    "Made by Andrew Tetlaw.",
    "Graphic Design by Adrian Lynch of Millstream.",
    "Clues by Kristine Tetlaw.",
    "Many hours of game testing by the Tetlaw, Lynch and Slater families.",
    "This game uses the following Creative Commons licensed resources:",
    "Checkmark from Iconic by P.J. Onori.",
    "Jingle_4.wav by spazzo_1493.",
    "mouse click.wav by THE_bizniss.",
    "Desktop port: faithful recreation of the original iOS game, using its original "
    "clues, art and sounds.",
]


class HelpScreen(Screen):
    title = "How to Play"

    def __init__(self, app):
        super().__init__(app)
        self.scroll_area = pygame.Rect(0, 124, W, 870)
        self.credits = False
        self.build()

    def build(self):
        self.widgets = [back_button(self, hint="Return to previous screen")]
        x, width = 30, W - 60
        y = self.scroll_area.y + 10
        items = [(c, None) for c in CREDITS] if self.credits else HELP
        for para, img in items:
            if img:
                name, alt = img
                im = ui.image(name)
                h = im.get_height() * 564 // im.get_width() + 8
                w = TextItem((x, y, 572, h), alt, image_name=name)
            else:
                h = TextItem.measure(para, width)
                w = TextItem((x, y, width, h), para)
            w.scrolls = True
            w.group = "text"
            self.widgets.append(w)
            y += h + 24
        self.content_height = y - self.scroll_area.y
        self.scroll = 0
        self.widgets += [
            Button((30, 1010, 280, 60), "Help" if self.credits else "Credits",
                   self.toggle, icon="icon-info.png", style="pill",
                   hint="Shows the credits screen"),
            Button((330, 1010, 280, 60), "Tell Your Friends", self.tell_friends,
                   icon="icon-twitter.png", style="pill",
                   hint="Copies a message to the clipboard"),
        ]
        for w in self.widgets[-2:]:
            w.group = "buttons"

    @property
    def title(self):
        return "Credits" if self.credits else "How to Play"

    def toggle(self):
        self.credits = not self.credits
        self.build()
        self.focus = 1
        self.app.say(f"{self.title}. {self.focused.describe()}")

    def tell_friends(self):
        self.app.copy(TELL_FRIENDS)

    def on_enter(self, announce=True):
        self.focus = 1
        super().on_enter(announce)

    def draw_background(self, surf):
        surf.fill(ui.CLUE_BG)

    def draw(self, surf):
        super().draw(surf)
        ui.header(surf, self.title)
        self.widgets[0].draw(surf, self.widgets[0] is self.focused and self.app.show_focus)


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------


class SettingsScreen(Screen):
    title = "Settings"

    def __init__(self, app):
        super().__init__(app)
        s = app.store.settings

        def setter(attr, announce=None):
            def set_(v):
                setattr(s, attr, v)
                app.store.save()
                if attr == "speech_mode":
                    app.speech.mode = v
                    if v == speech.OFF:
                        return
                self.app.say(self.focused.describe())
            return set_

        self.widgets = [
            back_button(self, hint="Return to previous screen"),
            Switch((40, 160, 560, 80), "Sounds", lambda: s.sounds, setter("sounds"),
                   hint="Enable sound effects"),
            Choice((40, 260, 560, 80), "English variant", [("en_GB", "UK"), ("en_US", "US")],
                   lambda: s.variant, setter("variant")),
            Switch((40, 360, 560, 80), "Tile Alphabetically", lambda: s.tile_alphabetically,
                   setter("tile_alphabetically"), hint="Sort letters alphabetically"),
            Choice((40, 450, 560, 120), "Speech",
                   [(m, speech.MODE_NAMES[m]) for m in speech.MODES],
                   lambda: s.speech_mode, setter("speech_mode"), stacked=True),
            Choice((40, 600, 560, 120), "Letter grid navigation",
                   [("grid", "Grid"), ("flick", "Flick, skips blanks")],
                   lambda: "flick" if s.grid_flick else "grid",
                   lambda v: setter("grid_flick")(v == "flick"), stacked=True,
                   hint="Flick skips blank tiles and wraps around"),
            Switch((40, 790, 560, 70), "Check for updates", lambda: s.check_updates,
                   setter("check_updates"),
                   hint="Checks GitHub for game and clue pack updates when the game starts"),
            Button((40, 880, 270, 60), "Check for Updates", self.check_updates,
                   style="pill", size=26, hint="Looks for a new version now"),
            Button((330, 880, 270, 60), "Reset Clues", self.reset, icon="icon-reset.png",
                   style="pill", size=26, hint="Marks every clue as unsolved"),
        ]
        from . import online
        if online.saved_token():
            self.widgets.append(Button((40, 960, 560, 60), "Sign Out of GitHub",
                                       self.sign_out, style="pill", size=26,
                                       hint="Forgets the sign-in used for sharing"))
        self.widgets.append(TextItem((40, 1060, 560, 40), f"Version {__version__}", size=28))
        for w in self.widgets[-4:-1]:
            if isinstance(w, Button):
                w.group = "buttons"

    def check_updates(self):
        from .sharing import check_for_updates
        check_for_updates(self.app)

    def sign_out(self):
        from . import online
        online.save_token(None)
        button = self.focused
        self.widgets.remove(button)
        self.set_focus(self.widgets[-1], speak=False)
        self.app.say("Signed out of GitHub.")

    def on_enter(self, announce=True):
        self.focus = 1
        super().on_enter(announce)

    def reset(self):
        def do_reset():
            self.app.store.reset()
            self.app.say("All clues have been reset.")

        self.app.push(ConfirmScreen(
            self.app, "Reset Clues",
            f"Reset all {self.app.bank.total} clues to unsolved? This can't be undone.",
            "Reset", do_reset))

    def draw_background(self, surf):
        surf.fill(ui.CLUE_BG)

    def draw(self, surf):
        super().draw(surf)
        ui.header(surf, "Settings")
        backend = self.app.speech.backend_name
        ui.text(surf, f"Speaking with: {backend}", (40, 735), 26, ui.WHITE)


class ConfirmScreen(Screen):
    def __init__(self, app, title, message, ok_label, on_ok):
        super().__init__(app)
        self.title, self.on_ok = title, on_ok
        self.message = message
        self.widgets = [
            TextItem((80, 420, 480, TextItem.measure(message, 480, 32)), message, size=32),
            Button((80, 640, 220, 80), "Cancel", self.back, style="pill"),
            Button((340, 640, 220, 80), ok_label, self.ok, style="pill"),
        ]

    def on_enter(self, announce=True):
        self.focus = 1
        self.app.say(f"{self.title}. {self.message} {self.focused.describe()}")

    def ok(self):
        self.app.pop(resume=False)
        self.on_ok()

    def draw(self, surf):
        self.app.draw_below(self, surf)
        veil = pygame.Surface((W, H), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 160))
        surf.blit(veil, (0, 0))
        pygame.draw.rect(surf, ui.SCORE_BG, (50, 330, 540, 430), border_radius=16)
        pygame.draw.rect(surf, ui.WHITE, (50, 330, 540, 430), 3, border_radius=16)
        ui.text(surf, self.title, (W // 2, 380), 40, ui.WHITE, anchor="center")
        for w in self.widgets:
            w.draw(surf, w is self.focused and self.app.show_focus)


class AlertScreen(ConfirmScreen):
    """A message with a single OK button. ``intro`` is spoken before the title."""

    def __init__(self, app, title, message, intro=""):
        super().__init__(app, title, message, "OK", lambda: None)
        self.intro = intro
        self.widgets = [self.widgets[0],
                        Button((210, 640, 220, 80), "OK", self.ok, style="pill")]

    def on_enter(self, announce=True):
        self.focus = 1
        pre = f"{self.intro} " if self.intro else ""
        self.app.say(f"{pre}{self.title}. {self.message} {self.focused.describe()}")

    def ok(self):
        self.app.pop(resume=False)
        self.app.say("OK")

    def back(self):
        self.ok()
