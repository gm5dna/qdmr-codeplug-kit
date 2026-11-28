---
name: codeplug-setup
description: First-run setup of this codeplug repo. Checks the tools, writes config.env, reads the radio into codeplug.yaml as the baseline, runs the offline round trip, and starts NOTES.md. Use when config.env or codeplug.yaml is missing, or when the owner asks to set up, start, or connect a radio for the first time.
---

# Codeplug setup

Go one step at a time and tell the owner what each step found. Nothing is written to the radio in this skill unless the owner asks for step 8.

## 1. Tools
Check each and say what's missing, with the install command:
- `dmrconf --version`: qdmr 0.15 or later. macOS: `brew install qdmr`. Linux: the distribution's `qdmr` package, or https://dm3mat.darc.de/qdmr/.
- `python3 -c 'import yaml'`: `pip3 install pyyaml` (or the system package).
- `jq`, `curl`, `git`.
- `make selftest` must print `selftest: ok`.

## 2. config.env
If it's missing, ask the owner in one AskUserQuestion round:
- Callsign and 7-digit DMR ID (RadioID).
- Home town.
- The radio model. Map it to a key from `dmrconf --list-radios`.

Look up the town's latitude and longitude, and confirm them with the owner. Write `config.env` from `config.example.env`.

Mention the optional route in `local.py` (copy `local.example.py`). It's for a road they travel often, where they want new repeaters offered too.

## 3. Radio
1. Ask the owner to switch the radio on and plug in the programming cable. Then run `make detect`.
   - If `port.sh` finds no port, check the cable is a data cable, close any flasher or CPS software, and on macOS try another USB port.
   - Radios that don't use a serial port (some TYT and Radioddity models) need `dmrconf` autodetect instead of `port.sh`. Say so; the kit is tested on the AnyTone 878UVII only.
2. Note the firmware it reports. Check qdmr supports that firmware for this radio.
3. If `notes/$RADIO.md` exists, read it now.

## 4. Baseline
1. Run `make backup`, then copy the new `backups/<radio>-<time>.yaml` to `codeplug.yaml`.
2. Tell the owner to keep that `.dfu` somewhere safe outside the repo. It's the radio exactly as it was, and `dmrconf write` accepts it to undo everything.
3. Commit `config.env`, `codeplug.yaml` (and `local.py` if made) as `Step 0: baseline read from the radio (<radio>, firmware <x>, qdmr <y>)`.

## 5. Offline round trip
Run `make lint`. On a fresh read, ERROR lines are usually one of three things:
- **Round-trip differences** (`round trip: <path>: want …, got …`). Fields qdmr decodes differently from how it encodes them. For each one:
  - Explain what it is, using `notes/$RADIO.md` if it's there.
  - Then either pin it in `local.py`'s `ALLOW` to its exact values, or set the field to a value that round-trips.
  - Ask the owner which.
- **A positioning system with no period** (WARN). A write would set qdmr's default beacon interval. Ask whether they want automatic beacons; if not, set `period: 0 min`.
- **Time zone** (AnyTone). Set today's Europe/London offset.

Repeat until `lint: 0 error(s)`, then commit as `Step 1: …`.

## 6. NOTES.md
Create `NOTES.md` with these headings:
- Radio (model, firmware, qdmr version, date)
- Decisions (things the owner chose to keep, so they aren't raised again)
- Quirks found (anything not in `notes/$RADIO.md`)
- Log (one line per maintenance run)

Fill in what you learnt in this session, then commit.

## 7. First look
1. Run `make contacts`.
2. Run `make repeaters` (UK only: it uses ETCC).
   - Repeaters are found by callsign in channel or zone names. If the INFO line lists many duplex pairs "not tied to a callsign", offer to rename those channels.
   - Report the FAIL / WARN / NEW lines, but don't fix anything yet. That's a normal change, through the loop in CLAUDE.md.
3. Run `make wtr` (UK only: Ofcom's register). It lists analogue business-radio licences near home that no channel uses, as candidates for receive-only listening channels. Offer them with AskUserQuestion. Put declined ones in `scripts/wtr_ack.txt`.

## 8. Prove the loop (offer, don't push)
Offer a `make write check` of the unchanged baseline. It writes the radio back as it already is, then reads it back and compares, so the owner sees the whole loop work once before making real changes.

Only do it if they say yes, and only after step 5 has 0 errors. It must report `0 unexplained differences`.
