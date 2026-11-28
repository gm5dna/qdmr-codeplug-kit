"""Shared by the kit's scripts: config.env (KEY=VALUE) and the optional local.py. Both are user-owned."""
import os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def config():
    path = os.path.join(ROOT, 'config.env')
    if not os.path.exists(path):
        sys.exit('config.env missing: run /codeplug-setup in Claude Code, or copy config.example.env to config.env')
    pairs = (l.split('=', 1) for l in map(str.strip, open(path)) if '=' in l and not l.startswith('#'))
    return {k.strip(): v.strip() for k, v in pairs}


def local():
    """The user's local.py as a module, or None. Every name in it is optional."""
    if not os.path.exists(os.path.join(ROOT, 'local.py')):
        return None
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    import local
    return local
