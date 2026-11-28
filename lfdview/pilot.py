"""Display names for the pilot page (pilot.html), read from the user's game files.

The pilot file formats themselves (X-Wing .PLT, TIE Fighter .TFR) are described in pilot.html,
which reads and writes the files in the browser. Here only the names the game shows are
collected: ranks, medals, difficulty and Secret Order levels, and the mission names per tour /
battle (from the mission lists, see briefings.py).
X-Wing keeps its names as strings in FRONTEND.OVL (rank table found by 'Flt. Cadet', the
medal case as 28-byte entries from 'A-Wing Flight Badge'); TIE Fighter in TEXT tietext0 block 0
(string id = line index, tietext1 lines follow).
"""
import json
import os

from .briefings import briefings, text_resource
from .lfd import find_file, subdir


def _xwing_names(game_dir):
    path = find_file([game_dir], 'FRONTEND.OVL')
    if not path:
        return {}
    d = open(path, 'rb').read()
    out = {}
    a = d.find(b'Flt. Cadet\0\0\0\0\0\0Flt. Officer')  # 6 x 16-byte rank names
    if a >= 0:
        out['ranks'] = [d[a + 16 * i:a + 16 * i + 16].split(b'\0')[0].decode('cp437') for i in range(6)]
    a = d.find(b'A-Wing Flight Badge\0')  # medal case: 28-byte entries
    if a >= 0:
        case = []
        while True:
            s = d[a:a + 28].split(b'\0')[0]
            if not s or not all(32 <= c < 127 for c in s):
                break
            case.append(s.decode('cp437'))
            a += 28
        out['medal_case'] = case
    return out


def _tie_names(game_dir):
    res = subdir(game_dir, 'RESOURCE') or game_dir
    t0 = text_resource(res, 'TIETEXT0.LFD', 'tietext0')
    if not t0:
        return {}
    t1 = text_resource(res, 'TIETEXT1.LFD', 'tietext1')
    t = [x.decode('cp437') for x in t0[0]] + ([x.decode('cp437') for x in t1[0]] if t1 else [])
    so = ['(none)'] + [t[0xF9 + r] for r in range(1, 7)] + [t[0x108 + r] for r in range(7, 10) if 0x108 + r < len(t)]
    return {'ranks': t[1:7], 'ranks_long': t[196:202], 'difficulty': t[29:32], 'secret_order': so}


def _missions(game_dir, game):
    """Mission titles per tour / battle / historical or combat-chamber group, in game order."""
    groups = {}
    for m in briefings(game_dir, game):
        groups.setdefault(m['group'], []).append(m['title'])
    return [dict(group=g, titles=ts) for g, ts in groups.items()]


def build_pilot_names(game_dir, game, out_dir):
    try:
        names = _xwing_names(game_dir) if game == 'xwing' else _tie_names(game_dir)
        names['missions'] = _missions(game_dir, game)
    except (OSError, ValueError, IndexError) as e:
        print('  pilot names not read: %r' % e)
        names = {}
    with open(os.path.join(out_dir, 'pilot.js'), 'w', encoding='utf-8', newline='\n') as fo:
        fo.write('window.LFD_PILOT=window.LFD_PILOT||{};window.LFD_PILOT[%s]=' % json.dumps(game) +
                 json.dumps(names, separators=(',', ':'), ensure_ascii=False) + ';')
    return names
