#!/usr/bin/env python3
"""Offline lint for the codeplug: structure rules plus the encode/decode round trip. No radio needed.

usage: lint.py [codeplug.yaml]          exit 1 on any ERROR (WARN lines don't fail)

ERROR  broken references; duplicate IDs or names; names over 16 characters; scan list over 50 or
       zone over 250 channels (AnyTone limits; dmrconf verify knows each radio's own); repeated channel
       within a zone; roaming channel without a colour code; boot channel not in its zone;
       AnyTone GPS time zone not today's Europe/London offset (the radio has no DST);
       dmrconf verify errors; encode/decode/check.py differences; anything local.py's rules() reports
WARN   dmrconf verify warnings (except qdmr's "under development" notice and its false APRS icon warning);
       positioning system with no period (qdmr then writes its default interval)

Your own rules go in local.py:  def rules(d, err, warn): ...  (d = the loaded YAML; append strings)
"""
import datetime, os, re, subprocess, sys, tempfile
from zoneinfo import ZoneInfo
import yaml
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit

RF = ('rxFrequency', 'txFrequency', 'rxOnly', 'rxTone', 'txTone', 'bandwidth', 'colorCode', 'timeSlot',
      'contact', 'groupList', 'admit')


class Loader(yaml.SafeLoader): pass
Loader.add_multi_constructor('!', lambda l, tag, n: None)


def lint(d):
    err, warn = [], []
    ch = {}
    for c in d['channels']:
        (kind, v), = c.items()
        if v['id'] in ch: err.append(f"duplicate channel id {v['id']}")
        ch[v['id']] = (kind, v)
    ids = set(ch)
    names = [v['name'] for _, v in ch.values()]
    for n in sorted({n for n in names if names.count(n) > 1}): err.append(f'duplicate channel name {n!r}')
    for n in names:
        if len(n) > 16: err.append(f'channel name over 16 characters: {n!r}')

    for z in d.get('zones') or []:
        lst = (z.get('A') or []) + (z.get('B') or [])
        if len(z['name']) > 16: err.append(f"zone name over 16 characters: {z['name']!r}")
        if len(lst) > 250: err.append(f"zone {z['name']}: {len(lst)} channels (limit 250)")
        for i in lst:
            if i not in ids: err.append(f"zone {z['name']}: unknown channel {i}")
        for i in sorted({i for i in lst if lst.count(i) > 1}):
            err.append(f"zone {z['name']}: {ch[i][1]['name'] if i in ch else i!r} listed more than once")
        sigs = {}
        for i in lst:
            if i not in ch: continue
            k, v = ch[i]
            sig = (k,) + tuple(str(v.get(f)) for f in RF)
            if sig in sigs and sigs[sig] != i:
                err.append(f"zone {z['name']}: {v['name']!r} repeats {ch[sigs[sig]][1]['name']!r}")
            sigs.setdefault(sig, i)
    scan_ids = set()
    for s in d.get('scanLists') or []:
        scan_ids.add(s['id'])
        if len(s['channels']) > 50: err.append(f"scan list {s['name']}: {len(s['channels'])} channels (limit 50)")
        for i in s['channels'] + [s[k] for k in ('primary', 'secondary', 'revert') if s.get(k)]:
            if i not in ids: err.append(f"scan list {s['name']}: unknown channel {i}")
    for k, v in ch.values():
        if v.get('scanListRef') and v['scanListRef'] not in scan_ids:
            err.append(f"{v['name']}: unknown scan list {v['scanListRef']}")

    for r in d.get('roamingChannels') or []:
        if r.get('colorCode') is None:
            err.append(f"roaming {r['name']}: no colorCode (qdmr writes CC16 = keep current CC)")
    for p in d.get('positioning') or []:
        (_, v), = p.items()
        if v.get('period') is None:
            warn.append(f"positioning {v['name']}: no period, so qdmr writes its default interval "
                        "(33.5 min on the 878); set '0 min' for manual-only beacons")
    boot = (d.get('settings') or {}).get('boot') or {}
    if boot.get('defaultChannel'):
        zid = {z['id']: z for z in d.get('zones') or []}
        for side in 'AB':
            z, c = zid.get(boot.get('zone' + side)), boot.get('channel' + side)
            if not z or c not in (z.get('A') or []):
                err.append(f'boot channel {side}: {c} is not in zone {boot.get("zone" + side)}')
    # AnyTone radios have no DST, so the codeplug must carry today's London offset or the clock is an hour out
    tz = (((d.get('settings') or {}).get('anytone') or {}).get('gpsSettings') or {}).get('timeZone')
    if tz is not None:
        want = {0: 'UTC', 1: 'UTC+01:00'}[datetime.datetime.now(ZoneInfo('Europe/London')).utcoffset().seconds // 3600]
        if tz != want:
            err.append(f'GPS timeZone {tz!r}, but London is on {want} today (radio has no DST): set {want}')
    return err, warn


def roundtrip(path, radio):
    """dmrconf verify + encode/decode + check.py, as the offline gate."""
    err, warn = [], []
    r = subprocess.run(['dmrconf', '-R', radio, 'verify', path], capture_output=True, text=True)
    for line in re.sub(r'\x1b\[[0-9;]*m', '', r.stdout + r.stderr).splitlines():
        if 'under development' in line or not line.strip():
            continue
        if re.search(r"The enum value '\w+' cannot be encoded\. Valid values are \.", line):
            continue   # qdmr 0.15.1 says this for every APRS icon, yet encodes it
        msg = line.split(': ', 1)[-1].strip()
        (warn if line.lstrip().startswith('Warn') or msg.startswith('Warn') else err).append('dmrconf verify: ' + msg)
    if r.returncode:
        err.append(f'dmrconf verify exit {r.returncode}')
    with tempfile.TemporaryDirectory() as t:
        stem = os.path.join(t, 'x')
        for cmd in (['encode', path, stem + '.dfu'], ['decode', stem + '.dfu', stem + '.yaml']):
            r = subprocess.run(['dmrconf', '-R', radio] + cmd, capture_output=True, text=True)
            if r.returncode:
                return err + [f"dmrconf {cmd[0]} failed: {r.stderr.strip()[-300:]}"], warn
        r = subprocess.run([sys.executable, os.path.join(kit.ROOT, 'scripts', 'check.py'), path, stem],
                           capture_output=True, text=True)
        last = (r.stdout.strip().splitlines() or ['?'])[-1]
        if r.returncode:
            err += ['round trip: ' + l for l in (r.stdout + r.stderr).strip().splitlines()]
        else:
            print('round trip: ' + last)
    return err, warn


def main(argv):
    path = argv[0] if argv else os.path.join(kit.ROOT, 'codeplug.yaml')
    cfg, loc = kit.config(), kit.local()
    if not os.path.exists(path):
        sys.exit(f'{path} missing: run /codeplug-setup in Claude Code to read your radio first')
    d = yaml.load(open(path), Loader=Loader)
    err, warn = lint(d)
    if hasattr(loc, 'rules'):
        loc.rules(d, err, warn)
    e2, w2 = roundtrip(path, cfg['RADIO'])
    err += e2; warn += w2
    for w in warn: print('WARN  ' + w)
    for e in err: print('ERROR ' + e)
    print(f'lint: {len(err)} error(s), {len(warn)} warning(s)')
    return 1 if err else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
