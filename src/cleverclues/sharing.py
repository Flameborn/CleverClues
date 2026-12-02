"""Community clue packs, sharing on GitHub and update checks: the screens."""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

import pygame

from . import __version__, online, ui, updater
from .custom import describe_document, dumps, kind_of
from .data import save_dir
from .online import OnlineError
from .ui import W, Button, Screen, TextItem, Widget

# Web share URLs longer than this are refused by GitHub; the pack goes on the
# clipboard instead.
MAX_URL = 7000


def plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


# ---------------------------------------------------------------------------
# Which community packs are installed
# ---------------------------------------------------------------------------

NEW, INSTALLED, EDITED, UPDATE, UPDATE_EDITED = (
    "new", "installed", "edited", "update", "update-edited")

STATUS_TEXT = {
    NEW: "not installed",
    INSTALLED: "installed",
    EDITED: "installed, you have edited it",
    UPDATE: "update available",
    UPDATE_EDITED: "update available, you have edited it",
}


class Installed:
    """Remembers which repository file each downloaded pack came from."""

    def __init__(self, folder: Path, path: Path | None = None) -> None:
        self.folder = folder
        self.path = path or save_dir() / "community.json"
        try:
            raw = json.loads(self.path.read_text("utf-8"))
        except (OSError, ValueError):
            raw = {}
        self.packs: dict = raw.get("packs") if isinstance(raw.get("packs"), dict) else {}
        self.summaries: dict = (raw.get("summaries")
                                if isinstance(raw.get("summaries"), dict) else {})

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"packs": self.packs, "summaries": self.summaries},
                                        indent=1), "utf-8")

    def local_file(self, remote: online.RemotePack) -> Path | None:
        rec = self.packs.get(remote.path)
        if rec and (self.folder / rec["file"]).exists():
            return self.folder / rec["file"]
        same = self.folder / remote.filename
        if same.exists() and _sha(same) == remote.sha:
            return same
        return None

    def status(self, remote: online.RemotePack) -> str:
        local = self.local_file(remote)
        if local is None:
            return NEW
        local_sha = _sha(local)
        if local_sha == remote.sha:
            return INSTALLED
        rec = self.packs.get(remote.path) or {}
        if rec.get("sha") == remote.sha:
            return EDITED
        return UPDATE if local_sha == rec.get("sha") else UPDATE_EDITED

    def install(self, remote: online.RemotePack, content: bytes) -> Path:
        local = self.local_file(remote)
        if local is None:
            local = self.folder / remote.filename
            n = 2
            while local.exists():
                local = self.folder / f"{Path(remote.filename).stem} {n}.json"
                n += 1
        self.folder.mkdir(parents=True, exist_ok=True)
        tmp = local.with_name(local.name + ".tmp")
        tmp.write_bytes(content)
        tmp.replace(local)
        self.packs[remote.path] = {"sha": remote.sha, "file": local.name}
        self.save()
        return local

    def remove(self, remote: online.RemotePack) -> None:
        local = self.local_file(remote)
        if local is not None:
            local.unlink(missing_ok=True)
        self.packs.pop(remote.path, None)
        self.save()


def _sha(path: Path) -> str | None:
    try:
        return online.git_blob_sha(path.read_bytes())
    except OSError:
        return None


# ---------------------------------------------------------------------------
# Update checks
# ---------------------------------------------------------------------------


@dataclass
class Updates:
    release: online.Release | None = None  # only when newer than this version
    remote: list = field(default_factory=list)  # of RemotePack
    pack_updates: list = field(default_factory=list)  # of RemotePack

    def spoken(self) -> str:
        parts = []
        if self.release is not None:
            parts.append(f"Clever Clues {self.release.version} is available. "
                         "Use Check for Updates in Settings to install it.")
        if self.pack_updates:
            n = len(self.pack_updates)
            parts.append(f"{plural(n, 'community clue pack update')} "
                         f"{'is' if n == 1 else 'are'} available. "
                         "Press G on Choose a Game to get them.")
        return " ".join(parts)


def check_all(app) -> Updates:
    """Look for a newer release and for updates to installed community packs."""
    installed = Installed(app.custom.folder)
    release = online.latest_release()
    try:
        remote = online.list_packs()
    except OnlineError as e:
        if "Not found" not in str(e):
            raise
        remote = []  # no packs folder published yet
    updates = [r for r in remote if installed.status(r) in (UPDATE, UPDATE_EDITED)]
    newer = release if release is not None and online.is_newer(release.version) else None
    return Updates(newer, remote, updates)


