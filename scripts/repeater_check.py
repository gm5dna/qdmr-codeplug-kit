#!/usr/bin/env python3
"""Check every repeater and gateway in the codeplug against ETCC and BrandMeister.

usage: repeater_check.py [codeplug.yaml] [--radius KM] [--corridor KM]

Read-only: fetches the ETCC list (api-beta.rsgb.online, UK only) and, for DMR callsigns, the
BrandMeister device and static-talkgroup data, then reports
  FAIL  codeplug disagrees with the source (frequency, CTCSS, colour code, BM static on the other slot)
  WARN  source says not operational / not heard recently / not listed
  INFO  expected gaps (DMR repeaters on other networks; channels not tied to a callsign)
  NEW   operational FM/DMR repeaters and gateways the codeplug lacks, within RADIUS_KM of HOME_LAT/LON
        (config.env) or CORRIDOR_KM of the ROUTE waypoints (local.py, optional): from ETCC, and from
        BrandMeister for DMR repeaters heard in the last 14 days that ETCC doesn't list. Callsigns in
        scripts/repeater_ack.txt (declined or false positives) are counted, not listed.
A repeater is found by its callsign in a channel or zone name ("GB7BI ...", or a zone "GB7BI Inverness"
holding channels "BI ..."); other duplex amateur channels are listed once as INFO, unchecked.
Optional in local.py: ROUTE = [(name, lat, lon), ...] in order, ROUTE_NAME = 'A9', COPY_PREFIX = 'A9 '
(a prefix on travel copies of channels), OTHER_NET = {'GB7XX': 'DMR+', ...} (not on BrandMeister).
Always exits 0 unless the downloads fail; the report is for a human (or the codeplug-maintenance skill).
"""
import json, math, os, re, sys, time, urllib.request, urllib.error
from datetime import datetime, timezone
import yaml
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit

UA = {'User-Agent': 'qdmr-codeplug-check'}
ETCC_URL = 'https://api-beta.rsgb.online/all/systems'
BM = 'https://api.brandmeister.network/v2/device'
STALE_DAYS = 14
SATS = ('ISS', 'SO50', 'SO-50', 'AO123', 'AO-123', 'UNNE', 'AO-91', 'AO91', 'PO-101', 'PO101')  # split-frequency satellites, not repeaters
# set by setup() from config.env and local.py
HOME, HOME_NAME, BM_MASTER = None, 'home', '2341'
ROUTE, ROUTE_NAME, COPY_PREFIX, OTHER_NET = [], 'route', '', {}
ACK = __file__.rsplit('/', 1)[0] + '/repeater_ack.txt'
CALL = re.compile(r'\b((?:GB(?=[37])|GM|M[BM])\d[A-Z]{2,4})\b')   # GB only as GB3/GB7: GB2RS etc. are special-event calls
REPEATER = re.compile(r'(?:GB[37]|MB[67])\d?[A-Z]{2,3}')   # repeater/gateway calls, not personal hotspots
SKIP_TG = {9, 4000, 9990}                   # local, disconnect, parrot: never statics


class Loader(yaml.SafeLoader): pass
Loader.add_multi_constructor('!', lambda l, tag, n: None)


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return json.load(r)


def mhz(v):
    return round(float(str(v).split()[0]), 4)


def amateur(f):
    return 144 <= f <= 146 or 430 <= f <= 440


def loc2ll(l):
    l = l.upper()
    lo = (ord(l[0]) - 65) * 20 - 180 + int(l[2]) * 2
    la = (ord(l[1]) - 65) * 10 - 90 + int(l[3])
    if len(l) >= 6:
        lo += (ord(l[4]) - 65) / 12 + 1 / 24; la += (ord(l[5]) - 65) / 24 + 1 / 48
    else:
        lo += 1; la += .5
    return la, lo


def km(a, b):
    dx = (a[1] - b[1]) * 111.32 * math.cos(math.radians((a[0] + b[0]) / 2))
    return math.hypot(dx, (a[0] - b[0]) * 110.57)


def route_offset(p, route):
    """(km from the route, nearest waypoint) using a local flat projection; (inf, '') with no route."""
    if len(route) < 2:
        return math.inf, ''
    c = math.cos(math.radians(round(sum(la for _, la, _ in route) / len(route))))
    xy = lambda la, lo: (lo * 111.32 * c, la * 110.57)
    px, py = xy(*p); best = (math.inf, '')
    for (n1, a1, b1), (n2, a2, b2) in zip(route, route[1:]):
        (x1, y1), (x2, y2) = xy(a1, b1), xy(a2, b2)
        dx, dy = x2 - x1, y2 - y1
        u = max(0, min(1, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)))
        best = min(best, (math.hypot(px - x1 - u * dx, py - y1 - u * dy), n1 if u < .5 else n2))
    return best


