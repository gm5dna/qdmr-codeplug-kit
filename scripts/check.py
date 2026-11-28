#!/usr/bin/env python3
"""Compare a qdmr codeplug with a radio read-back, by name (qdmr renumbers IDs on read-back).

usage: check.py EXPECT.yaml STEM      (STEM.yaml = decoded read-back, STEM.dfu = raw image)

Every section is compared; objects missing from or extra in the read-back are errors.
Only the known qdmr 0.15.1 round-trip losses in ALLOW, plus the user's own pins in local.py
(ALLOW = [...], same shape), are excused. Roaming colour codes are never decoded by qdmr, so on
the AnyTone 878 they are checked in the raw DFU instead. Exit 1 on any difference.
"""
import os, re, sys, yaml
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit

MISSING = '<absent>'

class Loader(yaml.SafeLoader): pass
Loader.add_multi_constructor('!', lambda l, tag, n: f'!{tag} {l.construct_scalar(n)}'.rstrip())

# (path regex, test(want, got)): known lossy round-trips for every codeplug, each pinned to its exact values.
# A value that comes back on a different scale (squelch, mic gain...) is pinned per user in local.py.
ALLOW = [
    (r'channels/.*\.anytone\.throughMode', lambda w, g: (w, g) == (True, False)),  # read, never written for the 878
    (r'roamingChannels/.*\.colorCode', lambda w, g: g == MISSING),  # never decoded: checked in the DFU below
    (r'positioning/.*\.period', lambda w, g: str(w).split()[0] == '0' and g == MISSING),  # 0 = auto TX off, omitted
]
# ponytail: the roaming CC byte layout is verified on the AT-D878UVII only; add a radio here once checked on it
ROAMING_CC_RADIOS = ('d878uv', 'd878uv2')

def load(path):
    return yaml.load(open(path), Loader=Loader)

def flatten(d):
    """{'section/name': object} with every ID reference replaced by the referenced object's name."""
    names = {}
    def collect(x):
        if isinstance(x, dict):
            if 'id' in x and 'name' in x: names[x['id']] = x['name']
            for v in x.values(): collect(v)
        elif isinstance(x, list):
            for v in x: collect(v)
    collect(d)
    def deref(x):
        if isinstance(x, dict): return {k: deref(v) for k, v in x.items() if k != 'id'}
        if isinstance(x, list): return [deref(v) for v in x]
        return names.get(x, x) if isinstance(x, str) else x
    lists = {k: d.get(k) or [] for k in ('radioIDs', 'contacts', 'channels', 'positioning', 'groupLists',
                                         'zones', 'scanLists', 'roamingChannels', 'roamingZones')}
    lists['commercial/encryptionKeys'] = (d.get('commercial') or {}).get('encryptionKeys') or []
    lists['sms/templates'] = (d.get('sms') or {}).get('templates') or []
    flat = {}
    for sec, items in lists.items():
        for item in items:
            typ, obj = next(iter(item.items())) if len(item) == 1 and isinstance(next(iter(item.values())), dict) else (None, item)
            key = f'{sec}/{obj["name"]}'
            while key in flat: key += "'"  # duplicate names stay distinct, in order
            flat[key] = {**deref(obj), **({'type': typ} if typ else {})}
    for k, v in d.items():  # settings, version, sms.format and anything new
        if k in lists: continue
        if k in ('commercial', 'sms'):
            v = {kk: vv for kk, vv in v.items() if kk not in ('encryptionKeys', 'templates')}
        flat[k] = deref(v)
    return flat

def diffs(a, b, path):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b), key=str):
            yield from diffs(a.get(k, MISSING), b.get(k, MISSING), f'{path}.{k}')
    elif a != b:
        yield path, a, b

def bcd(freq):  # AnyTone stores frequencies as big-endian BCD in 10 Hz units
    value, unit = freq.split()
    assert unit == 'MHz', freq
    return bytes.fromhex(f'{round(float(value) * 1e5):08d}')

def roaming_cc(want, dfu):
    """Each roaming channel: RX+TX BCD found exactly once; then byte +8 = CC (16 = none), +9 = slot."""
    raw, bad = open(dfu, 'rb').read(), []
    for rc in want.get('roamingChannels') or []:
        pat = bcd(rc['rxFrequency']) + bcd(rc['txFrequency'])
        hits = [m.start() for m in re.finditer(re.escape(pat), raw)]
        if len(hits) != 1:
            bad.append(f'roaming {rc["name"]}: {len(hits)} matches for its frequencies in {dfu}')
            continue
        cc, slot = raw[hits[0] + 8], raw[hits[0] + 9]
        want_cc, want_slot = rc.get('colorCode', 16), {'TS1': 0, 'TS2': 1}.get(rc.get('timeSlot'), slot)
        if (cc, slot) != (want_cc, want_slot):
            bad.append(f'roaming {rc["name"]}: DFU CC {cc} slot {slot}, want CC {want_cc} slot {want_slot}')
    return bad, len(want.get('roamingChannels') or [])

def main(expect, stem):
    allow = ALLOW + list(getattr(kit.local(), 'ALLOW', []))
    want_doc = load(expect)
    want, got = flatten(want_doc), flatten(load(f'{stem}.yaml'))
    bad = [f'{k}: missing from read-back' for k in want if k not in got]
    bad += [f'{k}: extra in read-back' for k in got if k not in want]
    for key in sorted(set(want) & set(got)):
        for path, w, g in diffs(want[key], got[key], key):
            if not any(re.fullmatch(rx, path) and ok(w, g) for rx, ok in allow):
                bad.append(f'{path}: want {w!r}, got {g!r}')
    n_roam = 0
    if kit.config().get('RADIO') in ROAMING_CC_RADIOS:
        roam_bad, n_roam = roaming_cc(want_doc, f'{stem}.dfu')
        bad += roam_bad
    for line in bad: print(line)
    print(f'check: {len(want)} objects, {n_roam} roaming CC/slot bytes, {len(bad)} unexplained differences')
    return 1 if bad else 0

if __name__ == '__main__':
    if len(sys.argv) != 3: sys.exit(__doc__)
    sys.exit(main(*sys.argv[1:]))