# ---------------------------------------------------------------------------
# A screen that waits for background work
# ---------------------------------------------------------------------------


class WaitScreen(Screen):
    """Runs ``work`` in the background; Escape stops waiting for it."""

    def __init__(self, app, title, message, work, done, cancel=None):
        super().__init__(app)
        self.title, self.message = title, message
        self.done, self.cancel_hook = done, cancel
        self.cancelled = False
        self.text = TextItem((80, 420, 480, 200), lambda: self.message, size=30)
        self.cancel_btn = Button((210, 640, 220, 80), "Cancel", self.back, style="pill")
        self.widgets = [self.text, self.cancel_btn]
        app.run_in_background(work, self._finished)

    def on_enter(self, announce=True):
        self.set_focus(self.cancel_btn, speak=False)
        self.app.say(f"{self.title}. {self.message}")

    def set_message(self, message, speak=True):
        self.message = message
        if speak:
            self.app.say(message)

    def _finished(self, result, error):
        if self.cancelled:
            return
        if self.app.screen is self:
            self.app.pop(resume=False)
        elif self in self.app.stack:
            self.app.stack.remove(self)
        self.done(result, error)

    def back(self):
        self.cancelled = True
        if self.cancel_hook:
            self.cancel_hook()
        self.app.pop()

    def draw(self, surf):
        self.app.draw_below(self, surf)
        veil = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 160))
        surf.blit(veil, (0, 0))
        pygame.draw.rect(surf, ui.SCORE_BG, (50, 330, 540, 430), border_radius=16)
        pygame.draw.rect(surf, ui.WHITE, (50, 330, 540, 430), 3, border_radius=16)
        ui.text(surf, self.title, (W // 2, 380), 40, ui.WHITE, anchor="center",
                max_width=500)
        for w in self.widgets:
            w.draw(surf, w is self.focused and self.app.show_focus)


def alert(app, title, message, intro=""):
    from .screens import AlertScreen
    app.push(AlertScreen(app, title, message, intro=intro))


def confirm(app, title, message, ok_label, on_ok):
    from .screens import ConfirmScreen
    app.push(ConfirmScreen(app, title, message, ok_label, on_ok))


# ---------------------------------------------------------------------------
# Game updates
# ---------------------------------------------------------------------------


def check_for_updates(app) -> None:
    def done(result, error):
        if error is not None:
            alert(app, "Check for Updates", str(error))
            return
        app.updates = result
        if result.release is not None:
            offer_release(app, result)
        elif result.pack_updates:
            n = len(result.pack_updates)
            confirm(app, "Clue Pack Updates",
                    f"You have the latest Clever Clues, {__version__}. "
                    f"{plural(n, 'community clue pack')} can be updated.",
                    "Show Them", app.open_community)
        else:
            alert(app, "Up to Date",
                  f"You have the latest Clever Clues, {__version__}, and your "
                  "community clue packs are up to date.")

    app.push(WaitScreen(app, "Check for Updates", "Checking GitHub for updates.",
                        lambda: check_all(app), done))


def offer_release(app, updates: Updates) -> None:
    release = updates.release
    notes = " ".join(release.notes.split())
    if len(notes) > 240:
        notes = notes[:240].rsplit(" ", 1)[0] + "..."
    if updater.can_install() and release.asset_for(sys.platform):
        message = (f"Clever Clues {release.version} is available. You have "
                   f"{__version__}. {notes} Install it now? The game restarts "
                   "when it is done.")
        confirm(app, "Update Available", message, "Install",
                lambda: install_release(app, release))
    else:
        message = (f"Clever Clues {release.version} is available. You have "
                   f"{__version__}. {notes} Open the release page?")
        confirm(app, "Update Available", message, "Open",
                lambda: app.open_path(release.url))


def install_release(app, release) -> None:
    wait = None

    def progress(fraction):
        pct = int(fraction * 100)
        if wait is not None and pct % 25 == 0 and f"{pct}" not in wait.message:
            wait.message = f"Downloading Clever Clues {release.version}, {pct} percent."

    def done(new, error):
        if error is not None:
            confirm(app, "Update Failed", f"{error} Open the release page instead?",
                    "Open", lambda: app.open_path(release.url))
            return
        try:
            updater.launch_swap(new)
        except Exception:
            updater.discard(new)
            confirm(app, "Update Failed", "The update could not be installed. "
                    "Open the release page instead?", "Open",
                    lambda: app.open_path(release.url))
            return
        app.say(f"Installing Clever Clues {release.version}. The game will restart.")
        app.running = False

    wait = WaitScreen(app, "Updating", f"Downloading Clever Clues {release.version}.",
                      lambda: updater.prepare(release, progress), done)
    app.push(wait)


# ---------------------------------------------------------------------------
# Sharing a pack or category on GitHub
# ---------------------------------------------------------------------------


def share(app, key=None, section_id=None) -> None:
    shared = app.custom.share_document(key=key, section_id=section_id)
    if shared is None:
        app.say("There is nothing to share here.")
        return
    filename, document = shared
    packs = document.get("packs")
    clues = (sum(len(p.get("clues", [])) for p in packs) if packs is not None
             else len(document.get("clues", [])))
    if not clues:
        app.say("Add some clues before sharing.")
        return
    what = (f"the category {document['title']}" if packs is not None
            else f"the clue pack {document['name']}")
    message = (f"Share {what} with other players? It is sent to the Clever Clues "
               "project on GitHub as a pull request. Once it is accepted, anyone can "
               "get it with Community Clue Packs.")
    confirm(app, "Share on GitHub", message, "Share",
            lambda: _start_share(app, filename, document, what))


def _start_share(app, filename, document, what):
    content = dumps(document)
    if not online.CLIENT_ID:
        _share_on_web(app, filename, content)
        return
    token = online.saved_token()
    if token:
        _upload(app, token, filename, content, what)
    else:
        _sign_in(app, lambda tok: _upload(app, tok, filename, content, what))


def _share_on_web(app, filename, content):
    url = online.web_share_url(filename, content)
    if len(url) <= MAX_URL:
        app.open_path(url)
        alert(app, "Share on GitHub",
              "GitHub opened in your browser with the clue pack ready. Sign in if "
              "asked, choose Commit changes, then Create pull request.")
        return
    try:
        pygame.scrap.put_text(content)
    except Exception:
        pass
    app.open_path(online.web_share_url(filename, ""))
    alert(app, "Share on GitHub",
          "The clue pack is too big to fill in for you, so it has been copied to "
          "the clipboard. In the browser, paste it into the file editor, choose "
          "Commit changes, then Create pull request.")


def _sign_in(app, then):
    state = {"cancelled": False}

    def started(code, error):
        if error is not None:
            alert(app, "GitHub Sign-in", str(error))
            return
        spelled = " ".join(code.user_code)
        try:
            pygame.scrap.put_text(code.user_code)
        except Exception:
            pass
        app.open_path(code.verification_uri)
        message = (f"Your browser is open at GitHub. Enter the code {code.user_code}, "
                   "which is also on the clipboard, then choose Authorize. "
                   "This screen continues by itself.")
        wait = WaitScreen(app, "GitHub Sign-in", message,
                          lambda: online.finish_sign_in(code, lambda: state["cancelled"]),
                          finished, cancel=lambda: state.update(cancelled=True))
        app.push(wait)
        app.say(f"GitHub sign-in. Enter the code {spelled} in your browser. "
                "The code is on the clipboard. Then choose Authorize.")

    def finished(token, error):
        if error is not None:
            alert(app, "GitHub Sign-in", str(error))
            return
        online.save_token(token)
        then(token)

    app.push(WaitScreen(app, "GitHub Sign-in", "Asking GitHub for a sign-in code.",
                        online.start_sign_in, started))


def _upload(app, token, filename, content, what):
    title = f"Add {what}"
    description = (f"Shared from Clever Clues {__version__}.\n\n"
                   f"{describe_document(json.loads(content))}")

    def done(url, error):
        if error is not None:
            if "expired" in str(error):
                online.save_token(None)
            alert(app, "Share on GitHub", str(error))
            return
        try:
            pygame.scrap.put_text(url)
        except Exception:
            pass
        alert(app, "Shared",
              f"Thank you! Your pull request for {what} is open on GitHub. Its link "
              "has been copied to the clipboard. Once it is accepted, it appears "
              "in Community Clue Packs.")

    app.push(WaitScreen(app, "Share on GitHub", f"Sending {what} to GitHub.",
                        lambda: online.share_pack(token, filename, content, title,
                                                  description), done))


# ---------------------------------------------------------------------------
# Community clue packs
# ---------------------------------------------------------------------------


class PackRow(Widget):
    role = "button"
    group = "packs"
    scrolls = True

    def __init__(self, screen, remote, index):
        super().__init__((0, 300 + index * 96, W, 96))
        self.screen, self.remote = screen, remote

    @property
    def label(self):
        return self.remote.name

    def status(self):
        return self.screen.installed.status(self.remote)

    def state(self):
        summary = self.screen.summary(self.remote)
        return ", ".join(p for p in (summary, STATUS_TEXT[self.status()]) if p)

    def activate(self):
        self.screen.choose(self)

    def key(self, ev):
        if ev.key == pygame.K_DELETE:
            self.screen.remove(self)
            return True
        return False

    def context(self):
        self.screen.app.say("Enter installs or updates this clue pack. "
                            "Delete removes it from your Clue Packs folder.")
        return True

    def draw(self, surf, focused):
        r = self.rect
        if focused:
            pygame.draw.rect(surf, ui.SCORE_BG, r)
        status = self.status()
        ui.text(surf, self.remote.name, (r.x + 20, r.y + 30), 30, ui.WHITE,
                anchor="midleft", max_width=420)
        ui.text(surf, STATUS_TEXT[status].split(",")[0].upper(), (r.right - 20, r.y + 30),
                20, ui.FOCUS if status in (NEW, UPDATE, UPDATE_EDITED) else ui.DOTS,
                anchor="midright", max_width=160)
        ui.text(surf, self.screen.summary(self.remote), (r.x + 20, r.y + 68), 22, ui.DOTS,
                anchor="midleft", max_width=580)
        ui.dotted_line(surf, r.bottom - 1, r.x + 20, r.right - 20)
        if focused:
            ui.focus_ring(surf, r.inflate(-8, -10))


class CommunityScreen(Screen):
    title = "Community Clue Packs"

    def __init__(self, app):
        super().__init__(app)
        self.pattern = ui.Patterned()
        self.installed = Installed(app.custom.folder)
        self.remote = None  # list of RemotePack once loaded
        self.error = ""
        self._summaries: dict = {}
        self.scroll_area = pygame.Rect(0, 296, W, 720)
        self.build()
        self.load()

    # -- data -----------------------------------------------------------------

    def load(self):
        self.app.run_in_background(online.list_packs, self._loaded)

    def _loaded(self, remote, error):
        if error is not None:
            self.error = ("Community clue packs are not on GitHub yet."
                          if "Not found" in str(error) else str(error))
            self.remote = []
        else:
            self.remote = remote
            self.error = ""
            missing = [r for r in remote if r.sha not in self.installed.summaries]
            if missing:
                self.app.run_in_background(lambda: self._describe(missing), self._described)
        if self.app.screen is self:
            self.rebuild()
            focused = self.focused
            extra = "" if focused is self.info or focused is None else focused.describe()
            self.app.say(f"{self.status_text()} {extra}")
        else:
            self.build()

    @staticmethod
    def _describe(remotes):
        out = {}
        for remote in remotes:
            try:
                out[remote.sha] = describe_document(json.loads(online.fetch_blob(remote.sha)))
            except (OnlineError, ValueError):
                continue
        return out

    def _described(self, summaries, error):
        if summaries:
            self.installed.summaries.update(summaries)
            self.installed.save()

    def summary(self, remote):
        return self.installed.summaries.get(remote.sha, "")

    def status_text(self):
        if self.remote is None:
            return "Loading community clue packs from GitHub."
        if self.error:
            return self.error
        if not self.remote:
            return "There are no community clue packs yet. Be the first: press U on one of yours in Choose a Game."
        updates = sum(1 for r in self.remote
                      if self.installed.status(r) in (UPDATE, UPDATE_EDITED))
        text = f"{plural(len(self.remote), 'clue pack')}"
        if updates:
            text += f", {plural(updates, 'update')} available"
        return text + "."

    # -- layout ---------------------------------------------------------------

    def build(self):
        self.back_btn = Button((0, 50, 88, 80), "Back", self.back, icon="icon-back.png",
                               hint="Return to the previous screen")
        self.back_btn.group = "top"
        self.info = TextItem((20, 130, 600, 80), self.status_text, size=26)
        self.info.group = "info"
        self.update_all_btn = Button((20, 212, 290, 64), "Update All", self.update_all,
                                     style="pill", size=26,
                                     hint="Installs every available update")
        self.folder_btn = Button((330, 212, 290, 64), "Open Folder",
                                 self.app.open_packs_folder, style="pill", size=26,
                                 hint="Shows your Clue Packs folder")
        self.update_all_btn.group = self.folder_btn.group = "actions"
        self.rows = [PackRow(self, r, i) for i, r in enumerate(self.remote or [])]
        self.content_height = len(self.rows) * 96
        self.hint = TextItem((20, 1030, 600, 90),
                             "Enter installs or updates. Delete removes. To share your "
                             "own, press U on it in Choose a Game.", size=22)
        self.hint.focusable = False
        self.widgets = [self.back_btn, self.info, self.update_all_btn, self.folder_btn]
        self.widgets += self.rows + [self.hint]

    def rebuild(self):
        key = getattr(self.focused, "remote", None)
        self.build()
        target = next((r for r in self.rows if key is not None and r.remote.path == key.path),
                      self.rows[0] if self.rows else self.info)
        self.set_focus(target, speak=False)
        self.clamp_scroll()

    def on_enter(self, announce=True):
        self.set_focus(self.info, speak=False)
        if announce:
            self.app.say(f"{self.title}. {self.status_text()}")

    def on_resume(self):
        self.rebuild()
        super().on_resume()

    # -- actions ----------------------------------------------------------------

    def choose(self, row):
        status = row.status()
        if status in (INSTALLED, EDITED):
            self.app.say(f"{row.label} is installed. Play it from Choose a Game, "
                         "or press Delete to remove it.")
            return
        if status == UPDATE_EDITED:
            confirm(self.app, "Replace Your Edits",
                    f"You have edited {row.label}. Updating it replaces your edits "
                    "with the new version.", "Update", lambda: self.install([row.remote]))
            return
        self.install([row.remote])

    def install(self, remotes):
        def work():
            return [(r, online.fetch_blob(r.sha)) for r in remotes]

        def done(result, error):
            if error is not None:
                alert(self.app, "Download Failed", str(error))
                return
            names, skipped = [], []
            for remote, content in result:
                try:
                    raw = json.loads(content.decode("utf-8"))
                except ValueError:
                    raw = None
                if kind_of(raw) is None:
                    skipped.append(remote.name)
                    continue
                self.installed.install(remote, content)
                self.installed.summaries[remote.sha] = describe_document(raw)
                names.append(remote.name)
            self.installed.save()
            self.app.refresh_packs()
            if self.app.updates is not None:
                done_paths = {r.path for r, _ in result}
                self.app.updates.pack_updates = [
                    r for r in self.app.updates.pack_updates if r.path not in done_paths]
            self.rebuild()
            parts = []
            if names:
                parts.append(f"Installed {', '.join(names)}. "
                             "It is in Choose a Game." if len(names) == 1 else
                             f"Installed {plural(len(names), 'clue pack')}.")
            if skipped:
                parts.append(f"Skipped {', '.join(skipped)}: not a Clever Clues file.")
            problems = self.app.custom.problems
            if problems:
                parts.append("Problems in the Clue Packs folder: " + "; ".join(problems))
            self.app.say(" ".join(parts))

        what = remotes[0].name if len(remotes) == 1 else plural(len(remotes), "clue pack")
        self.app.push(WaitScreen(self.app, "Downloading", f"Downloading {what}.", work, done))

    def update_all(self):
        if not self.remote:
            self.app.say("There is nothing to update.")
            return
        updates = [r for r in self.remote if self.installed.status(r) == UPDATE]
        edited = [r for r in self.remote if self.installed.status(r) == UPDATE_EDITED]
        if not updates and not edited:
            self.app.say("All your community clue packs are up to date.")
            return
        if edited:
            names = ", ".join(r.name for r in edited)
            confirm(self.app, "Replace Your Edits",
                    f"You have edited {names}. Updating replaces your edits.",
                    "Update All", lambda: self.install(updates + edited))
            return
        self.install(updates)

    def remove(self, row):
        if row.status() == NEW:
            self.app.say(f"{row.label} is not installed.")
            return

        def do_remove():
            self.installed.remove(row.remote)
            self.app.refresh_packs()
            self.rebuild()
            self.app.say(f"Removed {row.label}. {self.focused.describe()}")

        confirm(self.app, "Remove Clue Pack",
                f"Remove {row.label} from your Clue Packs folder? Your progress is "
                "kept if you install it again.", "Remove", do_remove)

    # -- frame ----------------------------------------------------------------

    def draw_background(self, surf):
        surf.fill(ui.CLUE_BG)

    def draw(self, surf):
        super().draw(surf)
        ui.header(surf, self.title)
        self.back_btn.draw(surf, self.back_btn is self.focused and self.app.show_focus)
