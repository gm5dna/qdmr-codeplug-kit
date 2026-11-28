# Codeplug repo

A DMR radio's codeplug lives in `codeplug.yaml` (qdmr YAML) and is written to the radio with qdmr's `dmrconf` through the Makefile. You edit it, check it and write it; the owner decides what changes.

- Settings: `config.env` (`RADIO`, `DMR_ID`, home location). Missing → run the `codeplug-setup` skill.
- Radio quirks: read `notes/$RADIO.md` (if one exists) before touching the radio.
- The owner's radio facts, decisions and log: `NOTES.md`, imported below. Add to it whenever you find a quirk or the owner makes a decision, so the next session knows.

@NOTES.md

## The change loop (every codeplug change)
1. **Ask first.** Propose changes as one multiple-choice question; change only what the owner picks.
2. **Edit as text.** Write a run-once Python script (in your scratchpad, not the repo) that edits `codeplug.yaml` as text, so qdmr's `!default` and other tags survive. Never round-trip it through a YAML library.
3. **`make lint`** must report 0 errors. It runs the structure rules, `dmrconf verify` and an offline encode/decode round trip, and needs no radio.
4. **`make check EXPECT=<copy of git HEAD's codeplug.yaml>`** with the radio connected compares the radio with git. Differences there are front-panel changes: ask before overwriting them.
5. **`make write check`** writes, reads back and compares. It must say `0 unexplained differences`.
6. **Commit** as `Step N: <what changed>`, with the sources (ETCC, BrandMeister device IDs, RadioID, dates) in the body. One step per commit, so git is the changelog and the undo.

## Rules
- **Never write a decoded read-back** (`backups/*.yaml`) to the radio: some fields come back missing or rescaled. Restore from git or from a raw `backups/*.dfu`.
- Show evidence before saying something worked: the `lint:` and `check:` summary lines, or a command's exit status.
- A loss that `make lint` or `make check` reports but is harmless gets pinned to its exact values in `local.py`'s `ALLOW`, with a comment saying why, never a broad regex.
- **Kit files vs your files.** `Makefile`, `port.sh`, `scripts/*.py` (not the `scripts/*_ack.txt` lists, which are yours), `notes/`, `.claude/skills/`, `README.md`, `CLAUDE.md` and the `*.example.*` files come from the kit and update with `git pull kit main`. Personal rules, pins, routes and settings go in `config.env`, `local.py` and `NOTES.md`, never in kit files. Change a kit file only to fix something worth sending upstream.
- `backups/` and `contacts/` are not committed. Tell the owner to keep the first `.dfu` read from the radio somewhere safe outside the repo as well.

## Commands
| Command | Radio? | What it does |
|---|---|---|
| `make detect` | yes | Identify the radio and firmware |
| `make backup` | yes | Read the radio into `backups/<radio>-<time>.dfu` and `.yaml` |
| `make lint` | no | Structure rules + `dmrconf verify` + encode/decode round trip |
| `make check EXPECT=f` | yes | Read the radio and compare with `f` by name |
| `make write check` | yes | Lint, write `codeplug.yaml`, read back, compare |
| `make contacts` | no | Download the RadioID user list (kept only if it looks whole) |
| `make db` | yes | Write the user list to the radio (about 8 min on an 878) |
| `make repeaters` | no | Check every repeater against ETCC + BrandMeister and list new ones nearby |
| `make wtr` | no | UK business-radio licences near home that no channel uses (Ofcom register) |
| `make selftest` | no | The kit's own unit checks |
