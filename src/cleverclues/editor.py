"""The self-voicing clue editor: packs, clues, categories and sharing.

Visual and spoken matter equally here. Every control is a normal focusable
widget with a spoken description, text fields echo what is typed, and every
change is written to the custom clues file immediately.
"""

from __future__ import annotations

import uuid

import pygame

from . import ui
from .custom import (clue_answer, localized_values, normalize_answer,
                     other_locale, section_id_for, validate_answer, variant_name)
from .data import Clue
from .ui import H, W, Button, Choice, Screen, Switch, TextEntry, TextItem, Widget

EDITOR_TOP = 292
ROW_H = 96
EDITOR_BOTTOM = 832


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def back_button(screen, hint="Return to the previous screen"):
    return Button((0, 50, 88, 80), "Back", screen.back, icon="icon-back.png", hint=hint)


def plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


# ---------------------------------------------------------------------------
# A clue row in the editor
# ---------------------------------------------------------------------------


class EditorClueRow(Widget):
    role = "button"
    group = "clues"
    scrolls = True

    def __init__(self, screen, index):
        super().__init__((0, EDITOR_TOP + index * ROW_H, W, ROW_H))
        self.screen, self.index = screen, index

    @property
    def clue(self):
        return self.screen.current().clues[self.index]

    @property
    def label(self):
        return self.clue.clue(self.screen.variant)

    def state(self):
        wl = self.screen.current()
        answer = clue_answer(self.clue, self.screen.variant)
        return f"clue {self.index + 1} of {len(wl.clues)}, answer {answer}"

    def activate(self):
        self.screen.edit_clue(self.index)

    def key(self, ev):
        if ev.key == pygame.K_DELETE and not ev.mod & (pygame.KMOD_CTRL | pygame.KMOD_META):
            self.screen.delete_clue(self.index)
            return True
        return False

    def draw(self, surf, focused):
        r = self.rect
        if focused:
            pygame.draw.rect(surf, ui.SCORE_BG, r)
        ui.text(surf, str(self.index + 1), (r.x + 20, r.centery), 26, ui.DOTS, anchor="midleft")
        ui.text(surf, self.label, (r.x + 58, r.centery), 30, ui.WHITE, anchor="midleft",
                max_width=370)
        ui.text(surf, clue_answer(self.clue, self.screen.variant),
                (r.right - 20, r.centery), 32, ui.FOCUS, kind="condensed", anchor="midright")
        ui.dotted_line(surf, r.bottom - 1, r.x + 20, r.right - 20)
        if focused:
            ui.focus_ring(surf, r.inflate(-8, -10))


# ---------------------------------------------------------------------------
# The pack editor
# ---------------------------------------------------------------------------