def where(p, radius, corridor):
    d = km(HOME, p)
    if d <= radius:
        return f'{d:.0f} km from {HOME_NAME}'
    off, near = route_offset(p, ROUTE)
    return f'{ROUTE_NAME} near {near}, {off:.0f} km off' if off <= corridor else None


def setup():
    global HOME, HOME_NAME, BM_MASTER, ROUTE, ROUTE_NAME, COPY_PREFIX, OTHER_NET
    cfg, loc = kit.config(), kit.local()
    if not (cfg.get('HOME_LAT') and cfg.get('HOME_LON')):
        sys.exit('config.env: set HOME_LAT and HOME_LON (decimal degrees) for the repeater check')
    HOME, HOME_NAME = (float(cfg['HOME_LAT']), float(cfg['HOME_LON'])), cfg.get('HOME_NAME') or 'home'
    BM_MASTER = cfg.get('BM_MASTER') or BM_MASTER
    ROUTE = list(getattr(loc, 'ROUTE', []))
    ROUTE_NAME = getattr(loc, 'ROUTE_NAME', ROUTE_NAME)
    COPY_PREFIX = getattr(loc, 'COPY_PREFIX', '')
    OTHER_NET = dict(getattr(loc, 'OTHER_NET', {}))
    return float(cfg.get('RADIUS_KM') or 100), float(cfg.get('CORRIDOR_KM') or 20)


def acknowledged():
    try:
        return {l.split()[0].upper() for l in open(ACK) if l.strip() and not l.lstrip().startswith('#')}
    except FileNotFoundError:
        return set()


def inventory(path):
    """{callsign: {'fm': {(rx, tx, ctcss)}, 'dmr': {(rx, tx, cc)}, 'tg': {tg: {slots}}}}"""
    d = yaml.load(open(path), Loader=Loader)
    ch = {}
    for c in d['channels']:
        (kind, v), = c.items(); ch[v['id']] = (kind, v)
    num = {}
    for c in d['contacts']:
        (_, v), = c.items(); num[v['id']] = v.get('number')
    abbrev, zone_of = {}, {}
    for z in d['zones']:
        m = CALL.match(z['name'])
        if m:
            abbrev[m.group(1)[-2:]] = m.group(1)
            for i in z.get('A') or []: zone_of[i] = m.group(1)
    inv, unresolved, unmatched = {}, [], {}
    for i, (kind, v) in ch.items():
        name = v['name'][len(COPY_PREFIX):] if COPY_PREFIX and v['name'].startswith(COPY_PREFIX) else v['name']
        rx, tx = mhz(v['rxFrequency']), mhz(v['txFrequency'])
        if not (amateur(rx) and amateur(tx)) or v.get('rxOnly'):
            continue
        m = CALL.search(name)
        call = m.group(1) if m else zone_of.get(i) or abbrev.get(name.split()[0])
        sat = name.upper().startswith(SATS) or (rx < 300) != (tx < 300)   # satellites cross bands; repeaters don't
        if not call and rx != tx and not sat and not re.fullmatch(r'[A-Z]{2}', name.split()[0]):
            unmatched.setdefault((rx, tx), []).append(v['name'])
        if kind == 'fm':
            if not call or sat:
                continue
            tone = (v.get('txTone') or {}).get('ctcss') if isinstance(v.get('txTone'), dict) else None
            e = inv.setdefault(call, {'fm': set(), 'dmr': set(), 'tg': {}})
            e['fm'].add((rx, tx, float(tone.split()[0]) if tone else None))
        else:
            tok = name.split()[0]
            if not call:
                if re.fullmatch(r'[A-Z]{2}', tok) and rx != tx:
                    unresolved.append((tok, rx, tx, v))
                continue
            add_dmr(inv, call, rx, tx, v, num)
    return inv, unresolved, num, unmatched


def add_dmr(inv, call, rx, tx, v, num):
    e = inv.setdefault(call, {'fm': set(), 'dmr': set(), 'tg': {}})
    e['dmr'].add((rx, tx, v.get('colorCode')))
    tg = num.get(v.get('contact'))
    if tg and tg not in SKIP_TG:
        e['tg'].setdefault(tg, set()).add(v.get('timeSlot'))


