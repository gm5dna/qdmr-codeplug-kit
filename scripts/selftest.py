#!/usr/bin/env python3
"""The kit's pure functions: no config, radio or network needed. Exit 0 = all good."""
import math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check, repeater_check as rc

# Maidenhead locators: 4 characters = centre of the square, 6 = centre of the subsquare
assert rc.loc2ll('IO77') == (57.5, -5.0)
la, lo = rc.loc2ll('IO77ul')
assert abs(la - 57.479) < 1e-3 and abs(lo - -4.292) < 1e-3

assert rc.km((57.48, -4.22), (57.48, -4.22)) == 0
assert abs(rc.km((57, -4), (58, -4)) - 110.57) < 0.01

# distance from a north-south route at 4°W: 1° of longitude at 57°N is about 60.6 km
route = [('South', 56.0, -4.0), ('North', 58.0, -4.0)]
off, near = rc.route_offset((57.0, -3.0), route)
assert abs(off - 60.63) < 0.1 and near == 'North', (off, near)
assert rc.route_offset((57.0, -3.0), [])[0] == math.inf

# qdmr renumbers IDs on read-back, so objects compare by name with references resolved to names
want = {'contacts': [{'dmr': {'id': 'c1', 'name': 'TG9', 'number': 9}}],
        'channels': [{'digital': {'id': 'ch1', 'name': 'BI TG9', 'contact': 'c1', 'colorCode': 1}}]}
got = {'contacts': [{'dmr': {'id': 'c7', 'name': 'TG9', 'number': 9}}],
       'channels': [{'digital': {'id': 'ch3', 'name': 'BI TG9', 'contact': 'c7', 'colorCode': 1}}]}
fw, fg = check.flatten(want), check.flatten(got)
assert not [d for k in fw for d in check.diffs(fw[k], fg[k], k)]
got['channels'][0]['digital']['colorCode'] = 3
fg = check.flatten(got)
assert [d for k in fw for d in check.diffs(fw[k], fg[k], k)] == [('channels/BI TG9.colorCode', 1, 3)]

print('selftest: ok')