class CluePackEditorScreen(Screen):
    def __init__(self, app, wl):
        super().__init__(app)
        self.pattern = ui.Patterned()
        self.pack_key = wl.key
        self.section_id = wl.section_id
        self.builtin = wl.builtin
        self.wl = wl
        self.scroll_area = pygame.Rect(0, EDITOR_TOP, W, EDITOR_BOTTOM - EDITOR_TOP)
        self.back_btn = back_button(self)
        self.back_btn.group = "top"
        self.build()

    # -- state --------------------------------------------------------------

    @property
    def variant(self):
        return self.app.store.settings.variant

    @property
    def title(self):
        return self.current().name(self.variant)

    def current(self):
        return self.app.bank.lists.get(self.pack_key, self.wl)

    def build(self):
        self.wl = self.current()
        wl = self.wl
        self.rows = [EditorClueRow(self, i) for i in range(len(wl.clues))]
        self.content_height = len(self.rows) * ROW_H

        self.summary = TextItem(
            (20, 132, 600, 56),
            f"{plural(len(wl.clues), 'clue')}, {plural(wl.length, 'letter')} per answer"
            + (", edited copy of a built-in pack" if wl.edited else "")
            + (", custom pack" if not wl.builtin else ""),
            size=26)
        self.summary.group = "info"
        lengths = sorted(set(range(3, 13)) | {wl.length})
        self.length_choice = Choice(
            (20, 194, 600, 86), "Letters per answer",
            [(str(n), str(n)) for n in lengths],
            lambda: str(self.current().length), self.change_length,
            hint="Every answer in a pack has the same number of letters")
        self.length_choice.group = "info"

        self.add_btn = Button((20, 842, 290, 64), "Add Clue", self.add_clue, style="pill",
                              size=26, hint="Adds a new clue and answer to this pack")
        self.share_btn = Button((330, 842, 290, 64), "Share on GitHub", self.share,
                                style="pill", size=26,
                                hint="Offers this pack to every player as a GitHub pull request")
        self.rename_btn = Button((20, 916, 290, 64), "Rename Pack", self.rename, style="pill",
                                 size=26, hint="Changes the pack name and answer length")
        if wl.builtin:
            self.delete_btn = Button((330, 916, 290, 64), "Restore Original", self.restore,
                                     icon="icon-restore.png", style="pill", size=26,
                                     hint="Discards your edits to this built-in pack")
        else:
            self.delete_btn = Button((330, 916, 290, 64), "Delete Pack", self.delete_pack,
                                     icon="icon-delete.png", style="pill", size=26,
                                     hint="Removes this pack and its clues")
        self.folder_btn = Button((20, 990, 600, 64), "Open Clue Packs Folder",
                                 self.app.open_packs_folder, style="pill", size=26,
                                 hint="Shows the folder holding your clue pack files")
        for button in (self.add_btn, self.share_btn, self.rename_btn,
                       self.delete_btn, self.folder_btn):
            button.group = "actions"
        self.hint = TextItem(
            (20, 1062, 600, 58),
            "Enter or E edits a clue. Delete removes it. Changes are saved automatically.",
            size=22)
        self.hint.focusable = False

        self.widgets = [self.back_btn, self.summary, self.length_choice]
        if not self.rows:
            empty = TextItem((20, EDITOR_TOP + 10, 600, 90),
                             "This pack has no clues yet. Use Add Clue to add the first one.",
                             size=28)
            empty.group = "clues"
            empty.scrolls = True
            self.widgets.append(empty)
        self.widgets += self.rows
        self.widgets += [self.add_btn, self.share_btn, self.rename_btn,
                         self.delete_btn, self.folder_btn, self.hint]

    def rebuild(self):
        self.build()
        self.focus = max(0, min(self.focus, len(self.focusables()) - 1))
        self.ensure_visible(self.focused)
        self.clamp_scroll()

    def focus_clue(self, index):
        if self.rows:
            i = max(0, min(index, len(self.rows) - 1))
            self.set_focus(self.rows[i], speak=False)

    # -- lifecycle ----------------------------------------------------------

    def on_enter(self, announce=True):
        if self.rows:
            self.set_focus(self.rows[0], speak=False)
        else:
            self.set_focus(self.add_btn, speak=False)
        if announce:
            self.announce_title()

    def announce_title(self):
        wl = self.current()
        self.app.say(f"{self.title}. {plural(len(wl.clues), 'clue')}, "
                     f"{plural(wl.length, 'letter')} per answer. "
                     f"{self.focused.describe() if self.focused else ''}")

    def on_resume(self):
        w = self.focused
        index = w.index if isinstance(w, EditorClueRow) else None
        self.build()
        if index is not None:
            self.focus_clue(index)
        else:
            self.focus = max(0, min(self.focus, len(self.focusables()) - 1))
        self.ensure_visible(self.focused)
        self.clamp_scroll()
        self.app.say(f"{self.title}. {self.focused.describe() if self.focused else ''}")

    # -- writing ------------------------------------------------------------

    def write_pack(self, clues, name=None, length=None):
        wl = self.current()
        name = name if name is not None else wl.name(self.variant)
        length = length if length is not None else wl.length
        if wl.builtin:
            self.app.custom.save_override(self.pack_key, name, length, clues)
        else:
            self.app.custom.save_pack(self.pack_key, self.section_id, name, length, clues)
        self.app.reload_bank()
        self.wl = self.app.bank.lists.get(self.pack_key, wl)
        return self.wl

    # -- actions ------------------------------------------------------------

    def add_clue(self):
        self.app.push(ClueFormScreen(self.app, self, None))

    def edit_clue(self, index):
        if 0 <= index < len(self.current().clues):
            self.app.push(ClueFormScreen(self.app, self, index))

    def save_clue(self, index, text, answer, other_text=None, other_answer=None):
        """Store a new or edited clue. Returns the clue's index.

        ``other_text`` and ``other_answer`` are the optional alternate variant.
        When they are None the same text and answer are used for both variants.
        """
        wl = self.current()
        variant = self.variant
        texts = localized_values(variant, text, other_text)
        answers = localized_values(variant, answer, other_answer)
        if index is None:
            clue = Clue(f"{self.pack_key}-{uuid.uuid4().hex[:8]}", texts, answers)
            clues = list(wl.clues) + [clue]
            index = len(clues) - 1
        else:
            old = wl.clues[index]
            clues = list(wl.clues)
            clues[index] = Clue(old.id, texts, answers)
        self.write_pack(clues)
        return index

    def delete_clue(self, index):
        from .screens import ConfirmScreen

        wl = self.current()
        if not (0 <= index < len(wl.clues)):
            return
        clue = wl.clues[index]

        def do_delete():
            clues = list(self.current().clues)
            del clues[index]
            self.write_pack(clues)
            self.rebuild()
            self.focus_clue(min(index, len(clues) - 1))
            self.app.say(f"Deleted the clue {clue.clue(self.variant)!r}. "
                         f"{plural(len(clues), 'clue')} left.")

        self.app.push(ConfirmScreen(
            self.app, "Delete Clue",
            f"Delete the clue {clue.clue(self.variant)!r} "
            f"with the answer {clue_answer(clue, self.variant)}?",
            "Delete", do_delete))

    def change_length(self, value):
        new = int(value)
        wl = self.current()
        wrong = [c for c in wl.clues
                 if any(len(a) != new for a in c.answers.values())]
        if wrong:
            self.rebuild()
            self.set_focus(self.length_choice, speak=False)
            self.app.say(f"Every answer must be {new} letters, but "
                         f"{plural(len(wrong), 'clue')} in this pack is not. "
                         "Edit or remove those clues first.")
            return
        self.write_pack(list(wl.clues), length=new)
        self.rebuild()
        self.set_focus(self.length_choice, speak=False)
        self.app.say(f"Answers are now {plural(new, 'letter')} long.")

    def rename(self):
        wl = self.current()
        section = next((s for s in self.app.bank.sections
                        if s.id == self.section_id), None)
        self.app.push(PackFormScreen(
            self.app, self.section_id,
            section.title if section else wl.name(self.variant),
            key=self.pack_key, name=wl.name(self.variant), length=wl.length,
            clues=list(wl.clues)))

    def restore(self):
        from .screens import ConfirmScreen

        pack = self.app.custom.override(self.pack_key)
        if pack is None:
            self.app.say("This is already the original built-in pack.")
            return

        def do_restore():
            self.app.custom.restore_override(self.pack_key)
            self.app.reload_bank()
            self.rebuild()
            self.focus_clue(0)
            self.app.say(f"Restored the original {self.title}. "
                         "Your edits have been discarded.")

        self.app.push(ConfirmScreen(
            self.app, "Restore Original",
            f"Restore the original {self.title}? Your edits, including any clues "
            "you added, will be lost.", "Restore", do_restore))

    def delete_pack(self):
        from .screens import ConfirmScreen

        name = self.title

        def do_delete():
            self.app.custom.remove_pack(self.pack_key)
            self.app.reload_bank()
            self.app.pop(resume=False)
            below = self.app.screen
            if hasattr(below, "rebuild"):
                below.rebuild()
            if hasattr(below, "focus_section"):
                below.focus_section(self.section_id)
            self.app.say(f"Deleted the clue pack {name}.")

        self.app.push(ConfirmScreen(
            self.app, "Delete Pack",
            f"Delete the clue pack {name} and all {plural(len(self.current().clues), 'clue')}? "
            "This can't be undone.", "Delete", do_delete))

    def share(self):
        from .sharing import share
        wl = self.current()
        if wl.builtin and not wl.edited:
            self.app.say("This is the original built-in pack. Change a clue first, "
                         "then share your edited copy.")
            return
        share(self.app, key=self.pack_key)

    # -- frame --------------------------------------------------------------

    def key(self, ev):
        if ev.key == pygame.K_e and not ev.mod & (pygame.KMOD_CTRL | pygame.KMOD_META):
            w = self.focused
            if isinstance(w, EditorClueRow):
                self.edit_clue(w.index)
                return
        super().key(ev)

    def draw_background(self, surf):
        surf.fill(ui.CLUE_BG)

    def draw(self, surf):
        super().draw(surf)
        ui.header(surf, self.title)
        self.back_btn.draw(surf, self.back_btn is self.focused and self.app.show_focus)