def main(argv):
    radius, corridor = setup()
    opts = {argv[i]: argv[i + 1] for i, a in enumerate(argv[:-1]) if a.startswith('--')}
    path = next((a for i, a in enumerate(argv) if not a.startswith('--') and (i == 0 or not argv[i - 1].startswith('--'))),
                os.path.join(kit.ROOT, 'codeplug.yaml'))
    radius, corridor = float(opts.get('--radius', radius)), float(opts.get('--corridor', corridor))
    inv, unresolved, num, unmatched = inventory(path)
    etcc = get(ETCC_URL)['data']
    by_call = {}
    for r in etcc:
        by_call.setdefault(r['repeater'], []).append(r)
    # two-letter DMR prefixes with no zone (e.g. "LL H&I"): resolve by ETCC callsign suffix + output frequency
    for tok, rx, tx, v in unresolved:
        hits = [r['repeater'] for r in etcc if r['repeater'].endswith(tok) and abs(r['tx'] / 1e6 - rx) < 5e-4]
        if hits:
            add_dmr(inv, hits[0], rx, tx, v, num)
        else:
            print(f'WARN  ?{tok}: DMR {rx}/{tx} not matched to any ETCC callsign')

    out = {'FAIL': [], 'WARN': [], 'INFO': [], 'OK': []}
    now = datetime.now(timezone.utc)
    for call in sorted(inv):
        e, rows, bad = inv[call], by_call.get(call, []), 0
        for mode, items in (('FM', e['fm']), ('DMR', e['dmr'])):
            for rx, tx, extra in sorted(items, key=str):
                hit = [r for r in rows if abs(r['tx'] / 1e6 - rx) < 5e-4 and abs(r['rx'] / 1e6 - tx) < 5e-4]
                if not hit:
                    if rows:
                        alt = ', '.join(f"{r['tx'] / 1e6:g}/{r['rx'] / 1e6:g} {r['status']}" for r in rows)
                        out['FAIL'].append(f'{call} {mode} {rx:g}/{tx:g}: ETCC lists only {alt}')
                    else:
                        out['WARN'].append(f'{call} {mode} {rx:g}/{tx:g}: not in ETCC')
                    bad += 1; continue
                r = hit[0]
                if r['status'] != 'OPERATIONAL':
                    out['WARN'].append(f"{call} {mode} {rx:g}: ETCC status {r['status']}"); bad += 1
                if mode == 'FM' and r.get('ctcss') and extra and abs(r['ctcss'] - extra) > 0.05:
                    out['FAIL'].append(f"{call} FM: CTCSS {extra} in codeplug, ETCC {r['ctcss']}"); bad += 1
                if mode == 'DMR':
                    cc = next((int(m.group(1)) for c in r.get('modeCodes') or [] for m in [re.search(r'M:(\d+)', c)] if m), None)
                    if cc is not None and extra is not None and cc != extra:
                        out['FAIL'].append(f'{call} DMR: CC{extra} in codeplug, ETCC CC{cc}'); bad += 1
        if e['dmr']:
            bad += bm_check(call, e, out, now)
        if not bad:
            out['OK'].append(call)

    have, ack, acked, new = set(inv), acknowledged(), set(), []
    for r in etcc:
        codes = r.get('modeCodes') or []
        voice = 'A' in codes or any(c.startswith('M') or c.startswith('DM') for c in codes)
        if r['repeater'] in have or r['status'] != 'OPERATIONAL' or not voice or r.get('band') not in ('2M', '70CM'):
            continue
        try:
            w = where(loc2ll(r['locator']), radius, corridor)
        except (KeyError, ValueError, IndexError, TypeError):
            continue
        if not w:
            continue
        if r['repeater'] in ack:
            acked.add(r['repeater']); continue
        rough = ' (4-char locator: rough)' if len(r['locator']) < 6 else ''
        new.append(f"{r['repeater']} {r['town']}, {w}{rough}: {r['tx'] / 1e6:g}/{r['rx'] / 1e6:g} "
                   f"{'/'.join(codes)} CTCSS {r.get('ctcss') or '-'} ({r['type']}, {r['locator']})")
    etcc_calls = {r['repeater'] for r in etcc}
    bm_devices('')                                    # loads the UK master list
    for base, devs in sorted(_master.items()):
        if not REPEATER.fullmatch(base) or base in have or base in etcc_calls:
            continue
        for d in devs:
            tx, rx = float(d.get('tx') or 0), float(d.get('rx') or 0)
            seen = d.get('last_seen') or '2000-01-01 00:00:00'
            age = (now - datetime.strptime(seen, '%Y-%m-%d %H:%M:%S').replace(tzinfo=timezone.utc)).days
            if not (amateur(tx) and amateur(rx)) or age > STALE_DAYS or not d.get('lat'):
                continue
            w = where((float(d['lat']), float(d['lng'])), radius, corridor)
            if not w:
                continue
            if base in ack:
                acked.add(base); break
            new.append(f"{base} {d.get('city') or ''}, {w}: {tx:g}/{rx:g} CC{d.get('colorcode')} "
                       f"(BrandMeister only, id {d['id']}, heard {seen[:10]})")
            break
    out['NEW'] = new
    if acked:
        out['INFO'].append(f"{len(acked)} acknowledged candidate(s) not listed: {' '.join(sorted(acked))} (scripts/repeater_ack.txt)")
    if unmatched:
        pairs = ', '.join(f'{rx:g}/{tx:g} ({n[0]}{f" +{len(n) - 1}" if len(n) > 1 else ""})'
                          for (rx, tx), n in sorted(unmatched.items()))
        out['INFO'].append(f'{len(unmatched)} duplex frequency pair(s) not tied to a callsign, so not checked: {pairs}')

    route = f' or {corridor:g} km of the {ROUTE_NAME}' if len(ROUTE) > 1 else ''
    print(f'Repeater check {now:%d/%m/%Y %H:%M} UTC — {len(inv)} callsigns in {path}; '
          f'ETCC {len(etcc)} entries; NEW = within {radius:g} km of {HOME_NAME}{route}\n')
    for k in ('FAIL', 'WARN', 'INFO', 'NEW'):
        for line in out.get(k, []):
            print(f'{k:5} {line}')
    print(f"\nOK    {len(out['OK'])}: {' '.join(out['OK'])}")
    print(f"Summary: {len(out['FAIL'])} FAIL, {len(out['WARN'])} WARN, {len(out['INFO'])} INFO, {len(out.get('NEW', []))} NEW")


