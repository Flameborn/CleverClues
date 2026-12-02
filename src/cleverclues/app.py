"""Application shell: window, scaling, screen stack, sounds, speech, clipboard."""

from __future__ import annotations

import logging
import os
import queue
import subprocess
import sys
import threading

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402

from . import speech, ui  # noqa: E402
from .custom import CustomClues  # noqa: E402
from .data import ClueBank, Store, resource  # noqa: E402
from .ui import H, W  # noqa: E402

log = logging.getLogger(__name__)

LONG_PRESS_SECONDS = 0.6
FPS = 60


class App:
    def __init__(self, store: Store | None = None, custom: CustomClues | None = None) -> None:
        # Only the modules the game uses: pygame.init() also starts joystick and
        # other subsystems, which slows the window down for nothing.
        pygame.display.init()
        pygame.font.init()
        pygame.display.set_caption("Clever Clues")
        try:
            pygame.display.set_icon(pygame.image.load(str(resource("assets", "icon.png"))))
        except Exception:
            pass
        info = pygame.display.Info()
        h = min(900, int((info.current_h or 1000) * 0.85))
        self.window = pygame.display.set_mode((h * W // H, h), pygame.RESIZABLE)
        # Paint and pump straight away, so the window appears (and answers the
        # system and VoiceOver) before anything slower happens.
        self.window.fill((0, 0, 0))
        pygame.display.flip()
        pygame.event.pump()
        self.store = store or Store()
        # Speech starts on its own thread; anything said before it is ready waits.
        self.speech = speech.Speech(self.store.settings.speech_mode)
        try:
            pygame.mixer.init()
        except pygame.error:
            log.warning("audio unavailable")
        self.canvas = pygame.Surface((W, H))
        self.clock = pygame.time.Clock()
        self.custom = custom or CustomClues()
        self.bank = ClueBank(custom=self.custom)
        from .sharing import Shares
        self.shares = Shares()  # packs you shared on GitHub
        self._done: queue.Queue = queue.Queue()  # finished background tasks
        self.updates = None  # set by the startup update check
        self.sounds = {}
        if pygame.mixer.get_init():
            for name in ("tap", "correct", "star"):
                try:
                    self.sounds[name] = pygame.mixer.Sound(
                        str(resource("assets", "sounds", f"{name}.aiff")))
                except pygame.error:
                    log.warning("could not load sound %s", name)
        self.stack: list[ui.Screen] = []
        self.running = True
        self.show_focus = True
        self._press = None  # (pos, time) for long-press detection

    # -- services -----------------------------------------------------------

    def say(self, text: str, interrupt: bool = True) -> None:
        log.debug("say: %s", text)
        self.speech.say(text, interrupt)

    def play(self, name: str) -> None:
        if self.store.settings.sounds and name in self.sounds:
            self.sounds[name].play()

    def run_in_background(self, work, done=None) -> None:
        """Run ``work()`` on a thread; ``done(result, error)`` runs on the main thread."""
        def runner():
            try:
                result, error = work(), None
            except Exception as e:  # reported to ``done``
                log.debug("background task failed", exc_info=True)
                result, error = None, e
            self._done.put((done, result, error))
            try:
                pygame.event.post(pygame.event.Event(pygame.USEREVENT))
            except pygame.error:
                pass
        threading.Thread(target=runner, daemon=True).start()

    def _finish_tasks(self) -> None:
        while True:
            try:
                done, result, error = self._done.get_nowait()
            except queue.Empty:
                return
            if done is not None:
                try:
                    done(result, error)
                except Exception:
                    log.exception("background task callback failed")

    def open_path(self, target) -> bool:
        """Show a folder in Finder or Explorer, or open a web page."""
        target = str(target)
        try:
            if target.startswith("http"):
                import webbrowser
                return webbrowser.open(target)
            if sys.platform == "darwin":
                subprocess.Popen(["open", target])
            elif sys.platform == "win32":
                os.startfile(target)  # noqa: S606
            else:
                subprocess.Popen(["xdg-open", target])
            return True
        except Exception:
            log.exception("could not open %s", target)
            return False

    def open_packs_folder(self) -> None:
        folder = self.custom.folder
        folder.mkdir(parents=True, exist_ok=True)
        if self.open_path(folder):
            name = "Finder" if sys.platform == "darwin" else "Explorer"
            self.say(f"Opened the Clue Packs folder in {name}. Put clue pack files there "
                     "and they appear in Choose a Game.")
        else:
            self.copy(str(folder))

    def refresh_packs(self) -> bool:
        """Pick up clue pack files added, changed or removed in the folder."""
        if not self.custom.reload_if_changed():
            return False
        self.bank = ClueBank(custom=self.custom)
        return True

    def copy(self, text: str) -> None:
        try:
            pygame.scrap.put_text(text)
            self.say(f"Copied to clipboard: {text}")
        except Exception:
            log.exception("clipboard failed")
            self.say("Could not copy to the clipboard")

    # -- navigation ---------------------------------------------------------

    @property
    def screen(self) -> ui.Screen:
        return self.stack[-1]

    def push(self, screen: ui.Screen) -> None:
        self.stack.append(screen)
        self._set_caption()
        screen.on_enter()

    def pop(self, resume: bool = True) -> None:
        if len(self.stack) > 1:
            self.stack.pop()
            self._set_caption()
            if resume:
                self.screen.on_resume()

    def draw_below(self, screen, surf) -> None:
        i = self.stack.index(screen)
        if i > 0:
            self.stack[i - 1].draw(surf)

    def _set_caption(self) -> None:
        pygame.display.set_caption(f"Clever Clues - {self.screen.title}")

    def open_games_list(self):
        from .screens import GamesListScreen
        self.push(GamesListScreen(self))

    def open_game(self, wordlist, quick: bool = False):
        from .game_screen import GameScreen
        self.push(GameScreen(self, wordlist, quick=quick))

    def open_editor(self, wordlist):
        from .editor import CluePackEditorScreen
        self.push(CluePackEditorScreen(self, wordlist))

    def reload_bank(self) -> None:
        """Rebuild the merged clue bank after an edit.

        Solved ids of clues that are gone are kept: a pack file that is moved
        out of the folder and back again keeps its progress.
        """
        self.bank = ClueBank(custom=self.custom)

    def open_community(self):
        from .sharing import CommunityScreen
        self.push(CommunityScreen(self))

    def check_updates_at_start(self) -> None:
        if not self.store.settings.check_updates:
            return
        from . import sharing
        self.run_in_background(lambda: sharing.check_all(self), self._updates_found)

    def _updates_found(self, result, error) -> None:
        if error is not None or result is None:
            return
        self.updates = result
        text = result.spoken()
        if text:
            self.say(text, interrupt=False)

    def random_list(self, exclude=None):
        """A random category with unsolved clues, avoiding ``exclude`` if possible."""
        import random
        lists = [wl for wl in self.bank.lists.values() if wl.clues
                 and any(c.id not in self.store.solved for c in wl.clues)]
        others = [wl for wl in lists if wl is not exclude]
        pool = others or lists
        return random.choice(pool) if pool else None

    def open_help(self):
        from .screens import HelpScreen
        if not isinstance(self.screen, HelpScreen):
            self.push(HelpScreen(self))

    def open_settings(self):
        from .screens import SettingsScreen
        self.push(SettingsScreen(self))

    # -- main loop ----------------------------------------------------------

    def to_canvas(self, pos):
        ww, wh = self.window.get_size()
        scale = min(ww / W, wh / H)
        ox, oy = (ww - W * scale) / 2, (wh - H * scale) / 2
        return int((pos[0] - ox) / scale), int((pos[1] - oy) / scale)

    def handle(self, ev) -> None:
        if ev.type == pygame.QUIT:
            self.running = False
        elif ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_q and ev.mod & pygame.KMOD_META:
                self.running = False
                return
            if ev.key == pygame.K_F4 and ev.mod & pygame.KMOD_ALT:
                self.running = False
                return
            self.show_focus = True
            self.screen.key(ev)
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button in (1, 3):
            pos = self.to_canvas(ev.pos)
            if ev.button == 3:
                self.screen.long_press(pos)
            else:
                self._press = (pos, pygame.time.get_ticks())
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and self._press:
            pos, _ = self._press
            self._press = None
            self.show_focus = False
            self.screen.click(pos)
        elif ev.type == pygame.MOUSEWHEEL:
            self.screen.wheel(ev.y)
        elif ev.type == pygame.WINDOWFOCUSGAINED:
            hook = getattr(self.screen, "on_focus_gained", None)
            if hook is not None:
                hook()

    def run(self) -> None:
        from .screens import WelcomeScreen
        self.push(WelcomeScreen(self))
        self.check_updates_at_start()
        while self.running:
            dt = self.clock.tick(FPS) / 1000
            for ev in pygame.event.get():
                self.handle(ev)
            self._finish_tasks()
            if self._press:
                pos, t0 = self._press
                if (pygame.time.get_ticks() - t0) / 1000 >= LONG_PRESS_SECONDS:
                    self._press = None
                    self.screen.long_press(pos)
            self.screen.update(dt)
            self.render()
        self.speech.close()
        pygame.quit()

    def render(self) -> None:
        self.canvas.fill((0, 0, 0))
        self.screen.draw(self.canvas)
        ww, wh = self.window.get_size()
        scale = min(ww / W, wh / H)
        size = (max(1, int(W * scale)), max(1, int(H * scale)))
        self.window.fill((0, 0, 0))
        scaled = pygame.transform.smoothscale(self.canvas, size)
        self.window.blit(scaled, ((ww - size[0]) // 2, (wh - size[1]) // 2))
        pygame.display.flip()


def check() -> int:
    """Verify data, assets and speech load (used to test packaged builds)."""
    bank = ClueBank()
    sp = speech.Speech(speech.OFF)
    # On macOS Prism finishes starting on the main run loop, so keep it turning.
    try:
        pygame.display.init()
    except pygame.error:
        pass
    for _ in range(200):
        if sp.wait_ready(0.05):
            break
        if pygame.display.get_init():
            pygame.event.pump()
    missing = [n for n in ("tap", "correct", "star")
               if not resource("assets", "sounds", f"{n}.aiff").exists()]
    print(f"clues={bank.total} lists={len(bank.lists)} speech={sp.backend_name} "
          f"screen_reader={sp.screen_reader_active} missing_sounds={missing}")
    return 0 if bank.total and not missing and sp.backend_name != "none" else 1


def main() -> None:
    logging.basicConfig(
        level=logging.DEBUG if os.environ.get("CLEVERCLUES_DEBUG") else logging.WARNING
    )
    if "--check" in sys.argv:
        sys.exit(check())
    App().run()
    sys.exit(0)
