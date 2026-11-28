#!/usr/bin/env python3
"""List UK business-radio licences near home that the codeplug lacks (Ofcom's Wireless Telegraphy Register).

usage: wtr_check.py [codeplug.yaml] [--radius KM] [--csv WTR.csv]

Read-only. Streams Ofcom's nightly WTR.csv (about 55 MB) unless --csv gives a local copy, then lists live
licences with analogue voice emissions (F3E/G3E) in the radio's receive bands (136-174 and 400-480 MHz),
within WTR_RADIUS_KM (config.env, default 60) of HOME_LAT/LON, on frequencies no channel already uses.
Digital licences are skipped: the register gives no colour code or talkgroup.
Licences in scripts/wtr_ack.txt ("LICENCE  reason (DD/MM/YYYY)", declined or not of interest) are
counted, not listed. Always exits 0 unless the download fails; the report is for a human.
"""
import csv, io, os, sys, urllib.request
from datetime import datetime
import yaml
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit
import repeater_check as rc

WTR_URL = 'https://static.ofcom.org.uk/static/radiolicensing/html/register/WTR.csv'
ACK = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'wtr_ack.txt')
BANDS = ((136e6, 174e6), (400e6, 480e6))   # AnyTone 878 receive ranges
VOICE = ('F3E', 'G3E')                       # analogue FM/PM voice


def codeplug_freqs(path):
    """Every RX and TX frequency in the codeplug, in Hz."""
    fs = set()
    for c in yaml.load(open(path), Loader=rc.Loader)['channels']:
        (_, v), = c.items()
        fs |= {round(float(str(v[k]).split()[0]) * 1e6) for k in ('rxFrequency', 'txFrequency')}
    return fs


def candidates(lines, home, radius, have):
    """{licence: details} for live analogue licences within radius km of home on frequencies (Hz) not in have."""
    r = csv.reader(lines)
    col = {h.strip(): i for i, h in enumerate(next(r))}
    out = {}
    for x in r:
        try:
            la, lo = float(x[col['Latitude(Deg)']]), float(x[col['Longitude(Deg)']])
            f = int(float(x[col['Frequency (Hz)']]))
        except (ValueError, IndexError):
            continue
        if x[col['Status']] != 'Live' or not any(a <= f <= b for a, b in BANDS):
            continue
        if not any(e in x[col['Emission Code']] for e in VOICE):
            continue
        d = rc.km(home, (la, lo))
        if d > radius or any(abs(f - h) < 1000 for h in have):
            continue
        lic = x[col['Licence Number']]
        e = out.setdefault(lic, {'who': (x[col['Licencee Company']] or x[col['Licencee Surname']]).strip(' -') or '(unnamed)',
                                 'km': d, 'ngr': x[col['NGR']], 'issued': x[col['License Issue Date']][:10],
                                 'product': x[col['Product Description']], 'freqs': set()})
        e['freqs'].add(f / 1e6)
        e['km'] = min(e['km'], d)
    return out


def acknowledged():
    try:
        return {l.split()[0] for l in open(ACK) if l.strip() and not l.lstrip().startswith('#')}
    except FileNotFoundError:
        return set()


def main(argv):
    rc.setup()
    cfg = kit.config()
    opts = {argv[i]: argv[i + 1] for i, a in enumerate(argv[:-1]) if a.startswith('--')}
    path = next((a for i, a in enumerate(argv) if not a.startswith('--') and (i == 0 or not argv[i - 1].startswith('--'))),
                os.path.join(kit.ROOT, 'codeplug.yaml'))
    radius = float(opts.get('--radius', cfg.get('WTR_RADIUS_KM') or 60))
    have = codeplug_freqs(path)
    if '--csv' in opts:
        lines = open(opts['--csv'], newline='', encoding='latin-1')
    else:
        lines = io.TextIOWrapper(urllib.request.urlopen(urllib.request.Request(WTR_URL, headers=rc.UA), timeout=120),
                                 encoding='latin-1', newline='')
    found = candidates(lines, rc.HOME, radius, have)
    ack = acknowledged()
    new = {k: v for k, v in found.items() if k not in ack}
    print(f'WTR check {datetime.now():%d/%m/%Y %H:%M}: analogue licences within {radius:g} km of {rc.HOME_NAME} '
          f'on frequencies not in {path}: {len(found)} ({len(found) - len(new)} acknowledged in scripts/wtr_ack.txt)\n')
    for lic, e in sorted(new.items(), key=lambda kv: kv[1]['km']):
        issued = '/'.join(reversed(e['issued'].split('-')))
        print(f"NEW   {lic:10} {e['who']}, {e['km']:.0f} km ({e['ngr']}), issued {issued}: "
              f"{' '.join(f'{f:.4f}'.rstrip('0').rstrip('.') for f in sorted(e['freqs']))} MHz [{e['product']}]")
    print(f'\nSummary: {len(new)} NEW from {len({e["who"] for e in new.values()})} licensee(s), '
          f'{len(found) - len(new)} acknowledged')


if __name__ == '__main__':
    main(sys.argv[1:])
