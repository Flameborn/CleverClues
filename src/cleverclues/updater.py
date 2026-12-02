"""Installing a new release of the packaged game in place.

The release zip for this platform is downloaded and unpacked next to the
installed copy. A small script then waits for the game to quit, swaps the new
copy in (keeping the old one until the swap succeeded) and starts the game
again. When the game isn't a packaged build (``uv run``) there is nothing to
replace, so the release page is opened instead.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from . import __version__
from .online import OnlineError, Release, _context


def can_install() -> bool:
    return bool(getattr(sys, "frozen", False)) and install_target() is not None


def install_target() -> Path | None:
    """The .app bundle (macOS) or the program folder (Windows) to replace."""
    exe = Path(sys.executable).resolve()
    if sys.platform == "darwin":
        for parent in exe.parents:
            if parent.suffix == ".app":
                return parent
        return None
    if sys.platform == "win32":
        return exe.parent
    return None


def _download(url: str, dest: Path, progress=None) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": f"CleverClues/{__version__}"})
    try:
        with urllib.request.urlopen(req, timeout=60, context=_context()) as resp, \
                open(dest, "wb") as out:
            total = int(resp.headers.get("Content-Length") or 0)
            done = 0
            while chunk := resp.read(1 << 16):
                out.write(chunk)
                done += len(chunk)
                if progress and total:
                    progress(done / total)
    except OSError as e:
        raise OnlineError("The download failed. Check your internet connection.") from e


def prepare(release: Release, progress=None) -> Path:
    """Download and unpack the update; returns the folder holding the new copy."""
    url = release.asset_for(sys.platform)
    target = install_target()
    if url is None or target is None:
        raise OnlineError("There is no download for this computer in that release.")
    staging = Path(tempfile.mkdtemp(prefix="cleverclues-update-"))
    archive = staging / "update.zip"
    _download(url, archive, progress)
    unpacked = staging / "new"
    if sys.platform == "darwin":
        # ditto keeps the symlinks and permissions an app bundle needs.
        result = subprocess.run(["ditto", "-x", "-k", str(archive), str(unpacked)],
                                capture_output=True)
        if result.returncode != 0:
            raise OnlineError("The update could not be unpacked.")
    else:
        with zipfile.ZipFile(archive) as z:
            z.extractall(unpacked)
    archive.unlink(missing_ok=True)
    new = unpacked / target.name
    if not new.exists():
        found = [p for p in unpacked.iterdir() if p.suffix == target.suffix or p.is_dir()]
        if not found:
            raise OnlineError("The update download was not what the game expected.")
        new = found[0]
    if not os.access(target.parent, os.W_OK):
        raise OnlineError(f"The game can't replace itself in {target.parent}. "
                          "Download the update from the release page instead.")
    return new


def launch_swap(new: Path) -> None:
    """Start the script that swaps in ``new`` once this process exits."""
    target = install_target()
    pid = os.getpid()
    if sys.platform == "darwin":
        script = new.parent.parent / "swap.sh"
        script.write_text(f"""#!/bin/sh
while kill -0 {pid} 2>/dev/null; do sleep 0.2; done
old="{target}.old"
rm -rf "$old"
mv "{target}" "$old" && mv "{new}" "{target}" && rm -rf "$old" || {{
    [ -d "$old" ] && [ ! -d "{target}" ] && mv "$old" "{target}"
}}
xattr -dr com.apple.quarantine "{target}" 2>/dev/null
open "{target}"
rm -rf "{new.parent.parent}"
""")
        script.chmod(0o755)
        subprocess.Popen(["/bin/sh", str(script)], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif sys.platform == "win32":
        exe = target / Path(sys.executable).name
        script = new.parent.parent / "swap.cmd"
        script.write_text(f"""@echo off
:wait
tasklist /FI "PID eq {pid}" 2>NUL | find "{pid}" >NUL && (timeout /t 1 /nobreak >NUL & goto wait)
robocopy "{new}" "{target}" /E /R:5 /W:1 /NJH /NJS /NFL /NDL >NUL
start "" "{exe}"
rmdir /s /q "{new.parent.parent}"
""")
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
            subprocess, "DETACHED_PROCESS", 0)
        subprocess.Popen(["cmd", "/c", str(script)], creationflags=flags, close_fds=True)


def discard(new: Path) -> None:
    shutil.rmtree(new.parent.parent, ignore_errors=True)
