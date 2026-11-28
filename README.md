# qdmr-codeplug-kit

Keep your DMR radio's codeplug as text in git, and let [Claude Code](https://claude.com/claude-code) edit it, check it, write it to the radio and prove the write landed. You decide what changes; Claude does the typing and the checking.

The radio is programmed with [qdmr](https://dm3mat.darc.de/qdmr/)'s command-line tool `dmrconf` instead of the vendor's Windows CPS. Every channel, zone and talkgroup is plain YAML that can be diffed, reviewed and rolled back.

**Status:** built and used on an AnyTone AT-D878UVII Plus (firmware 4.00, qdmr 0.15.1) on macOS. Other qdmr radios and Linux should work but are untested. The repeater check covers the UK (it uses the RSGB's ETCC list).

## What you get
- **A Makefile** with one target per radio action: `backup`, `write`, `check`, `lint`, `contacts`, `db`, `repeaters`.
- **An offline lint** (`make lint`): structure rules, `dmrconf verify`, and an encode/decode round trip that catches qdmr losses before anything reaches the radio.
- **A read-back check** (`make write check`): it writes, reads the radio back and compares every object by name. Only known, pinned losses are excused.
- **A repeater check** (`make repeaters`): every repeater in your codeplug against [ETCC](https://ukrepeater.net) and [BrandMeister](https://brandmeister.network), plus operational repeaters near home (or along a route you travel) that you don't have yet.
- **A business-radio sweep** (`make wtr`): analogue licences near home from Ofcom's [Wireless Telegraphy Register](https://www.ofcom.org.uk/spectrum/radio-spectrum-and-the-law/wireless-telegraphy-register) that your codeplug doesn't have yet, for receive-only listening channels.
- **Two Claude Code skills:** `/codeplug-setup` for the first run, and `/codeplug-maintenance` for contacts and repeater upkeep.
- **`CLAUDE.md`**, so every session follows the same safe change loop.
- **[notes/d878uv2.md](notes/d878uv2.md):** what qdmr 0.15.1 gets wrong on the 878UVII, and how to live with it.

## Requirements
- qdmr 0.15 or later (`brew install qdmr` on macOS).
- python3 with PyYAML, plus jq, curl and git.
- [Claude Code](https://claude.com/claude-code).
- A USB programming cable.

## Quick start
1. Click **Use this template** on GitHub, then clone your new repo. Keep it private: it will hold your DMR ID and your codeplug.
2. Plug in the radio, `cd` into the repo and run `claude`.
3. Type `/codeplug-setup`. Claude will:
   - check the tools and ask for your callsign, DMR ID, home town and radio model;
   - read the radio as your baseline and run the offline round trip;
   - explain anything qdmr doesn't round-trip, and start `NOTES.md`.

Nothing is written to the radio during setup unless you ask.

After that, just ask: *"add GB3XX to the FM zone"*, *"move TG 2355 to timeslot 1 on every repeater"*, *"run codeplug maintenance"*.

## The change loop
```mermaid
flowchart LR
  A[You pick the changes] --> B[Claude edits the YAML<br/>run-once script, as text]
  B --> C[make lint<br/>no radio needed]
  C -- errors --> B
  C -- 0 errors --> D[make check<br/>radio vs git]
  D -- front-panel drift? you decide --> E[make write check<br/>write, read back, compare]
  E -- unexplained difference --> B
  E -- 0 unexplained --> F[Commit as Step N<br/>sources in the message]
```
One step per commit means git is both the changelog and the undo. Never write a decoded read-back to the radio: some fields come back missing or rescaled. Restore from git or a raw `.dfu` instead.

## Your files and the kit's files
| Yours (the kit never ships them) | The kit's (updated upstream) |
|---|---|
| `config.env`: radio, DMR ID, home location | `Makefile`, `port.sh`, `scripts/*.py` |
| `local.py`: your lint rules, read-back pins, route, other-network repeaters | `CLAUDE.md`, `.claude/skills/` |
| `NOTES.md`: your radio's facts, decisions and log | `notes/`, `README.md`, `*.example.*` |
| `codeplug.yaml`, `scripts/repeater_ack.txt`, `scripts/wtr_ack.txt` | |

Keep personal changes in your files, and kit updates merge cleanly:
```sh
git remote add kit https://github.com/gm5dna/qdmr-codeplug-kit
git fetch kit && git merge kit/main --allow-unrelated-histories   # first time only
git pull kit main                                                 # after that
```

## Adding another radio
Copy `notes/d878uv2.md` to `notes/<radio key>.md` and record what you find. Read-back losses that are the same for every codeplug on that radio belong in `ALLOW` in `scripts/check.py`. Pull requests are welcome.

## Licence
MIT. See [LICENSE](LICENSE).
