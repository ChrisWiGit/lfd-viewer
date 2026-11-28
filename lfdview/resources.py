"""Access to all resources of a game across all its archives."""
import collections
import os

from .games import GAMES
from .images import parse_pltt
from .lfd import blob, lfd_files, read_lfd


class Resources:
    """Access to all resources across all archives."""

    def __init__(self, res_dir, game='xwing'):
        self.game = game
        self.res_dir = res_dir
        self.prefix = 'extracted/%s' % game  # paths as seen from the HTML pages
        self.files = {}
        # (type, name in lower case) -> [(LFD, path, off, len, original name)]
        self.index = collections.defaultdict(list)
        self.entries = {}
        for f in lfd_files(res_dir):
            ln = os.path.basename(f)[:-4].upper()
            ents = read_lfd(f)
            self.entries[ln] = (f, ents)
            for t, nm, off, l in ents:
                self.index[(t, nm.lower())].append((ln, f, off, l, nm))
        # base palette (colours 0..63) shared by all screens
        p_lfd, p_name = GAMES[game]['palette']
        b = self.get('PLTT', p_name, p_lfd.upper())
        self.std = parse_pltt(b) if b else {}

    def get(self, t, nm, lfd):
        """Resource data by type and name (any case); prefers archive `lfd`."""
        c = self.index.get((t, nm.lower()), [])
        for ln, f, off, l, _ in c:
            if ln == lfd:
                return blob(f, off, l)
        return blob(c[0][1], c[0][2], c[0][3]) if c else None
