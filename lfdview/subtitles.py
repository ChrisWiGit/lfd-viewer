"""Film subtitles and the games' bitmap fonts.

X-Wing: the scene code passes each caption to the film player (see XW_SUBTITLES in filmtables);
the texts are read here from the user's FRONTEND.OVL.
TIE Fighter: a timing table in FRONT.OVL (records of 7 words: scene id, text file 0/1, first tick,
end tick, x offset, y, kind; ends with -1) and the lines of TEXT entry 1 of TIETEXT0 / TIETEXT1;
record n uses line n (file 1: n minus the number of file-0 lines). The scene table in FRONT.OVL
names the film of each scene id (LFD names at +0x12, film names at +0x41e, scene ids at +0x77a).
Kinds: 0 and 1 narration, fading through the grey ramp (1 twice as fast); 2 and 3 spoken lines
in colours 13 and 3 (alternating per speaker), shown with the Subtitles option or without speech.
Lines are centred at x = 160 + offset - width / 2 (4 and 5: same colours, not centred).

Subtitle entry of a film: [start, end, text, x, y, colour, mode, spoken, centred];
mode 'xw' / 'tie0' / 'tie1' = fading narration, '' = fixed colour.
"""
import base64
import json
import os
import struct

from .filmtables import XW_SUBTITLES
from .lfd import blob, find_file

_CACHE = {}

# font used for the subtitles: (archive, name)
SUB_FONT = {'xwing': ('XWING', 'font8'), 'tie': ('EMPIRE', 'font8')}


def _cstr(b, off):
    end = b.find(b'\0', off, off + 80)
    if off < 0 or end < 0:
        return None
    s = b[off:end].decode('latin1')
    return s if s and all(32 <= ord(c) < 127 for c in s) else None


def _xwing(res):
    path = find_file([os.path.dirname(os.path.abspath(res.res_dir))], 'FRONTEND.OVL')
    if not path:
        return {}
    b = open(path, 'rb').read()
    out = {}
    for key, rows in XW_SUBTITLES.items():
        lines = []
        for off, start, end, x, y, col in rows:
            text = _cstr(b, off)
            if text is None:  # another version of the game: leave the subtitles out
                return {}
            if col is None:
                lines.append([start, end, text, x, y, 16, 'xw', 0, 1])
            else:
                lines.append([start, end, text, x, y, col, '', 1, 0])
        out[key] = lines
    return out


def _text_entries(b):
    """TEXT resource: u16 count, then count x (u16 length, NUL-separated strings)."""
    cnt = struct.unpack_from('<H', b, 0)[0]
    p, out = 2, []
    for _ in range(cnt):
        ln = struct.unpack_from('<H', b, p)[0]
        out.append([s.decode('latin1') for s in b[p + 2:p + 2 + ln].split(b'\0')])
        p += 2 + ln
    return out


def _tie(res):
    path = find_file([os.path.dirname(os.path.abspath(res.res_dir))], 'FRONT.OVL')
    if not path:
        return {}
    d = open(path, 'rb').read()
    strs = []
    for f in ('TIETEXT0', 'TIETEXT1'):
        b = res.get('TEXT', f, f)
        if not b:
            return {}
        e = _text_entries(b)[1]
        while e and e[-1] == '':
            e.pop()
        strs.append(e)
    n0 = len(strs[0])
    # the timing table: n0 records of text file 0, then file 1
    tab = None
    for p in range(0, len(d) - 14 * (n0 + 1), 2):
        if d[p + 2:p + 4] != b'\0\0' or d[p + 14 * n0 + 2:p + 14 * n0 + 4] != b'\x01\0':
            continue
        if not all(d[p + 14 * r + 2:p + 14 * r + 4] == b'\0\0' for r in range(n0)):
            continue
        recs, r = [], 0
        while p + 14 * r + 14 <= len(d):
            w = struct.unpack_from('<7h', d, p + 14 * r)
            if w[0] == -1:
                break
            recs.append(w)
            r += 1
        if n0 < len(recs) <= n0 + len(strs[1]):
            tab = recs
            break
    if tab is None:
        return {}
    # scene table of the cutscene code
    B = d.find(b'logo.lfd\0') - 0x12
    while B >= 0 and d[B + 0x41e:B + 0x424] != b'logo_f':
        n = d.find(b'logo.lfd\0', B + 0x13)
        B = n - 0x12 if n >= 0 else -1
    if B < 0:
        return {}
    scene, i = {}, 0
    while True:
        sid = struct.unpack_from('<H', d, B + 0x77a + 2 * i)[0]
        if sid == 0:
            break
        lfd = d[B + 0x12 + 14 * i:B + 0x20 + 14 * i].split(b'\0')[0].decode('latin1').upper()[:-4]
        film = d[B + 0x41e + 10 * i:B + 0x428 + 10 * i].split(b'\0')[0].decode('latin1').lower()
        scene.setdefault(sid, (lfd, film))
        i += 1
    out = {}
    for r, (sid, fil, start, end, x, y, kind) in enumerate(tab):
        if sid not in scene or fil not in (0, 1):
            continue
        lines = strs[fil]
        k = r if fil == 0 else r - n0
        if not 0 <= k < len(lines):
            continue
        mode = {0: 'tie0', 1: 'tie1'}.get(kind, '')
        col = {2: 13, 3: 3, 4: 13, 5: 3}.get(kind, 16)
        out.setdefault('%s/%s' % scene[sid], []).append(
            [start, end, lines[k], x, y, col, mode, int(kind >= 2), int(kind < 4)])
    return out


def film_subtitles(res, lfd, name):
    """Subtitle entries of a film (see the module docstring), or None."""
    if res.game not in _CACHE:
        _CACHE[res.game] = {'xwing': _xwing, 'tie': _tie}.get(res.game, lambda r: {})(res)
    return _CACHE[res.game].get('%s/%s' % (lfd, name.lower()))


# FONT: s16 first character, s16 count, s16 bits per glyph row (a multiple of 8), s16 height,
# s16 baseline, s16 0, u8 width per character, then each glyph: height rows of bits/8 bytes
# (most significant bit = leftmost pixel).
def parse_font(b):
    first, count, bits, h, base, _ = struct.unpack_from('<6h', b, 0)
    widths = list(b[12:12 + count])
    size = h * (bits // 8)
    glyphs = b[12 + count:12 + count + count * size]
    if len(glyphs) != count * size:
        return None
    return dict(first=first, count=count, bpr=bits // 8, h=h, base=base, w=widths,
                g=base64.b64encode(glyphs).decode())


def build_fonts(res, out_dir):
    """All FONT resources as extracted/<game>/fonts.js (window.LFD_FONTS), plus which one the
    subtitles use."""
    fonts = {}
    for (t, _), lst in sorted(res.index.items()):
        if t != 'FONT':
            continue
        for lfd, f, off, ln, nm in lst:
            ft = parse_font(blob(f, off, ln))
            if ft:
                fonts['%s/%s' % (lfd, nm)] = ft
    sub = SUB_FONT.get(res.game)
    with open(os.path.join(out_dir, 'fonts.js'), 'w', encoding='utf-8') as fo:
        fo.write('window.LFD_FONTS=' + json.dumps(dict(fonts=fonts, sub='%s/%s' % sub if sub else None),
                                                   separators=(',', ':')) + ';')
    return fonts
