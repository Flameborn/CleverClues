# Community clue packs

Every `.json` file in this folder shows up in the game under **Community Clue
Packs** (G on Choose a Game), where players can install it and get updates.

To add one, press **U** on your clue pack in the game (Shift+U for a whole
category). The game opens a pull request here for you. Each pull request is
checked automatically with `tools/validate_packs.py`.

A file is either one clue pack:

```json
{"kind": "cleverclues.pack", "version": 1, "key": "custom-1a2b3c4d5e",
 "name": "Birds", "length": 3, "category": "Animals",
 "clues": [{"id": "birds-1", "clue": "a night bird", "answer": "OWL"}]}
```

or a category holding several packs:

```json
{"kind": "cleverclues.category", "version": 1, "title": "Animals",
 "packs": [{"key": "custom-1a2b3c4d5e", "name": "Birds", "length": 3, "clues": []}]}
```

`clue` and `answer` may be a string, or `{"en_GB": ..., "en_US": ...}` when the
UK and US versions differ. Every answer in a pack has `length` letters, and no
two clues in a pack share an answer. A pack whose `key` is a built-in pack's key
(such as `3letterlist`) replaces that pack: an edited copy of a built-in game.