_master = None


def bm_devices(call):
    """Devices for a callsign: BM_MASTER (UK 2341) by base callsign ('GB7EM-Aberdeen' -> GB7EM), else byCall."""
    global _master
    if _master is None:
        _master = {}
        for d in get(f'{BM}/byMaster/{BM_MASTER}'):
            base = re.split(r'[-\s]', (d.get('callsign') or '').strip())[0].upper()
            _master.setdefault(base, []).append(d)
    if call in _master:
        return _master[call]
    try:
        devs = get(f'{BM}/byCall?callsign={call}')
        time.sleep(0.3)
        return devs if isinstance(devs, list) else [devs] if devs else []
    except (urllib.error.URLError, ValueError):
        return []


def bm_check(call, e, out, now):
    bad = 0
    if call in OTHER_NET:
        out['INFO'].append(f'{call}: not checked on BrandMeister ({OTHER_NET[call]})')
        return bad
    devs = bm_devices(call)
    if not devs:
        out['WARN'].append(f'{call}: not found on BrandMeister'); bad += 1
        return bad
    rx_set = {(rx, tx) for rx, tx, _ in e['dmr']}
    dev = next((d for d in devs if (round(float(d.get('tx') or 0), 4), round(float(d.get('rx') or 0), 4)) in rx_set), devs[0])
    seen = dev.get('last_seen')
    if seen:
        age = (now - datetime.strptime(seen, '%Y-%m-%d %H:%M:%S').replace(tzinfo=timezone.utc)).days
        if age > STALE_DAYS:
            out['WARN'].append(f'{call}: BrandMeister last heard {age} days ago ({seen[:10]})'); bad += 1
    if float(dev.get('tx') or 0) and (round(float(dev.get('tx') or 0), 4), round(float(dev.get('rx') or 0), 4)) not in rx_set:
        out['WARN'].append(f"{call}: BrandMeister has {dev.get('tx')}/{dev.get('rx')}"); bad += 1
    ccs = {cc for _, _, cc in e['dmr']}
    if dev.get('colorcode') is not None and int(dev['colorcode']) not in ccs:
        out['FAIL'].append(f"{call}: BrandMeister CC{dev['colorcode']}, codeplug CC{'/'.join(map(str, sorted(ccs)))}"); bad += 1
    try:
        prof = get(f"{BM}/{dev['id']}/profile")
    except (urllib.error.URLError, ValueError):
        return bad
    time.sleep(0.3)
    for s in prof.get('staticSubscriptions', []):
        tg, slot = int(s['talkgroup']), 'TS%s' % s['slot']
        have = e['tg'].get(tg)
        if have and slot in ('TS1', 'TS2') and slot not in have:
            out['FAIL'].append(f"{call}: TG {tg} is a BM static on {slot}, codeplug has it on {'/'.join(sorted(have))}"); bad += 1
    return bad


if __name__ == '__main__':
    main(sys.argv[1:])
