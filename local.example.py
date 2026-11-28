"""Your own additions to the kit's scripts. Copy to local.py; every name here is optional.

local.py is yours: commit it in your own repo; the kit never ships one, so `git pull kit main` never conflicts.
"""

# Repeater check: a route you travel, as waypoints in order (name, lat, lon). Repeaters within
# CORRIDOR_KM (config.env) of it are offered as NEW as well as those near home.
ROUTE = []                # e.g. [('Perth', 56.40, -3.45), ('Pitlochry', 56.70, -3.73), ('Aviemore', 57.19, -3.83)]
ROUTE_NAME = 'route'      # shown in the report, e.g. 'A9'
COPY_PREFIX = ''          # prefix of travel copies of channels (e.g. 'A9 '), so they map to the original repeater

# Repeater check: DMR repeaters you know are not on BrandMeister (shown as INFO, not WARN)
OTHER_NET = {}            # e.g. {'GB7XX': 'DMR+'}

# Read-back check: values qdmr changes on the way back from your radio, each pinned to its exact values.
# (path regex, test(want, got)); the path is printed by a failing `make check` or `make lint`.
ALLOW = [
    # (r'settings\.audio\.squelch', lambda w, g: (w, g) == (6, 5)),   # 878: qdmr decodes squelch on another scale
]


def rules(d, err, warn):
    """Extra lint rules. d = the codeplug as loaded YAML (tags dropped); append messages to err or warn."""
    # Example: UK FM repeaters are 12.5 kHz, so a duplex 2m/70cm FM channel set Wide is a mistake.
    # for c in d['channels']:
    #     (kind, v), = c.items()
    #     if kind == 'fm' and v['rxFrequency'] != v['txFrequency'] and v.get('bandwidth') == 'Wide':
    #         err.append(f"{v['name']}: FM repeater set Wide")
