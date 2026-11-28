"""Supported games: per-game settings, game detection and extracted/games.js."""
import json
import os

from .filmtables import TIE_CODE_SOUNDS, film_sound_table, tie_film_rate


# Blinking lights in flight (both games): the timer interrupt (PIT divisor 0x1000 = 291.3 Hz) calls
# a routine on 236 of every 291 ticks (an accumulator: -236 per tick, +291 per call); every 18th
# call writes the next of 5 phases of a table (3 palette entries x 6-bit RGB) to the VGA DAC.
# The cycle runs while flying (DS flags set at flight start; X-Wing XWING.EXE int 8 handler at
# file 0x2722, TIE Fighter TIE.EXE at 0x27fc).
CYCLE_HZ = 1193182 / 4096 * 236 / 291 / 18  # phases per second, about 13.1


# Supported games. 'detect' = files whose presence identifies the game,
# 'palette' = base palette (archive, name), 'posters' = still images for the start page.
GAMES = {
    'xwing': dict(
        title='X-Wing', year=1993, supported=True,
        detect=('XWING.EXE', 'FRONTEND.OVL'),
        palette=('XWING', 'standard'),
        film_sounds=film_sound_table,
        sound_pref=('SFX', 'SPEECH', 'BLAST'),
        midi_type='ADLB',  # AdLib versions of music and MIDI effects
        # tables of the AdLib driver (file offset, count, bytes per entry), see adlib_tables()
        adlib_driver=('ADLIB.IMS', dict(freq=(0x53b8, 144, 1), oct=(0x5448, 128, 1), note=(0x54c8, 128, 1),
                                        vol=(0x51c0, 64, 1), steps=(0x5202, 32, 2), maxv=(0x5192, 16, 2),
                                        param=(0x51b0, 16, 1), setp=(0x537c, 60, 1))),
        team_rows=0x1cb,  # FLIGHT.OVL: red, gold, blue ramps for colour id 14, from the shade table
        # blinking lights: palette 244-246 from XWING.EXE 0x266b (see CYCLE_HZ)
        cycle=('XWING.EXE', 0x266b, 244, 5), cycle_hz=CYCLE_HZ,
        posters={'images': ('ASSAULT', 'dsrt-b1'), 'animations': ('XWING', 'ka-boom'),
                 'films': ('SAB2', 'sab2_f', 0.5), 'models': 'XWING'},
    ),
    'tie': dict(
        title='TIE Fighter', year=1994, supported=True,
        detect=('TIE.EXE', 'TIECD.EXE', 'TIE95.EXE'),
        palette=('EMPIRE', 'standard'),
        film_sounds=lambda lfd, name: {},  # TIE films carry their sounds as VOIC chunks
        film_code_sounds=TIE_CODE_SOUNDS, film_rate=tie_film_rate,
        sound_pref=('TIESFX', 'TIESPCH', 'TIESPCH2', 'SFXBLAST'),
        midi_type='GMID',  # one General MIDI version; the AdLib driver maps it to its own bank
        # FM2.MDR (the AdLib driver of the iMUSE engine IMUSE.ENG): tables and instrument bank
        adlib_driver=('FM2.MDR', dict(vol=(0xd76, 64, 2), freq=(0x198c, 192, 2), oct=(0x190c, 128, 1),
                                      note=(0x1b0c, 128, 1), bank=(0xdf6, 167 * 12, 1),
                                      percmap=(0x15ca, 128, 1), percpitch=(0x164a, 128, 2))),
        team_rows=0x304,
        # blinking lights: palette 248-250 from TIE.EXE 0x2745 (see CYCLE_HZ)
        cycle=('TIE.EXE', 0x2745, 248, 5), cycle_hz=250 / 18,  # TIE: every 18th call of its 250 Hz clock
        posters={'images': ('BRIDGE', 'tbridg14'), 'animations': ('SECRET3', 'penyou'),
                 'films': ('EMPEROR', 'emp1_f', 0.6), 'models': 'TIEFTR'},
    ),
}


def detect_game(game_dir, res_dir):
    names = set()
    for d in {game_dir, res_dir, os.path.dirname(os.path.abspath(res_dir))}:
        try:
            names |= {n.upper() for n in os.listdir(d)}
        except OSError:
            pass
    for gid, g in GAMES.items():
        if any(n in names for n in g['detect']):
            return gid
    return None


def write_games_js(data_root, game, info, keep=()):
    """Adds/updates one game in extracted/games.js (keeps the other games).
    Keys in `keep` keep their previous value (e.g. film counts after a --no-films run)."""
    path = os.path.join(data_root, 'games.js')
    games = {}
    if os.path.exists(path):
        try:
            s = open(path, encoding='utf-8').read()
            games = json.loads(s[s.index('=') + 1:].rstrip().rstrip(';'))
        except (ValueError, OSError):
            games = {}
    old = games.get(game, {})
    for k in keep:
        if k in old:
            info[k] = old[k]
    if 'films' in keep and 'posters' in old and 'films' in old['posters']:
        info['posters']['films'] = old['posters']['films']
    games[game] = info
    with open(path, 'w', encoding='utf-8') as fo:
        fo.write('window.LFD_GAMES=' + json.dumps(games, separators=(',', ':')) + ';')
