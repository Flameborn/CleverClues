"""Make a release: bump the version, test, commit, tag and push.

    uv run python tools/release.py            # next update: 1.3.6+u1 -> 1.3.6+u2
    uv run python tools/release.py 1.3.6+u5   # a specific version
    uv run python tools/release.py --no-push  # commit and tag only

Pushing the tag (v1.3.6+u2) starts .github/workflows/release.yml, which builds
the macOS and Windows packages and publishes the GitHub release that the game
offers as an update.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INIT = ROOT / "src" / "cleverclues" / "__init__.py"
PYPROJECT = ROOT / "pyproject.toml"
VERSION_RE = re.compile(r"^(\d+\.\d+\.\d+)(?:\+u(\d+))?$")


def run(*cmd: str, capture: bool = False) -> str:
    result = subprocess.run(cmd, cwd=ROOT, text=True,
                            capture_output=capture)
    if result.returncode != 0:
        if capture:
            sys.stderr.write(result.stdout + result.stderr)
        sys.exit(f"Failed: {' '.join(cmd)}")
    return result.stdout.strip() if capture else ""


def current_version() -> str:
    m = re.search(r'__version__ = "([^"]+)"', INIT.read_text())
    if not m:
        sys.exit("No __version__ in src/cleverclues/__init__.py")
    return m.group(1)


def next_version(version: str) -> str:
    m = VERSION_RE.match(version)
    if not m:
        sys.exit(f"Can't read the version {version!r}")
    base, update = m.group(1), int(m.group(2) or 0)
    return f"{base}+u{update + 1}"


def set_version(version: str) -> None:
    INIT.write_text(re.sub(r'__version__ = "[^"]+"', f'__version__ = "{version}"',
                           INIT.read_text()))
    PYPROJECT.write_text(re.sub(r'(?m)^version = "[^"]+"', f'version = "{version}"',
                                PYPROJECT.read_text(), count=1))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("version", nargs="?", help="e.g. 1.3.6+u2 (default: next update)")
    parser.add_argument("--no-push", action="store_true", help="don't push to GitHub")
    args = parser.parse_args()

    old = current_version()
    version = args.version or next_version(old)
    if not VERSION_RE.match(version):
        sys.exit(f"{version!r} isn't a version like 1.3.6 or 1.3.6+u2")
    tag = f"v{version}"

    if run("git", "status", "--porcelain", capture=True):
        sys.exit("Commit or stash your changes first; the release commit should "
                 "only change the version.")
    branch = run("git", "rev-parse", "--abbrev-ref", "HEAD", capture=True)
    if branch != "main":
        sys.exit(f"Releases are made from main, not {branch}.")
    if run("git", "tag", "--list", tag, capture=True):
        sys.exit(f"The tag {tag} already exists.")

    print(f"Releasing {version} (was {old})")
    if version != old:
        set_version(version)
        run("uv", "lock")
    run("uv", "run", "pytest", "-q")
    if version != old:
        run("git", "add", str(INIT), str(PYPROJECT), str(ROOT / "uv.lock"))
        run("git", "commit", "-m", f"Release {version}")
    run("git", "tag", "-a", tag, "-m", f"Clever Clues {version}")
    if args.no_push:
        print(f"Tagged {tag}. Push with: git push origin main {tag}")
        return
    run("git", "push", "origin", "main", tag)
    print(f"Pushed {tag}. GitHub Actions now builds and publishes the release.")


if __name__ == "__main__":
    main()
