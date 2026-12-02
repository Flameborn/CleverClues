"""Small accessible widget toolkit on top of pygame.

Everything is drawn on a fixed 640x1136 logical canvas (the original iPhone
5 layout at 2x), scaled to fit the window. Every widget has a spoken
description; focus moves with Tab / Shift+Tab and the arrow keys and is
announced through the speech layer, and is drawn as a high-contrast ring.
"""

from __future__ import annotations

import random
from typing import Callable

import pygame

from .data import resource

W, H = 640, 1136

# Colours sampled from the original artwork.
TILE_RED = (189, 0, 28)
TILE_HINT = (240, 20, 30)
GRID_BG = (87, 4, 11)
SCORE_BG = (98, 6, 13)
CLUE_BG = (11, 181, 175)
GUESS_BG = (77, 201, 197)
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
NAVY = (50, 79, 133)
FOCUS = (255, 214, 0)
DOTS = (200, 240, 238)

_font_cache: dict = {}
_image_cache: dict = {}

FONT_NAMES = {
    "futura": ["futura", "centurygothic", "avenirnext", "avenir", "segoeui", "arial"],
    "condensed": ["futuracondensedmedium", "futura", "arialnarrow", "segoeui", "arial"],
    "georgia": ["georgia", "timesnewroman", "serif"],
}


def font(size: int, kind: str = "futura", bold: bool = False, italic: bool = False):
    key = (size, kind, bold, italic)
    if key not in _font_cache:
        _font_cache[key] = pygame.font.SysFont(
            ",".join(FONT_NAMES[kind]), size, bold=bold, italic=italic
        )
    return _font_cache[key]


def image(name: str) -> pygame.Surface:
    if name not in _image_cache:
        surf = pygame.image.load(str(resource("assets", "images", name)))
        _image_cache[name] = surf.convert_alpha() if pygame.display.get_surface() else surf
    return _image_cache[name]


def text(surf, s, pos, size=34, color=WHITE, kind="futura", anchor="topleft",
         bold=False, italic=False, max_width=None):
    f = font(size, kind, bold, italic)
    img = f.render(s, True, color)
    if max_width and img.get_width() > max_width:
        img = pygame.transform.smoothscale(
            img, (max_width, max(1, int(img.get_height() * max_width / img.get_width())))
        )
    r = img.get_rect(**{anchor: pos})
    surf.blit(img, r)
    return r


def wrap(s: str, f: pygame.font.Font, width: int) -> list[str]:
    lines: list[str] = []
    for para in s.split("\n"):
        line = ""
        for word in para.split():
            trial = f"{line} {word}".strip()
            if f.size(trial)[0] <= width or not line:
                line = trial
            else:
                lines.append(line)
                line = word
        lines.append(line)
    return lines


def dotted_line(surf, y, x0=20, x1=620, color=DOTS):
    for x in range(x0, x1, 6):
        pygame.draw.rect(surf, color, (x, y, 2, 2))


class Patterned:
    """The tinted damask background pattern used behind most screens."""

    def __init__(self, seed=None) -> None:
        self.name = f"pattern-00{random.Random(seed).randint(1, 7)}-crop.png"
        self._tiled: dict = {}

    def draw(self, surf, rect, alpha=60):
        rect = pygame.Rect(rect)
        key = (rect.size, alpha)
        if key not in self._tiled:
            pat = image(self.name)
            layer = pygame.Surface(rect.size, pygame.SRCALPHA)
            for y in range(0, rect.h, pat.get_height()):
                for x in range(0, rect.w, pat.get_width()):
                    layer.blit(pat, (x, y))
            layer.fill((255, 255, 255, alpha), special_flags=pygame.BLEND_RGBA_MULT)
            self._tiled[key] = layer
        surf.blit(self._tiled[key], rect.topleft)


def red_background(surf, pattern: Patterned | None = None):
    bg = image("background.png")
    surf.blit(pygame.transform.smoothscale(bg, (W, H)), (0, 0))
    if pattern:
        pattern.draw(surf, (0, 0, W, H), alpha=45)


