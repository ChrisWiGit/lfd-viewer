"""Music and MIDI effects (iMUSE resources) and the tables of the AdLib driver."""
import base64
import json
import os
import struct

from .games import GAMES
from .lfd import blob, find_file


# --------------------------------------------------------------------------
# Music and MIDI effects (iMUSE). Each resource is a small header ('ADL ', 'ROL ', 'GMD ' or 'MIDI'
# + u32 size), the iMUSE chunks 'MDhd' / 'MDpg', then a standard MIDI file (MThd). The AdLib
# version carries its instruments as iMUSE SysEx messages; the pages play it through an OPL2
# emulation (opl.js, imuse.js). The General MIDI version is also written as a .mid file.
# --------------------------------------------------------------------------
def midi_effect(res, name):
    """Film cue without a digital recording: its AdLib version, as 'midi:<LFD>/<name>'."""
    t = GAMES[res.game].get('midi_type')
    e = res.index.get((t, name.lower())) if t else None
    return 'midi:%s/%s' % (e[0][0], e[0][4]) if e else None


def music_kind(lfd):
    if lfd.endswith('MUSIC') or lfd.startswith('TIEMUS'):
        return 'music'
    if lfd == 'ADLIB':
        return 'flight'
    return 'effects'


def adlib_tables(dirs, game):
    """Tables of the game's AdLib driver (ADLIB.IMS: iMUSE with its OPL2 backend), which imuse.js
    needs to drive the emulated chip like the game: F-numbers, octave and note of each pitch,
    the volume curve, the step counts of the instrument modulation, the parameter of each
    modulation type with its maximum, and how a parameter maps to a register."""
    cfg = GAMES[game].get('adlib_driver')
    path = cfg and find_file(dirs, cfg[0])
    if not path:
        return None
    b = open(path, 'rb').read()
    out = {}
    for k, (off, n, w) in cfg[1].items():
        d = b[off:off + n * w]
        if len(d) != n * w:
            return None
        out[k] = list(d) if w == 1 else list(struct.unpack('<%dh' % n, d))
    # plausibility: rising F-numbers, a rising volume curve ending at 63
    if out['freq'] != sorted(out['freq']) or out['vol'][-1] != 63 or out['vol'] != sorted(out['vol']):
        return None
    if 'setp' in out:
        out['setp'] = [out['setp'][i:i + 4] for i in range(0, 60, 4)]
    if 'bank' in out:  # TIE Fighter: 167 instruments of 12 bytes (128 GM programs, 39 drums)
        out['bank'] = [out['bank'][i:i + 12] for i in range(0, len(out['bank']), 12)]
    return out


def build_music(res, out_dir, dirs=()):
    t = GAMES[res.game].get('midi_type')
    if not t:
        return []
    out = []
    for (typ, nm), lst in sorted(res.index.items()):
        if typ != t:
            continue
        for lfd, f, off, l, name in lst:
            b = blob(f, off, l)
            if b.find(b'MThd') < 0:
                continue
            e = dict(l=lfd, n=name, k=music_kind(lfd), a=base64.b64encode(b).decode())
            gm = [g for g in res.index.get(('GMID', nm), []) if g[0] == lfd] or res.index.get(('GMID', nm), [])
            if gm:
                gb = blob(*gm[0][1:4])
                p = gb.find(b'MThd')
                if p >= 0:
                    d = os.path.join(out_dir, 'music', lfd)
                    os.makedirs(d, exist_ok=True)
                    with open(os.path.join(d, name + '.mid'), 'wb') as fo:
                        fo.write(gb[p:])
                    e['g'] = '%s/music/%s/%s.mid' % (res.prefix, lfd, name)
            out.append(e)
    out.sort(key=lambda x: (x['k'], x['l'], x['n']))
    drv = adlib_tables(dirs, res.game)
    with open(os.path.join(out_dir, 'music.js'), 'w', encoding='utf-8') as fo:
        fo.write('window.LFD_MUSIC=' + json.dumps(out, separators=(',', ':')) + ';')
        fo.write('window.LFD_ADLIB=' + json.dumps(drv, separators=(',', ':')) + ';')
    return out
