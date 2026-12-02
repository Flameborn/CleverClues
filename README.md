# Clever Clues (desktop)

An accessible macOS/Windows recreation of **Clever Clues**, the iOS word game by
Andrew Tetlaw (Dexagogo). It uses the original clues (all 3,780, every pack
unlocked), artwork and sounds, extracted from the 1.3.6 IPA. The original game code is not used.

## Play

```sh
uv run cleverclues
```

Speech goes through [Prism](https://pypi.org/project/prismatoid/): VoiceOver on
macOS when it is running (AVSpeech otherwise), and NVDA, JAWS and other screen
readers or SAPI/OneCore on Windows. Prism notices a screen reader being started or
quit while the game is open and switches output. In Settings, Speech can be
*Always*, *Screen reader only* or *Off*. Set *Letter grid navigation* to
*Flick* to move through the grid like VoiceOver flicking: blanks are skipped and
movement wraps around. Quick Play picks a random category, and a new random
category after each round.

### Keys

| Where | Key | Action |
|---|---|---|
| Everywhere | Tab / Shift+Tab | Move between groups (e.g. top bar, clues, guess, letter grid) |
| | Arrows | Move between items |
| | Enter / Space | Activate |
| | Escape | Back |
| | F1 | How to Play |
| | Menu key / Shift+F10 / right-click / long press | Share (copies text to the clipboard) |
| Choose a Game, Community Clue Packs | Page Up / Page Down | Previous / next category |
| | E / Shift+E | Edit the selected clue pack / rename its custom category |
| | R | Restore a built-in pack to its original clues, after confirmation |
| | N / Shift+N | New clue pack in that category / new category |
| | O | Open the Clue Packs folder in Finder / Explorer |
| | G | Community Clue Packs: install and update packs other players shared |
| | U / Shift+U | Share the selected pack / its custom category on GitHub |
| | Delete / Shift+Delete | Delete an empty custom category / a pack's custom category, after confirmation |
| Clue editor | Enter / E | Edit the selected clue |
| | Delete | Delete the selected clue, after confirmation |
| | Tab / Shift+Tab | Move between fields and buttons |
| Game | A–Z | Pick that letter from the grid |
| | Backspace / Shift+Backspace | Delete last letter / clear guess |
| | 1–6 | Hint for that clue (same as Enter on the clue) |
| | Ctrl/Cmd+N | New game (asks first) |
| | F2 / F3 / F4 | Read guess / clues left / letters left |
| Letter grid | Arrows, Home, End, Enter | Move between tiles, pick tile |
| Letter grid (Flick mode) | Right/Down, Left/Up | Next / previous letter, skipping blanks and wrapping around |

## Clue packs, the editor and sharing

Clue packs you make or edit are plain JSON files in the **Clue Packs** folder
(`~/Library/Application Support/Clever Clues/Clue Packs` on macOS,
`%APPDATA%\Clever Clues\Clue Packs` on Windows); press O on Choose a Game to
open it. The game reads every `.json` file there, so sharing is just copying
files: drop a file someone gave you into the folder and it appears in Choose a
Game, no importing. The folder is read again whenever Choose a Game is shown or
the window regains focus, and files that can't be used are named, with the
reason. The file format is described in [packs/README.md](packs/README.md).

A file holds either one clue pack (which joins the category it names, or
*Other Clue Packs*) or a whole custom category. A pack with a built-in pack's
key is an edited copy of that built-in game, so edits can be shared too. The
editor writes every change straight back to the pack's file, and built-in packs
keep their position in Choose a Game. Packs from the old single
`clues/custom.json` are moved into the folder on first start.

Categories are spoken as groups when the arrows move into their clue packs,
rather than being separate heading stops. An empty custom category has an
`Empty` item, where N creates its first clue pack.

The clue form follows the UK or US variant selected in Settings. If a clue or
answer differs between variants, turn on *Different US clue* or *Different US
answer* (or *Different UK* when using US spelling) to type the other variant;
otherwise the same wording is saved for both.

### GitHub: community packs and updates

The game uses its GitHub repository (`REPO` in `src/cleverclues/online.py`):

* **Community Clue Packs** (G) lists the `.json` files in the repository's
  `packs/` folder, grouped by category (Page Up / Page Down move between
  categories), with each pack's author and description. At start the game says
  how many packs are new since you last looked and how many of yours have
  updates. Git's file hashes show which installed packs have updates,
  and whether you edited one since installing it, so there is no index to keep
  up to date.
* **Sharing** (U, or Share on GitHub in the editor) opens a pull request adding
  the pack to `packs/`. The first time, the game shows a code, copies it to the
  clipboard and opens github.com/login/device; after you authorize, the fork,
  branch, commit and pull request are made for you. You can add a description,
  and your GitHub name is saved as the author. Sharing the same pack again while
  its pull request is open adds the new version to that pull request instead of
  opening another; after it is merged, a new pull request updates the same file.
  Your packs say whether they are waiting for review, shared, or changed since
  you shared them, and the game tells you when a pull request is accepted. Pull requests touching
  `packs/` are checked by `.github/workflows/packs.yml` with
  `tools/validate_packs.py`. Signing in needs a GitHub OAuth app with *Device
  Flow* enabled: put its client id in `CLIENT_ID`. Until then, sharing opens
  GitHub's web editor with the pack filled in, which also forks and opens a pull
  request.
* **Game updates** are GitHub releases. At start (unless *Check for updates* is
  off in Settings) and with Check for Updates, the game compares the latest
  release with its own version. A packaged game downloads the release zip for
  its platform, swaps itself and restarts; run from source, it opens the release
  page.

Versions are the original's version plus an update number: `1.3.6+u1`,
`1.3.6+u2`, and so on. To release, set `__version__` in
`src/cleverclues/__init__.py` and `version` in `pyproject.toml`, then push the
tag `v1.3.6+u2`: `.github/workflows/release.yml` builds both platforms and
publishes `CleverClues-1.3.6-u2-macOS-arm64.zip` and
`CleverClues-1.3.6-u2-Windows-x64.zip`.

## Build packages

```sh
uv run pyinstaller --noconfirm packaging/cleverclues.spec
"dist/Clever Clues.app/Contents/MacOS/Clever Clues" --check   # macOS
"dist\Clever Clues\Clever Clues.exe" --check                  # Windows
```

PyInstaller does not cross-compile. On a Mac with CrossOver installed,
`packaging/build_windows_wine.sh` builds the Windows package in a dedicated
`cleverclues-build` bottle, installing Windows Python and the locked dependencies
on first run. Output goes to `dist/windows/`. On Windows itself, run the
pyinstaller command above. `--check` loads the clues, sounds and speech backend
without opening a window, and exits non-zero if something is missing.

## Development

```sh
uv run pytest
uv run python tools/extract_assets.py 552781624_1.3.6.zip   # regenerate data/assets
```

`tools/cgbi.py` converts Apple's "CgBI" crushed PNGs to standard PNGs.

## How faithful is it?

The original binary is FairPlay-encrypted, so the game logic was rebuilt from
the app's resources (storyboards, Core Data model, clue plists, help pages and
screenshots) and recollection of the rules, not from disassembly.