def header(surf, title: str):
    """Teal title bar used at the top of the secondary screens."""
    pygame.draw.rect(surf, CLUE_BG, (0, 0, W, 120))
    text(surf, title, (W // 2, 81), 46, WHITE, anchor="center")


def focus_ring(surf, rect):
    r = pygame.Rect(rect).inflate(8, 8)
    pygame.draw.rect(surf, BLACK, r.inflate(4, 4), 4, border_radius=8)
    pygame.draw.rect(surf, FOCUS, r, 5, border_radius=8)


# ---------------------------------------------------------------------------
# Widgets
# ---------------------------------------------------------------------------


class Widget:
    role = ""
    focusable = True
    group = None  # Tab / Shift+Tab jump between groups; None = a group of its own

    def __init__(self, rect, label: str | Callable[[], str] = "", on_activate=None,
                 on_context=None, hint: str = "") -> None:
        self.rect = pygame.Rect(rect)
        self._label = label
        self.on_activate = on_activate
        self.on_context = on_context
        self.hint = hint
        self.visible = True

    @property
    def label(self) -> str:
        return self._label() if callable(self._label) else self._label

    def state(self) -> str:
        return ""

    def describe(self) -> str:
        parts = [self.label, self.role, self.state()]
        return ", ".join(p for p in parts if p)

    def activate(self) -> None:
        if self.on_activate:
            self.on_activate()

    def context(self) -> bool:
        if self.on_context:
            self.on_context()
            return True
        return False

    def key(self, ev) -> bool:
        """Handle a key; return True if consumed."""
        return False

    def click(self, pos) -> None:
        self.activate()

    def draw(self, surf, focused: bool) -> None:
        pass


class Button(Widget):
    role = "button"

    def __init__(self, rect, label, on_activate=None, icon: str | None = None,
                 caption: str | None = None, style="plain", size=34, **kw) -> None:
        super().__init__(rect, label, on_activate, **kw)
        self.icon = icon
        self.caption = caption
        self.style = style
        self.size = size

    def draw(self, surf, focused):
        r = self.rect
        if self.style == "big":
            s = pygame.Surface(r.size, pygame.SRCALPHA)
            s.fill((0, 0, 0, 110))
            surf.blit(s, r)
            pygame.draw.rect(surf, WHITE, r, 3)
            text(surf, self.caption or self.label, r.center, self.size, WHITE,
                 kind="georgia", bold=True, italic=True, anchor="center")
        elif self.style == "pill":
            pygame.draw.rect(surf, WHITE, r, border_radius=10)
            x = r.x + 16
            if self.icon:
                ic = image(self.icon)
                ic = pygame.transform.smoothscale(ic, (32, 32 * ic.get_height() // ic.get_width()))
                ic = ic.copy()
                ic.fill((*NAVY, 255), special_flags=pygame.BLEND_RGB_MIN)
                surf.blit(ic, ic.get_rect(midleft=(x, r.centery)))
                x += 44
            text(surf, self.caption or self.label, (x, r.centery), self.size, NAVY,
                 anchor="midleft", max_width=r.right - x - 10)
        elif self.icon:
            ic = image(self.icon)
            surf.blit(ic, ic.get_rect(center=r.center))
        else:
            text(surf, self.caption or self.label, r.center, self.size, WHITE, anchor="center")
        if focused:
            focus_ring(surf, r)


class Switch(Widget):
    role = "switch"

    def __init__(self, rect, label, get: Callable[[], bool], set_: Callable[[bool], None],
                 **kw) -> None:
        super().__init__(rect, label, **kw)
        self.get, self.set = get, set_

    def state(self):
        return "on" if self.get() else "off"

    def activate(self):
        self.set(not self.get())

    def draw(self, surf, focused):
        r = self.rect
        text(surf, self.label, (r.x, r.centery), 34, WHITE, anchor="midleft")
        sw = pygame.Rect(0, 0, 102, 60)
        sw.midright = (r.right, r.centery)
        on = self.get()
        pygame.draw.rect(surf, (76, 217, 100) if on else (200, 200, 200), sw, border_radius=30)
        knob = sw.centerx + (21 if on else -21), sw.centery
        pygame.draw.circle(surf, WHITE, knob, 27)
        text(surf, "ON" if on else "OFF", (sw.x - 14, sw.centery), 24, WHITE, anchor="midright")
        if focused:
            focus_ring(surf, r)


class Choice(Widget):
    """A segmented control. Left/Right (or Enter) changes the selection."""

    role = "adjustable"

    def __init__(self, rect, label, options: list[tuple[str, str]],
                 get: Callable[[], str], set_: Callable[[str], None],
                 stacked: bool = False, **kw) -> None:
        super().__init__(rect, label, **kw)
        self.options, self.get, self.set = options, get, set_
        self.stacked = stacked

    def _index(self):
        keys = [k for k, _ in self.options]
        return keys.index(self.get()) if self.get() in keys else 0

    def state(self):
        i = self._index()
        return f"{self.options[i][1]}, {i + 1} of {len(self.options)}"

    def step(self, d):
        i = (self._index() + d) % len(self.options)
        self.set(self.options[i][0])

    def activate(self):
        self.step(1)

    def key(self, ev):
        if ev.key in (pygame.K_LEFT, pygame.K_RIGHT):
            self.step(-1 if ev.key == pygame.K_LEFT else 1)
            return True
        return False

    def click(self, pos):
        seg = self._segments()
        for i, r in enumerate(seg):
            if r.collidepoint(pos):
                self.set(self.options[i][0])
                return
        self.activate()

    def _segments(self):
        n = len(self.options)
        if self.stacked:
            w = self.rect.w // n
            return [pygame.Rect(self.rect.x + i * w, self.rect.bottom - 64, w, 60)
                    for i in range(n)]
        total = min(360, 120 * n + 40)
        x0 = self.rect.right - total
        w = total // n
        return [pygame.Rect(x0 + i * w, self.rect.centery - 30, w, 60) for i in range(n)]

    def draw(self, surf, focused):
        r = self.rect
        if self.stacked:
            text(surf, self.label, (r.x, r.y + 4), 34, WHITE)
        else:
            text(surf, self.label, (r.x, r.centery), 34, WHITE, anchor="midleft",
                 max_width=self._segments()[0].x - r.x - 12)
        sel = self._index()
        for i, (seg, (_, name)) in enumerate(zip(self._segments(), self.options)):
            if i == sel:
                pygame.draw.rect(surf, WHITE, seg)
            pygame.draw.rect(surf, WHITE, seg, 3)
            text(surf, name, seg.center, 26, NAVY if i == sel else WHITE, anchor="center",
                 max_width=seg.w - 10)
        if focused:
            focus_ring(surf, r)


class TextEntry(Widget):
    """An editable text field.

    Typing announces each character, because the game speaks through Prism
    rather than the platform accessibility tree, so there is no keyboard echo.
    Left/Right and Home/End move the caret; Up/Down and Tab move between
    fields. Enter is left to the screen so a form can save.
    """

    role = "text field"

    def __init__(self, rect, label, get: Callable[[], str], set_: Callable[[str], None],
                 max_length: int | None = None, uppercase: bool = False,
                 letters_only: bool = False, hint: str = "",
                 say: Callable[[str], None] | None = None) -> None:
        super().__init__(rect, label, hint=hint)
        self.get, self.set = get, set_
        self.max_length = max_length
        self.uppercase = uppercase
        self.letters_only = letters_only
        self.say = say or (lambda text: None)
        self.cursor: int | None = None
        self._text_dx = 0

    def value(self) -> str:
        return self.get() or ""

    def state(self) -> str:
        return self.value() if self.value() else "empty"

    def _caret(self) -> int:
        value = self.value()
        return len(value) if self.cursor is None else max(0, min(self.cursor, len(value)))

    def key(self, ev) -> bool:
        if ev.mod & (pygame.KMOD_CTRL | pygame.KMOD_META):
            return False
        value = self.value()
        caret = self._caret()
        k = ev.key
        if k == pygame.K_LEFT:
            if caret == 0:
                self.say("start of text")
            else:
                self.cursor = caret - 1
                self.say("space" if value[caret - 1] == " " else value[caret - 1])
            return True
        if k == pygame.K_RIGHT:
            if caret >= len(value):
                self.say("end of text")
            else:
                self.cursor = caret + 1
                self.say("space" if value[caret] == " " else value[caret])
            return True
        if k == pygame.K_HOME:
            self.cursor = 0
            return True
        if k == pygame.K_END:
            self.cursor = len(value)
            return True
        if k == pygame.K_BACKSPACE:
            if caret == 0:
                self.say("start of text")
                return True
            deleted = value[caret - 1]
            self.set(value[:caret - 1] + value[caret:])
            self.cursor = caret - 1
            self.say(f"deleted {'space' if deleted == ' ' else deleted}")
            return True
        if k == pygame.K_DELETE:
            if caret >= len(value):
                self.say("end of text")
                return True
            deleted = value[caret]
            self.set(value[:caret] + value[caret + 1:])
            self.cursor = caret
            self.say(f"deleted {'space' if deleted == ' ' else deleted}")
            return True
        ch = ev.unicode
        if ch and ch.isprintable() and ch not in "\t\r\n":
            if self.letters_only and not ch.isalpha():
                self.say("The answer can only contain letters.")
                return True
            if self.max_length is not None and len(value) >= self.max_length:
                self.say(f"This field is full, {self.max_length} characters.")
                return True
            text = ch.upper() if self.uppercase else ch
            self.set(value[:caret] + text + value[caret:])
            self.cursor = caret + len(text)
            self.say("space" if not text.strip() else text)
            return True
        return False

    def draw(self, surf, focused):
        r = self.rect
        text(surf, self.label, (r.x, r.y), 26, DOTS)
        box = pygame.Rect(r.x, r.y + 30, r.w, r.h - 30)
        pygame.draw.rect(surf, WHITE, box, border_radius=8)
        pygame.draw.rect(surf, NAVY, box, 2, border_radius=8)
        f = font(32)
        value = self.value()
        caret = self._caret()
        before = f.size(value[:caret])[0]
        inner = box.w - 24
        if before - self._text_dx > inner:
            self._text_dx = before - inner
        if before < self._text_dx:
            self._text_dx = max(0, before)
        if not value:
            text(surf, "Type here", (box.x + 12, box.centery), 30, (150, 150, 150),
                 anchor="midleft")
        else:
            old_clip = surf.get_clip()
            surf.set_clip(box.inflate(-8, -4))
            text(surf, value, (box.x + 12 - self._text_dx, box.centery), 32, NAVY,
                 anchor="midleft")
            surf.set_clip(old_clip)
        if focused:
            caret_x = box.x + 12 + before - self._text_dx
            caret_x = max(box.x + 6, min(caret_x, box.right - 8))
            pygame.draw.rect(surf, NAVY, (caret_x, box.centery - 18, 2, 36))
            focus_ring(surf, box)


class TextItem(Widget):
    """Read-only text (a paragraph or a status line). Focusable so it can be read."""

    role = ""

    def __init__(self, rect, label, size=30, color=WHITE, image_name=None, **kw):
        super().__init__(rect, label, **kw)
        self.size, self.color, self.image_name = size, color, image_name

    def draw(self, surf, focused):
        if self.image_name:
            img = image(self.image_name)
            w = min(self.rect.w, 564)
            img = pygame.transform.smoothscale(img, (w, img.get_height() * w // img.get_width()))
            pygame.draw.rect(surf, WHITE, pygame.Rect(0, 0, w + 8, img.get_height() + 8)
                             .move(self.rect.x, self.rect.y))
            surf.blit(img, (self.rect.x + 4, self.rect.y + 4))
        else:
            f = font(self.size)
            y = self.rect.y
            for line in wrap(self.label, f, self.rect.w):
                surf.blit(f.render(line, True, self.color), (self.rect.x, y))
                y += f.get_linesize()
        if focused:
            focus_ring(surf, self.rect)

    @staticmethod
    def measure(label, width, size=30) -> int:
        f = font(size)
        return len(wrap(label, f, width)) * f.get_linesize()


# ---------------------------------------------------------------------------
# Screens
# ---------------------------------------------------------------------------


class Screen:
    title = ""
    scroll_area: pygame.Rect | None = None  # region that scrolls with focus/wheel

    def __init__(self, app) -> None:
        self.app = app
        self.widgets: list[Widget] = []
        self.focus = 0
        self.scroll = 0
        self.content_height = 0
        self._group_last: dict = {}  # group -> last focused widget in it

    # Lifecycle -------------------------------------------------------------

    def on_enter(self, announce=True):
        if announce:
            self.announce_title()

    def on_resume(self):
        """Called when a screen above this one is closed."""
        w = self.focused
        self.app.say(f"{self.title}. {w.describe() if w else ''}")

    def announce_title(self):
        w = self.focused
        self.app.say(f"{self.title}. {w.describe() if w else ''}")

    def update(self, dt: float):
        pass

    # Focus ------------------------------------------------------------------

    def focusables(self) -> list[Widget]:
        return [w for w in self.widgets if w.focusable and w.visible]

    @property
    def focused(self) -> Widget | None:
        f = self.focusables()
        if not f:
            return None
        self.focus = max(0, min(self.focus, len(f) - 1))
        return f[self.focus]

    def set_focus(self, widget_or_index, speak=True, interrupt=True):
        f = self.focusables()
        if not f:
            return
        if isinstance(widget_or_index, Widget):
            if widget_or_index not in f:
                return
            self.focus = f.index(widget_or_index)
        else:
            self.focus = widget_or_index % len(f)
        self.ensure_visible(self.focused)
        self._group_last[self._group_key(self.focused)] = self.focused
        if speak:
            self.app.say(self.focused.describe(), interrupt)

    @staticmethod
    def _group_key(w):
        return w.group if w.group is not None else id(w)

    def move_group(self, d):
        """Tab / Shift+Tab: jump to the next/previous group, back to where it was left."""
        f = self.focusables()
        if not f:
            return
        self.focused  # clamps self.focus
        keys = [self._group_key(w) for w in f]
        order = list(dict.fromkeys(keys))
        g = order[(order.index(keys[self.focus]) + d) % len(order)]
        target = self._group_last.get(g)
        if target not in f or self._group_key(target) != g:
            target = f[keys.index(g)]
        self.set_focus(target)

    def move_focus(self, d):
        f = self.focusables()
        if f:
            self.set_focus((self.focus + d) % len(f))

    def ensure_visible(self, w):
        area = self.scroll_area
        if not area or not getattr(w, "scrolls", False):
            return
        top = w.rect.y - self.scroll
        if top < area.y:
            self.scroll = w.rect.y - area.y - 10
        elif top + w.rect.h > area.bottom:
            self.scroll = w.rect.bottom - area.bottom + 10
        self.clamp_scroll()

    def clamp_scroll(self):
        if self.scroll_area:
            self.scroll = max(0, min(self.scroll, self.content_height - self.scroll_area.h))

    def screen_rect(self, w) -> pygame.Rect:
        return w.rect.move(0, -self.scroll) if getattr(w, "scrolls", False) else w.rect

    # Input -----------------------------------------------------------------

    def back(self):
        self.app.pop()

    def key(self, ev) -> None:
        w = self.focused
        mods = ev.mod
        if w and w.key(ev):
            return
        if ev.key == pygame.K_TAB:
            self.move_group(-1 if mods & pygame.KMOD_SHIFT else 1)
        elif ev.key in (pygame.K_DOWN, pygame.K_RIGHT):
            self.move_focus(1)
        elif ev.key in (pygame.K_UP, pygame.K_LEFT):
            self.move_focus(-1)
        elif ev.key == pygame.K_HOME:
            self.set_focus(0)
        elif ev.key == pygame.K_END:
            self.set_focus(len(self.focusables()) - 1)
        elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            if w:
                w.activate()
        elif ev.key == pygame.K_MENU or (ev.key == pygame.K_F10 and mods & pygame.KMOD_SHIFT):
            if w and not w.context():
                self.app.say("No actions")
        elif ev.key in (pygame.K_ESCAPE, pygame.K_BACKSPACE):
            self.back()
        elif ev.key == pygame.K_F1:
            self.app.open_help()

    def widget_at(self, pos) -> Widget | None:
        for w in reversed(self.focusables()):
            r = self.screen_rect(w)
            if r.collidepoint(pos) and (not getattr(w, "scrolls", False)
                                        or self.scroll_area.collidepoint(pos)):
                return w
        return None

    def click(self, pos):
        w = self.widget_at(pos)
        if w:
            self.set_focus(w, speak=False)
            if hasattr(w, "click"):
                local = (pos[0], pos[1] + (self.scroll if getattr(w, "scrolls", False) else 0))
                w.click(local)

    def long_press(self, pos):
        w = self.widget_at(pos)
        if w:
            self.set_focus(w, speak=False)
            w.context()

    def wheel(self, dy):
        if self.scroll_area:
            self.scroll -= dy * 60
            self.clamp_scroll()

    # Drawing ---------------------------------------------------------------

    def draw(self, surf):
        self.draw_background(surf)
        focused = self.focused
        if self.scroll_area:
            surf.set_clip(self.scroll_area)
            for w in self.widgets:
                if w.visible and getattr(w, "scrolls", False):
                    self._draw_scrolled(surf, w, w is focused)
            surf.set_clip(None)
        for w in self.widgets:
            if w.visible and not getattr(w, "scrolls", False):
                w.draw(surf, w is focused and self.app.show_focus)

    def _draw_scrolled(self, surf, w, focused):
        orig = w.rect
        w.rect = orig.move(0, -self.scroll)
        try:
            if w.rect.bottom >= self.scroll_area.y and w.rect.y <= self.scroll_area.bottom:
                w.draw(surf, focused and self.app.show_focus)
        finally:
            w.rect = orig

    def draw_background(self, surf):
        surf.fill(GRID_BG)