# ---------------------------------------------------------------------------
# Dialogs
# ---------------------------------------------------------------------------


class DialogScreen(Screen):
    """A modal panel drawn over the screen below, with fields and buttons."""

    panel = pygame.Rect(30, 180, 580, 800)

    def __init__(self, app, title):
        super().__init__(app)
        self.title = title

    def on_enter(self, announce=True):
        self.focus = 0
        if announce:
            self.app.say(f"{self.title}. {self.focused.describe() if self.focused else ''}")

    def submit(self):
        pass

    def key(self, ev):
        if ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER) and isinstance(self.focused, TextEntry):
            self.submit()
            return
        super().key(ev)

    def draw(self, surf):
        self.app.draw_below(self, surf)
        veil = pygame.Surface((W, H), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 170))
        surf.blit(veil, (0, 0))
        pygame.draw.rect(surf, ui.SCORE_BG, self.panel, border_radius=16)
        pygame.draw.rect(surf, ui.WHITE, self.panel, 3, border_radius=16)
        ui.text(surf, self.title, (W // 2, self.panel.y + 44), 36, ui.WHITE, anchor="center")
        for w in self.widgets:
            if w.visible:
                w.draw(surf, w is self.focused and self.app.show_focus)


class ClueFormScreen(DialogScreen):
    def __init__(self, app, editor, index):
        editing = index is not None
        variant = editor.variant
        self.variant = variant
        self.variant_name = variant_name(variant)
        self.other_name = variant_name(other_locale(variant))
        super().__init__(app, f"{'Edit' if editing else 'Add'} {self.variant_name} Clue")
        self.panel = pygame.Rect(30, 90, 580, 0)
        self.editor, self.index = editor, index
        wl = editor.current()
        self.length = wl.length
        self.pack_name = wl.name(variant)
        other = other_locale(variant)
        if editing:
            clue = wl.clues[index]
            self.text = clue.clue(variant)
            self.answer = clue_answer(clue, variant)
            self.alt_text = clue.texts.get(other, "")
            self.alt_answer = clue.answers.get(other, "")
            self.exclude_id = clue.id
        else:
            self.text = ""
            self.answer = ""
            self.alt_text = ""
            self.alt_answer = ""
            self.exclude_id = None
        # Existing variants that really differ start expanded, so both can be edited.
        self.alt_text_on = bool(self.alt_text and self.alt_text != self.text)
        self.alt_answer_on = bool(self.alt_answer and self.alt_answer != self.answer)

        self.clue_entry = TextEntry(
            (70, 0, 500, 96), "Clue", lambda: self.text, self.set_text,
            max_length=160, say=app.say,
            hint="The clue as it appears in the game")
        self.clue_variant_switch = Switch(
            (70, 0, 500, 46), f"Different {self.other_name} clue",
            lambda: self.alt_text_on, self.set_alt_text,
            hint=f"Turn on to give this clue a different {self.other_name} wording")
        self.alt_clue_entry = TextEntry(
            (70, 0, 500, 96), f"{self.other_name} clue",
            lambda: self.alt_text, self.set_alt_text_value, max_length=160, say=app.say,
            hint=f"The clue as it appears with {self.other_name} spelling")
        self.alt_clue_entry.visible = self.alt_text_on
        self.answer_entry = TextEntry(
            (70, 0, 500, 96), "Answer", lambda: self.answer, self.set_answer,
            max_length=self.length, uppercase=True, letters_only=True, say=app.say,
            hint=f"Exactly {self.length} letters, and not used by another clue")
        self.answer_variant_switch = Switch(
            (70, 0, 500, 46), f"Different {self.other_name} answer",
            lambda: self.alt_answer_on, self.set_alt_answer,
            hint=f"Turn on to give this clue a different {self.other_name} answer")
        self.alt_answer_entry = TextEntry(
            (70, 0, 500, 96), f"{self.other_name} answer",
            lambda: self.alt_answer, self.set_alt_answer_value,
            max_length=self.length, uppercase=True, letters_only=True, say=app.say,
            hint=f"Exactly {self.length} letters")
        self.alt_answer_entry.visible = self.alt_answer_on
        self.error_text = ""
        self.error = TextItem((70, 0, 500, 76), lambda: self.error_text, size=26)
        self.error.focusable = False
        self.save_btn = Button((70, 0, 230, 72), "Save", self.submit, style="pill",
                               size=28)
        self.cancel_btn = Button((330, 0, 230, 72), "Cancel", self.back, style="pill",
                                 size=28)
        self.save_btn.group = self.cancel_btn.group = "form-buttons"
        self.hint = TextItem(
            (70, 0, 500, 64),
            f"{self.pack_name}, {plural(self.length, 'letter')} per answer. "
            f"Using {self.variant_name} spelling. Enter saves, Escape cancels.", size=21)
        self.hint.focusable = False
        self.widgets = [self.clue_entry, self.clue_variant_switch, self.alt_clue_entry,
                        self.answer_entry, self.answer_variant_switch,
                        self.alt_answer_entry, self.error, self.save_btn,
                        self.cancel_btn, self.hint]
        self.layout()

    def layout(self):
        """Place the fields, hiding the alternate variant unless it is switched on."""
        x, w = 70, 500
        y = self.panel.y + 100
        self.clue_entry.rect = pygame.Rect(x, y, w, 96)
        y += 104
        self.clue_variant_switch.rect = pygame.Rect(x, y, w, 46)
        y += 54
        if self.alt_text_on:
            self.alt_clue_entry.rect = pygame.Rect(x, y, w, 96)
            y += 104
        self.answer_entry.rect = pygame.Rect(x, y, w, 96)
        y += 104
        self.answer_variant_switch.rect = pygame.Rect(x, y, w, 46)
        y += 54
        if self.alt_answer_on:
            self.alt_answer_entry.rect = pygame.Rect(x, y, w, 96)
            y += 104
        self.error.rect = pygame.Rect(x, y, w, 76)
        y += 84
        self.save_btn.rect = pygame.Rect(x, y, 230, 72)
        self.cancel_btn.rect = pygame.Rect(330, y, 230, 72)
        y += 80
        self.hint.rect = pygame.Rect(x, y, w, 64)
        self.panel.height = y + 64 + 16 - self.panel.y

    def set_text(self, value):
        self.text = value

    def set_answer(self, value):
        self.answer = value

    def set_alt_text_value(self, value):
        self.alt_text = value

    def set_alt_answer_value(self, value):
        self.alt_answer = value

    def set_alt_text(self, on):
        self.alt_text_on = on
        if on and not self.alt_text.strip():
            self.alt_text = self.text
        self.alt_clue_entry.visible = on
        self.layout()
        if on:
            self.app.say(f"Different {self.other_name} clue on. "
                         f"{self.other_name} clue field added below.")
        else:
            self.app.say(f"Different {self.other_name} clue off. "
                         "The same clue will be used for both variants.")

    def set_alt_answer(self, on):
        self.alt_answer_on = on
        if on and not self.alt_answer.strip():
            self.alt_answer = self.answer
        self.alt_answer_entry.visible = on
        self.layout()
        if on:
            self.app.say(f"Different {self.other_name} answer on. "
                         f"{self.other_name} answer field added below.")
        else:
            self.app.say(f"Different {self.other_name} answer off. "
                         "The same answer will be used for both variants.")

    def submit(self):
        text = " ".join(self.text.split())
        if not text:
            return self.problem("Type a clue.", self.clue_entry)
        answer = normalize_answer(self.answer)
        clues = self.editor.current().clues
        problem = validate_answer(clues, answer, self.length, self.exclude_id,
                                  self.variant)
        if problem:
            return self.problem(problem, self.answer_entry)
        other_text = other_answer = None
        if self.alt_text_on:
            other_text = " ".join(self.alt_text.split())
            if not other_text:
                return self.problem(f"Type the {self.other_name} clue.",
                                    self.alt_clue_entry)
        if self.alt_answer_on:
            other_answer = normalize_answer(self.alt_answer)
            problem = validate_answer(clues, other_answer, self.length,
                                      self.exclude_id, self.variant)
            if problem:
                return self.problem(problem, self.alt_answer_entry)
        index = self.editor.save_clue(self.index, text, answer, other_text, other_answer)
        self.app.pop(resume=False)
        self.editor.rebuild()
        self.editor.focus_clue(index)
        verb = "added" if self.index is None else "saved"
        self.app.say(f"Clue {verb}. {self.editor.focused.describe()}")

    def problem(self, message, field):
        self.error_text = message
        self.app.say(message)
        self.set_focus(field, speak=False)


class PackFormScreen(DialogScreen):
    def __init__(self, app, section_id, section_title, key=None, name="",
                 length=5, clues=None):
        super().__init__(app, "Rename Pack" if key else "New Clue Pack")
        self.panel = pygame.Rect(30, 220, 580, 700)
        self.section_id, self.section_title = section_id, section_title
        self.pack_key = key
        self.name = name
        self.length = length
        self.clues = list(clues or [])
        self.name_entry = TextEntry(
            (70, 330, 500, 108), "Pack name", lambda: self.name, self.set_name,
            max_length=60, say=app.say, hint="Shown in Choose a Game")
        options = sorted(set(range(3, 13)) | {self.length})
        self.length_choice = Choice(
            (70, 458, 500, 96), "Letters per answer",
            [(str(n), str(n)) for n in options],
            lambda: str(self.length), self.set_length,
            hint="Every clue in the pack gets an answer this long")
        self.error_text = ""
        self.error = TextItem((70, 576, 500, 76), lambda: self.error_text, size=26)
        self.error.focusable = False
        self.save_btn = Button((70, 674, 230, 72), "Save" if key else "Create",
                               self.submit, style="pill", size=28)
        self.cancel_btn = Button((330, 674, 230, 72), "Cancel", self.back, style="pill",
                                 size=28)
        self.save_btn.group = self.cancel_btn.group = "form-buttons"
        self.hint = TextItem(
            (70, 772, 500, 80),
            f"In {self.section_title}. Enter saves, Escape cancels.", size=22)
        self.hint.focusable = False
        self.widgets = [self.name_entry, self.length_choice, self.error,
                        self.save_btn, self.cancel_btn, self.hint]

    def set_name(self, value):
        self.name = value

    def set_length(self, value):
        self.length = int(value)
        self.app.say(f"{self.length} letters per answer")

    def submit(self):
        name = " ".join(self.name.split())
        if not name:
            return self.problem("Type a name for the pack.", self.name_entry)
        wrong = [c for c in self.clues
                 if any(len(a) != self.length for a in c.answers.values())]
        if wrong:
            return self.problem(
                f"Some answers are not {self.length} letters. Keep the old length, "
                "or edit those clues first.", self.length_choice)
        if self.pack_key is None:
            pack = self.app.custom.add_pack(self.section_id, name, self.length)
            self.app.reload_bank()
            self.app.pop(resume=False)
            wl = self.app.bank.lists.get(pack.key)
            if wl is not None:
                self.app.open_editor(wl)
                self.app.say(f"Created {name}. Add your first clue.")
            return
        wl = self.app.bank.lists.get(self.pack_key)
        builtin = self.pack_key in self.app.bank.builtin_keys
        if builtin:
            self.app.custom.save_override(self.pack_key, name, self.length, self.clues)
        else:
            section_id = wl.section_id if wl is not None else self.section_id
            self.app.custom.save_pack(self.pack_key, section_id, name, self.length, self.clues)
        self.app.reload_bank()
        self.app.pop(resume=False)
        below = self.app.screen
        if hasattr(below, "on_resume"):
            below.on_resume()
        self.app.say(f"Saved {name}.")

    def problem(self, message, field):
        self.error_text = message
        self.app.say(message)
        self.set_focus(field, speak=False)


class CategoryFormScreen(DialogScreen):
    def __init__(self, app, category=None):
        super().__init__(app, "Rename Category" if category else "New Category")
        self.panel = pygame.Rect(30, 300, 580, 520)
        self.category = category
        self.title_text = category["title"] if category else ""
        self.title_entry = TextEntry(
            (70, 418, 500, 108), "Category name",
            lambda: self.title_text, self.set_title, max_length=60, say=app.say,
            hint="A new group of clue packs in Choose a Game")
        self.error_text = ""
        self.error = TextItem((70, 546, 500, 76), lambda: self.error_text, size=26)
        self.error.focusable = False
        self.save_btn = Button((70, 640, 230, 72), "Save" if category else "Create",
                               self.submit, style="pill", size=28)
        self.cancel_btn = Button((330, 640, 230, 72), "Cancel", self.back, style="pill",
                                 size=28)
        self.save_btn.group = self.cancel_btn.group = "form-buttons"
        self.hint = TextItem((70, 732, 500, 60),
                             "Enter saves, Escape cancels.", size=22)
        self.hint.focusable = False
        self.widgets = [self.title_entry, self.error, self.save_btn, self.cancel_btn,
                        self.hint]

    def set_title(self, value):
        self.title_text = value

    def problem(self, message):
        self.error_text = message
        self.app.say(message)
        self.set_focus(self.title_entry, speak=False)

    def submit(self):
        title = " ".join(self.title_text.split())
        if not title:
            return self.problem("Type a name for the category.")
        new_id = section_id_for(title)
        own_id = self.category["id"] if self.category else None
        if new_id != own_id and (new_id.startswith("builtin:")
                                 or self.app.custom.category(new_id) is not None):
            return self.problem(f"There is already a category called {title}. "
                                "Choose a different name.")
        if self.category is not None:
            new_id = self.app.custom.rename_category(self.category["id"], title)
            self.app.reload_bank()
            self.app.pop(resume=False)
            below = self.app.screen
            if hasattr(below, "focus_section"):
                below.rebuild()
                below._last_section = None
                below.focus_section(new_id)
            self.app.say(f"Renamed the category to {title}.", interrupt=False)
            return
        category = self.app.custom.add_category(title)
        self.app.reload_bank()
        self.app.pop(resume=False)
        below = self.app.screen
        if hasattr(below, "focus_section"):
            below.rebuild()
            below.focus_section(category["id"])
        self.app.say(f"Created the category {title}. "
                     "Press N on Empty to add a clue pack.")
