---
name: codeplug-maintenance
description: Periodic upkeep of the codeplug in this repo. Refreshes the RadioID contacts list (and optionally writes it to the radio) and checks every repeater and gateway in the codeplug against ETCC and BrandMeister for closures, frequency/tone/colour-code changes, BM statics on the wrong slot, and new repeaters nearby. Use when the owner asks for codeplug maintenance, a contacts update or a repeater check.
---

# Codeplug maintenance

Before touching the radio, read `NOTES.md` (the owner's decisions and log) and `notes/$RADIO.md` (radio quirks, if one exists). If `config.env` or `codeplug.yaml` is missing, run the `codeplug-setup` skill instead.

## 0. Pre-flight
- Run `git status --short`. If `codeplug.yaml` has uncommitted changes, stop and ask: they may be unfinished work.
- Note whether the radio is plugged in: `ls /dev/cu.usbmodem* /dev/ttyACM* 2>/dev/null`. Steps 1 and 2 don't need it.

## 1. Contacts list (download only)
- Run `make contacts`. It prints `RadioID users: <old> -> <new>` and keeps the old file unless the download parses and has at least 90 per cent of the old count.
- Report both counts. If make failed, say so; the old list is still in place.

## 2. Repeater check (read-only)
`make repeaters` (`scripts/repeater_check.py`, about 10–20 s) prints FAIL / WARN / INFO / NEW lines and a summary.

Triage each line against `NOTES.md` before reporting it as new:
- **FAIL:** the codeplug disagrees with ETCC or BrandMeister (frequency, CTCSS, colour code, or a BM static on the other slot). Confirm it on the source page or API, then propose the fix.
- **WARN:** closed, not heard for over 14 days, or not listed. If `NOTES.md` says the owner kept it on purpose, say "still the case" rather than raising it again.
- **INFO:** DMR repeaters on other networks (`OTHER_NET` in `local.py`), acknowledged candidates, and duplex channels not tied to a callsign. Expected. If an other-network repeater now appears on BrandMeister, mention it.
- **NEW:** operational FM or DMR repeaters and gateways that the codeplug lacks.
  - Area covered: within `RADIUS_KM` of home (`config.env`), or within `CORRIDOR_KM` of the `ROUTE` in `local.py`.
  - Sources: ETCC, plus "BrandMeister only" for DMR repeaters heard in the last 14 days that ETCC doesn't list.
  - Check the town and locator before suggesting one. A 4-character locator is rough, and some are wrong.
  - For each candidate, find the network and colour code (RadioID, BrandMeister) and the zone it would join. If the owner keeps travel copies (`COPY_PREFIX` in `local.py`) and it's on the route, add a copy too.
  - When the owner declines a candidate, or it's a false positive, add a line to `scripts/repeater_ack.txt`: `CALLSIGN  reason (DD/MM/YYYY)`. That stops it being reported again. Commit the file with the run's other changes.

## 2b. Business-radio sweep (read-only, UK)
`make wtr` (`scripts/wtr_check.py`, about 20–40 s, streams Ofcom's ~55 MB register) lists NEW lines: live analogue licences within `WTR_RADIUS_KM` of home on frequencies no channel uses.
- Group candidates by licensee and say where each is (distance, grid reference) and what it probably is (estate, quarry, venue, taxis…).
- Added channels are receive only (`rxOnly: true`), Narrow, in a listening zone with its scan list. Watch the 50-channel scan list limit.
- Declined licences go in `scripts/wtr_ack.txt`: `LICENCE  licensee, reason (DD/MM/YYYY)`. Commit it with the run's other changes.

Then ask with AskUserQuestion, with the repeater and business-radio proposals as separate questions, which ones to make. Nothing changes without a yes.

## 3. Codeplug changes (only if the owner approved some)
Follow the change loop in `CLAUDE.md`:
1. A run-once Python script in your scratchpad edits the YAML as text.
2. A travel copy must change together with its original channel.
3. `make lint` must report 0 errors. Run it before anything touches the radio.
4. With the radio connected, run `make check EXPECT=<git HEAD copy>`. Ask before overwriting any front-panel drift.
5. `make write check` must report 0 unexplained differences.
6. Commit as `Step N: …`, with the sources (ETCC, BM device IDs, dates) in the body.

## 4. Write contacts to the radio (optional; ask first)
- Ask only if the radio is connected and the contacts count changed.
- `make db` can take several minutes (about 8 on an 878). Run it in the background with an ERROR watchdog, because dmrconf prints no progress when piped:
  `make db 2>&1 | awk '{print} /ERROR/{system("pkill -f write-db"); exit 1}'`
- If the radio stops answering (`Cannot enter program mode`), follow the recovery in `notes/$RADIO.md`, then run `make detect`.
- Report the exit status. A clean exit is the only evidence that it succeeded.

## 5. Record and report
- In `NOTES.md` under Log, add one line: "DD/MM/YYYY maintenance: contacts N, repeater check X FAIL / Y WARN / Z NEW, WTR W NEW, changes …". Commit it.
- Finish with a short summary: the contacts count, what the check found, what changed (commit hash), and what was left and why.
