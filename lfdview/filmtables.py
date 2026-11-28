"""Per-film tables worked out from the scene code: sound cues, film speed and background music."""

# Sound in X-Wing films: a film's CUST channel sends numbers (command 10). What a number
# triggers is defined in the code of FRONTEND.OVL: each scene has a callback that maps the
# number to an effect (a row of the effect table) or a speech recording loaded beforehand.
# The tables below are derived from it; they contain names only.
# Effects without a digital version (MIDI only, for AdLib/MT-32/GM) are played as music
# effects where one exists (see films.build_film), otherwise they stay silent.
_CB = {
    'bat1': {1: 'tieappr2a', 2: 'tieappr2'},
    'bat2': {1: 'tieappr2', 2: 'trpedo2', 3: 'explo2', 4: 'explofar', 5: 'flyby1'},
    'bat3': {1: 'flyshots', 2: 'explofar'},
    'bat4': {1: 'trpedo2', 2: 'explofar', 3: 'tieappr1', 4: 'flyby6'},
    'xlogo': {1: 'flyby2', 2: 'flyby5'},
    'assault': {1: 'rbotwalk', 2: 'flyby6a', 3: 'gunblast', 4: 'explo1', 5: 'planet', 6: 'flyby6'},
    'tarkin': {1: 'station'},
    'dfire': {1: 'beep5', 2: 'beep6', 4: 'explobig', 5: 'alarm', 6: 'starfir1', 7: 'starfir2',
              8: 'starfir3', 10: 'vadrgrat', 11: 'complete', 12: 'pleased', 13: 'tarkin2', 14: 'tarkin1'},
    'dsdone': {1: 'tieappr1'},
    'dsland': {1: 'shuttle3'},
    'dsboom': {1: 'flyby1', 2: 'explobig'},
    'yavin12': {1: 'flyby5'},
    'yavin3': {1: 'flyby1'},
    'sab1': {1: 'shuttle2', 2: 'shuttle4', 3: 'explobig'},
    'sab2': {1: 'ramp', 2: 'beep4', 10: 'thatit', 11: 'crate', 12: 'allright', 13: 'liftoff'},
    'plans': {1: 'message', 2: 'breath', 10: 'antilles', 11: 'princess', 12: 'havunow'},
    'outpost': {1: 'message', 2: 'shuttle3', 3: 'shuttle1', 4: 'wejust', 5: 'sounlik1',
                6: 'thasrite', 7: 'looklike', 8: 'relayit'},
    'land': {1: 'landing', 2: 'rbotwalk'},
    'funeral': {1: 'explo1'},
    'rescue': {1: 'hoverhum', 2: 'explo1', 3: 'tractor'},
    'hanger2': {1: 'crane1', 2: 'torch', 3: 'r2whistl'},
    'hanger3': {1: 'flyby8', 2: 'flyby2', 3: 'flyby8'},
    'bridge1': {1: 'sir', 2: 'ourties', 3: 'exellent', 4: 'theatak', 5: 'moveour', 6: 'oncesir'},
    'bridge2': {2: 'ackbar1', 3: 'ackbar2', 4: 'ackbar3'},
    'intro1': {2: 'tieappr4'},
    'intro2': {2: 'tieappr1', 3: 'flyshots', 4: 'explo1', 5: 'explobig'},
    'logo': {1: 'ping1'},
    'medical': {1: 'beep4', 2: 'beep5', 3: 'beep6', 4: 'droid', 5: 'droid4'},
    'fleets': {1: 'shuttle3'},
    'torture': {2: 'hum1', 3: 'paintool', 4: 'location'},
    'awards': {1: 'congrats'},
    'totrain_shuttle': {1: 'shuttle1', 2: 'shuttle2', 3: 'shuttle3', 4: 'shuttle4', 5: 'shuttle5'},
    'totrain_fighter': {1: 'flyby8', 2: 'flyby2'},
}
_CB_BY_LFD = {
    'BATTLE1': 'bat1', 'BATTLE1B': 'bat1', 'BATTLE2': 'bat2', 'BATTLE3': 'bat3', 'BATTLE4': 'bat4',
    'XLOGO': 'xlogo', 'ASSAULT': 'assault', 'TARKIN': 'tarkin', 'DFIRE': 'dfire', 'DSDONE': 'dsdone',
    'DSLAND': 'dsland', 'DSBOOM': 'dsboom', 'YAVIN1': 'yavin12', 'YAVIN2': 'yavin12', 'YAVIN3': 'yavin3',
    'SAB1': 'sab1', 'SAB2': 'sab2', 'PLANS': 'plans', 'OUTPOST': 'outpost', 'LAND': 'land',
    'FUNERAL': 'funeral', 'RESCUE': 'rescue', 'HANGER2': 'hanger2', 'HANGER3': 'hanger3',
    'BRIDGE1': 'bridge1', 'BRIDGE2': 'bridge2', 'LOGO': 'logo', 'MEDICAL': 'medical',
    'FLEETS': 'fleets', 'TORTURE': 'torture', 'AWARDS': 'awards',
}


def film_sound_table(lfd, name):
    if lfd == 'INTRO':
        return _CB['intro1' if name.startswith('intro1') else 'intro2']
    if lfd == 'TOTRAIN':
        shuttle = name in ('csret_f', 'tsret_f') or name.startswith(('tcfilm', 'ttfilm', 'exit', 'hyper'))
        return _CB['totrain_shuttle' if shuttle else 'totrain_fighter']
    return _CB.get(_CB_BY_LFD.get(lfd), {})


# TIE Fighter film speed: the frame wait counts a 250 Hz game clock (TIE.EXE sets the iMUSE
# client period to 4000 us); the speech-heavy story scenes run at 24 counts per tick, all others
# at 20 (FRONT.OVL speed(2) / speed(3)). The logo film speeds up for its fly-by.
_TIE_SLOW = {('BRIDGE', 'brdg1'), ('BRIDGE', 'scene3b'), ('EMPEROR', 'emp1'), ('EMPEROR', 'scene7'),
             ('EMPEROR', 'scene7b'), ('EMPEROR', 'seca'), ('EMPEROR', 'secb'), ('EMPEROR', 'secc'),
             ('SCENE1', 'scene1'), ('SCENE10', 'scene10a'), ('SCENE10', 'scene10b'), ('SCENE10', 'secd'),
             ('SCENE2', 'scene2'), ('SCENE3', 'scene3'), ('SCENE4', 'scene4a'), ('SCENE4', 'scene4b'),
             ('SCENE6', 'scene6'), ('SCENE8', 'battle8a'), ('SCENE8', 'battle8b'), ('SCENE8', 'battle8c'),
             ('SCENE8', 'battle8d'), ('SCENE9', 'scene9'), ('SCENE9', 'scene9b')}


def tie_film_rate(lfd, name):
    base = name[:-2] if name[-2:] in ('_f', '_s', '_l') else name
    if (lfd, name) == ('TIELOGO', 'logo'):
        return 250 / 20, [[52, 250 / 8], [200, 250 / 20]]
    return (250 / 24 if (lfd, base) in _TIE_SLOW else 250 / 20), None


# sounds the TIE Fighter scene code adds to a film: (tick, VOIC name, events)
TIE_CODE_SOUNDS = {
    ('TIELOGO', 'logo'): [(t, 'cannon-1', [[t, 'v', 64]]) for t in (66, 74, 84, 92, 97, 104, 111, 119, 127, 133)],
    ('REGISTER', 'register'): [(18, 'reg1', None)],  # first registration only
}


# Background music of the X-Wing cutscenes, from the scene code in FRONTEND.OVL. Each scene starts
# a piece of music (if it is not already playing from the scene before), usually scanned to a
# beat, sets iMUSE jump hooks at given film frames (so the music turns at the right moment) and
# fades the volume, mostly to make room for speech. Key: film name without _f/_s/_l.
# (piece, beat, tick, [(frame, jump hook)], [(frame, volume 0..128, fade time in 1/60 s)])
# Where the game decides by its story state, the usual case is used: RESCUE plays "rescue"
# (the pilot was captured; otherwise "torture" from beat 23); HANGER2/3 start their piece fresh
# instead of joining the music of the scene before.
_FM = {
    'bat1': ('BL1MUSIC/trofight', 1, 0), 'bat1b': ('BL1MUSIC/trofight', 1, 0),
    'tenda': ('BL1MUSIC/trofight', 1, 0), 'tendx': ('BL1MUSIC/trofight', 1, 0), 'tendy': ('BL1MUSIC/trofight', 1, 0),
    'bat2': ('BL1MUSIC/trofight', 19, 0), 'bat3': ('BL1MUSIC/trofight', 32, 0, [(0, 1)]),
    'bat4': ('BL4MUSIC/runs2', 1, 0), 'xlogo': ('BL4MUSIC/runs2', 1, 0, [(1, 1)]),
    'crdts': ('CDMUSIC/medley', 1, 0, [], [(0, 0, 0), (0, 96, 240), (1170, 0, 120)]),
    'uniform': ('UNMUSIC/uniform', 1, 0),
    'ass1': ('INMUSIC/inattack', 128, 400, [(30, 2), (80, 3)]), 'ass2': ('INMUSIC/inattack', 176, 400, [(30, 4)]),
    'ass3': ('ASMUSIC/darth', 1, 0),
    'dsdn4b': ('DDMUSIC/empire', 97, 0, [], [(5, 94, 120), (40, 128, 120)]),
    'dfire1': ('DDMUSIC/empire', 1, 0, [(0, 4), (50, 5)]), 'dfire2': ('DDMUSIC/empire', 52, 0, [(50, 7)]),
    'dfire3': ('DDMUSIC/empire', 117, 0), 'dfire4': ('DDMUSIC/empire', 133, 0),
    'dfire5': ('DDMUSIC/empire', 139, 0, [(1, 9), (25, 8)]),
    'dsdn4a': ('DDMUSIC/empire', 77, 0, [], [(10, 94, 120), (100, 128, 120)]),
    'dsdn4c': ('DDMUSIC/empire', 107, 0, [], [(10, 84, 120), (20, 128, 120)]),
    'prison': ('DDMUSIC/empire', 139, 0, [(7, 9), (35, 8)]),
    'dsbay': ('DDMUSIC/empire', 27, 0), 'dsdone': ('DDMUSIC/empire', 1, 0, [(0, 1)]), 'dsland': ('DDMUSIC/empire', 61, 0),
    'dsboom': ('YVMUSIC/victory', 1, 0), 'yavin1': ('YVMUSIC/victory', 32, 0), 'yavin2': ('YVMUSIC/victory', 50, 0),
    'yavin3': ('YVMUSIC/victory', 78, 0),
    'sab1': ('SB1MUSIC/sabotage', 1, 0), 'sab3': ('SB1MUSIC/sabotage', 96, 0, [(5, 2)]),
    'sab2': ('SB1MUSIC/sabotage', 42, 0, [(95, 1)]),
    'plans1': ('PNMUSIC/plans', 1, 0), 'plans2': ('PNMUSIC/plans', 22, 0, [], [(1, 84, 120), (45, 128, 120)]),
    'plans4': ('PNMUSIC/plans', 54, 0, [], [(30, 84, 120), (60, 128, 120)]),
    'brdg1': ('INMUSIC/inattack', 86, 0, [], [(1, 74, 60), (140, 128, 60)]),
    'brdg2': ('HR1MUSIC/hangar', 48, 0, [], [(5, 74, 120), (60, 128, 120)]),
    'intro1': ('INMUSIC/inattack', 1, 0, [], [(235, 74, 240), (275, 128, 120)]),
    'intro2': ('INMUSIC/inattack', 131, 0, [(63, 2), (110, 3), (155, 4)], [(80, 110, 180), (260, 128, 60)]),
    'logo': ('LGMUSIC/logo', 1, 0), 'medic': ('RSMUSIC/rescue', 99, 0),
    'totour': ('PNMUSIC/plans', 29, 0), 'reb': ('RSMUSIC/rescue', 71, 0), 'empf': ('RSMUSIC/torture', 69, 0),
    'plans3': ('PNMUSIC/plans', 36, 0),
    'trfilm': ('RSMUSIC/torture', 87, 0, [], [(70, 84, 120), (111, 128, 120)]),
    'award1': ('LDMUSIC/recruits', 1, 0), 'award2': ('LDMUSIC/recruits', 1, 0), 'award3': ('LDMUSIC/recruits', 1, 0),
    'medal1': ('YVMUSIC/victory', 97, 0), 'medal2': ('YVMUSIC/victory', 116, 0), 'medal3': ('YVMUSIC/victory', 129, 0),
    'out1': ('OPMUSIC/sendplan', 1, 0), 'out2a': ('OPMUSIC/sendplan', 21, 0), 'out2b': ('OPMUSIC/sendplan', 38, 0),
    'out3': ('OPMUSIC/sendplan', 50, 0), 'out4': ('OPMUSIC/sendplan', 77, 0, [], [(12, 50, 60), (110, 128, 60)]),
    'out5': ('OPMUSIC/sendplan', 98, 0, [], [(30, 64, 60), (112, 128, 60)]),
    'fun1': ('RSMUSIC/death', 19, 0), 'fun2': ('RSMUSIC/death', 35, 0),
    'hang1': ('HR1MUSIC/hangar', 1, 0, [(0, 4)]),
    'intro5': ('HR1MUSIC/hangar', 96, 400),
    'resci': ('RSMUSIC/rescue', 19, 0), 'rescr': ('RSMUSIC/rescue', 19, 0),
}
for _n in ('landa', 'landx', 'landy', 'nebla', 'neblx', 'nebly', 'reta', 'retx', 'rety'):
    _FM[_n] = ('LDMUSIC/swirls', 1, 0)
for _n in ('hang2a', 'hang2x', 'hang2y', 'neb2a', 'neb2x', 'neb2y'):
    _FM[_n] = ('HR2MUSIC/launch', 70, 240)
for _n in ('nrepa', 'nrepx', 'nrepy', 'repa', 'repx', 'repy'):
    _FM[_n] = ('LDMUSIC/swirls', 24, 240)
for _n in ('hang3a', 'hang3x', 'hang3y'):
    _FM[_n] = ('HR2MUSIC/launch', 32, 400)
for _n in ('exit', 'hyper', 'ttfilm', 'tcfilm'):
    _FM[_n] = ('MMMUSIC/halmarch', 32, 0, [(0, 1)])
for _n in ('tawing', 'txwing', 'tywing', 'cawing', 'cxwing', 'cywing'):
    _FM[_n] = ('HR2MUSIC/launch', 30, 0, [(0, 1)])
for _n in ('tsret', 'csret'):
    _FM[_n] = ('PNMUSIC/plans', 1, 0, [], [], 10)  # started at frame 10


# Background music of the TIE Fighter cutscenes, from the music module and scene table in
# FRONT.OVL: (piece, track, measure, beat, tick, [[frame, jump hook]]). Many scenes continue the
# music of the scene before (catching up with a scan); played on its own, a film starts at that
# scan target. Crossfades from the piece of the scene before are not reproduced.
_TIE_FM = {
    ('AWARDS', 'award1'): ('TIEMUSIC/ceremony', 0, 1, 1, 0, [[0, 1]]),
    ('AWARDS', 'award2'): ('TIEMUSIC/ceremony', 0, 1, 1, 0, [[0, 1]]),
    ('AWARDS', 'award3'): ('TIEMUSIC/ceremony', 0, 1, 1, 0, [[0, 1]]),
    ('AWARDS', 'award4'): ('TIEMUSIC/ceremony', 0, 1, 1, 0, [[0, 1]]),
    ('AWARDS', 'award5'): ('TIEMUSIC/ceremony', 0, 1, 1, 0, [[0, 1]]),
    ('AWARDS', 'award6'): ('TIEMUSIC/ceremony', 0, 1, 1, 0, [[0, 1]]),
    ('AWARDS', 'award7'): ('TIEMUSIC/ceremony', 0, 1, 1, 0, [[0, 1]]),
    ('AWARDS', 'awards'): ('TIEMUSIC/ceremony', 0, 1, 1, 0, []),
    ('AWARDS1', 'award10'): ('TIEMUSIC/ceremony', 0, 1, 1, 0, []),
    ('AWARDS1', 'award8'): ('TIEMUSIC/ceremony', 0, 1, 1, 0, []),
    ('AWARDS1', 'award9'): ('TIEMUSIC/ceremony', 0, 1, 1, 0, []),
    ('BRIDGE', 'brdg1_f'): ('TIEMUSIC/battle', 0, 1, 1, 0, [[129, 1]]),
    ('CAPTURE', 'cap_f'): ('TIEMUSIC/starlog', 0, 1, 1, 0, []),
    ('CITY', 'city1_f'): ('TIEMUSIC/tocity', 0, 11, 1, 0, []),
    ('CITY', 'sec_f'): ('TIEMUSIC/emperor', 0, 1, 1, 0, []),
    ('EMPEROR', 'emp1_f'): ('TIEMUSIC/tocity', 0, 19, 1, 0, []),
    ('EMPEROR', 'scene7_f'): (None, 0, 1, 1, 0, []),
    ('EMPEROR', 'seca_f'): ('TIEMUSIC/emperor', 0, 1, 1, 0, []),
    ('EMPEROR', 'secb_f'): ('TIEMUSIC/emperor', 0, 1, 1, 0, []),
    ('EMPEROR', 'secc_f'): ('TIEMUSIC/emperor', 0, 1, 1, 0, []),
    ('FUNERAL', 'fun_f'): ('TIEMUSIC/funeral', 0, 1, 1, 0, []),
    ('LOGO', 'logo_f'): ('TIEMUSIC/drone', 0, 1, 1, 0, []),
    ('MEDICAL', 'medic_f'): ('TIEMUSIC/medical', 0, 1, 1, 0, []),
    ('PLATFORM', 'chase_f'): ('TIEMUSIC/battle', 1, 15, 1, 0, [[0, 2]]),
    ('PLATFORM', 'plat_f'): ('TIEMUSIC/battle', 1, 2, 1, 0, [[0, 1]]),
    ('SCENE1', 'scene1_f'): ('TIEMUSIC/harkspy', 0, 1, 1, 0, []),
    ('SCENE10', 'scene10a'): ('TIEMUS2/2emperor', 0, 1, 1, 0, []),
    ('SCENE10', 'scene10b'): ('TIEMUS2/2emperor', 0, 1, 1, 0, []),
    ('SCENE10', 'secd_f'): ('TIEMUSIC/emperor', 0, 1, 1, 0, []),
    ('SCENE2', 'landsd'): ('TIEMUSIC/medical', 0, 1, 1, 0, []),
    ('SCENE2', 'scene2_f'): ('TIEMUSIC/harktalk', 0, 1, 1, 0, []),
    ('SCENE3', 'scene3_f'): ('TIEMUSIC/thrawny', 0, 1, 1, 0, []),
    ('SCENE4', 'scene4a'): ('TIEMUSIC/tieshow', 0, 1, 1, 0, []),
    ('SCENE4', 'scene4b'): ('TIEMUSIC/tieshow', 0, 1, 1, 0, []),
    ('SCENE5', 'scene5_f'): ('TIEMUSIC/harkkill', 0, 1, 1, 0, []),
    ('SCENE6', 'scene6_f'): ('TIEMUSIC/bweapon', 0, 1, 1, 0, []),
    ('SCENE8', 'battle8a'): ('TIEMUS2/2battle', 0, 1, 1, 0, []),
    ('SCENE8', 'battle8b'): ('TIEMUS2/2battle', 0, 1, 1, 0, [[0, 1]]),
    ('SCENE8', 'battle8c'): ('TIEMUS2/2battle', 0, 1, 1, 0, []),
    ('SCENE8', 'battle8d'): ('TIEMUS2/2battle', 0, 31, 1, 0, [[344, 2]]),
    ('SCENE9', 'scene9_f'): ('TIEMUS2/2thrawny', 0, 1, 1, 0, [[119, 1]]),
    ('SCENE9', 'scene9b'): ('TIEMUS2/2thrawny', 0, 19, 1, 0, [[205, 2]]),
    ('SECARM', 'secarm_f'): ('TIEMUSIC/medals', 0, 1, 1, 0, []),
    ('SECRET', 'hall1_f'): ('TIEMUSIC/medals', 0, 1, 1, 0, [[0, 2]]),
    ('SECRET', 'hall2_f'): ('TIEMUSIC/medals', 0, 1, 1, 0, [[0, 2]]),
    ('SECRET', 'hall3_f'): ('TIEMUSIC/medals', 0, 1, 1, 0, [[0, 2]]),
    ('SECRET1', 'sec1_f'): ('TIEMUSIC/medals', 0, 1, 1, 0, []),
    ('SECRET2', 'sec2_f'): ('TIEMUSIC/medals', 0, 1, 1, 0, []),
    ('SECRET3', 'sec3_f'): ('TIEMUSIC/medals', 0, 1, 1, 0, []),
    ('SECRET3', 'sec4_f'): ('TIEMUSIC/medals', 0, 1, 1, 0, []),
    ('SECRET4', 'sec5_f'): ('TIEMUSIC/medals', 0, 1, 1, 0, []),
    ('SECRET4', 'sec6_f'): ('TIEMUSIC/medals', 0, 1, 1, 0, []),
    ('SECRET4', 'sec7_f'): ('TIEMUSIC/medals', 0, 1, 1, 0, []),
    ('SHIP1', 'lnchftr'): ('TIEMUSIC/launch', 0, 1, 1, 0, []),
    ('SHIP2', 'lnchint'): ('TIEMUSIC/launch', 0, 1, 1, 0, []),
    ('SHIP3', 'lnchbmb'): ('TIEMUSIC/launch', 0, 1, 1, 0, []),
    ('SHIP4', 'lnchadv'): ('TIEMUSIC/launch', 0, 1, 1, 0, []),
    ('SHIP5', 'lnchstr'): ('TIEMUSIC/launch', 0, 1, 1, 0, []),
    ('SHIP6', 'lnchdlx'): ('TIEMUSIC/launch', 0, 1, 1, 0, []),
    ('SHIP7', 'lnchmsl'): ('TIEMUSIC/launch', 0, 1, 1, 0, []),
    ('STARDEST', 'stard_f'): ('TIEMUSIC/tocity', 0, 1, 1, 0, []),
    ('SWARM', 'swarm_f'): ('TIEMUSIC/tocity', 0, 34, 1, 0, [[0, 1]]),
    ('TIELOGO', 'logo'): ('TIEMUSIC/battle', 1, 33, 1, 0, [[0, 3], [60, 3]]),
    ('TOCOMBAT', 'tocmbt_f'): ('TIEMUSIC/fightpod', 0, 1, 1, 0, []),
    ('TOTRAIN', 'totrn_f'): ('TIEMUSIC/trainpod', 0, 1, 1, 0, []),
}


def film_music(res, lfd, name):
    """Background music of a film: dict(p='midi:<LFD>/<name>', beat, tick (, track, measure),
    at (start frame), hooks=[[frame, value]], fades=[[frame, volume, time]]) or None."""
    if res.game == 'tie':
        e = _TIE_FM.get((lfd, name))
        if not e or not e[0]:  # no piece known for this scene
            return None
        arch, piece = e[0].split('/')
        if not any(x[0] == arch for x in res.index.get(('GMID', piece), [])):
            return None
        return dict(p='midi:%s/%s' % (arch, piece), track=e[1], measure=e[2], beat=e[3], tick=e[4],
                    at=0, hooks=[list(h) for h in e[5]], fades=[])
    if res.game != 'xwing':
        return None
    base = name.rsplit('_', 1)[0] if name[-2:] in ('_f', '_s', '_l') else name
    e = _FM.get(base)
    if not e:
        return None
    arch, piece = e[0].split('/')
    if not any(x[0] == arch for x in res.index.get(('ADLB', piece), [])):
        return None
    hooks = e[3] if len(e) > 3 else []
    fades = e[4] if len(e) > 4 else []
    at = e[5] if len(e) > 5 else 0
    return dict(p='midi:%s/%s' % (arch, piece), beat=e[1], tick=e[2], at=at,
                hooks=[list(h) for h in hooks], fades=[list(f) for f in fades])
# X-Wing film subtitles: the scene code in FRONTEND.OVL passes each caption to AddCaption
# (0x148b:0x104, file 0x10894) before the film starts: text (60-byte strings in the scene data),
# first and last film tick, x, y, colour. Colour None = narration: centred, fading in and out
# through the grey ramp 16..47 (always shown); other colours = spoken lines at a fixed place, shown
# when the option "Spoken Text Shown" is on or there is no speech. Where the text depends on the
# story (Red Leader after training, hang3x, exit, hyper) the first variant is used.
# Only positions are stored here; extract.py reads the texts from the user's FRONTEND.OVL.
# (file offset of the text, start tick, end tick, x, y, colour)
XW_SUBTITLES = {
    'ASSAULT/ass1_f': [(381748, 4, 60, 90, 180, None), (381794, 4, 60, 90, 190, None)],
    'ASSAULT/ass2_f': [(381840, 4, 60, 50, 176, 47)],
    'ASSAULT/ass2_l': [(381840, 4, 60, 50, 176, 47)],
    'ASSAULT/ass3_f': [(381886, 36, 80, 130, 176, 14)],
    'AWARDS/award1_f': [(537094, 4, 50, 20, 8, 14)],
    'AWARDS/award1_s': [(537094, 4, 50, 20, 8, 14)],
    'BATTLE1B/bat1b_f': [(203446, 10, 50, 80, 176, 14), (203486, 10, 50, 80, 186, 14)],
    'BATTLE1B/tenda_f': [(203526, 10, 50, 80, 176, 14), (203566, 10, 50, 80, 186, 14)],
    'BATTLE1B/tendx_f': [(203526, 10, 50, 80, 176, 14), (203566, 10, 50, 80, 186, 14)],
    'BATTLE1B/tendy_f': [(203526, 10, 50, 80, 176, 14), (203566, 10, 50, 80, 186, 14)],
    'BATTLE2/bat2_f': [(203850, 26, 36, 80, 120, 14), (203870, 43, 53, 160, 120, 14)],
    'BATTLE3/bat3_f': [(203978, 4, 13, 100, 120, 14), (204002, 14, 24, 30, 40, 51), (204026, 25, 39, 180, 140, 14)],
    'BRIDGE1/brdg1_f': [(460456, 2, 58, 12, 5, 14), (460516, 2, 58, 12, 15, 14), (460576, 59, 81, 140, 25, 51), (460636, 81, 135, 110, 20, 51), (460696, 81, 135, 110, 30, 51), (460756, 136, 151, 30, 5, 14)],
    'BRIDGE1/brdg1_s': [(460456, 2, 58, 12, 5, 14), (460516, 2, 58, 12, 15, 14), (460576, 59, 81, 140, 25, 51), (460636, 81, 135, 110, 20, 51), (460696, 81, 135, 110, 30, 51), (460756, 136, 151, 30, 5, 14)],
    'BRIDGE2/brdg2_f': [(460968, 2, 100, 12, 5, 14), (461028, 2, 100, 12, 15, 14)],
    'BRIDGE2/brdg2_s': [(460968, 2, 100, 12, 5, 14), (461028, 2, 100, 12, 15, 14)],
    'DFIRE/dfire1_f': [(401502, 4, 79, 40, 180, None)],
    'DFIRE/dfire1_s': [(401502, 4, 79, 40, 180, None)],
    'DFIRE/dfire2_f': [(401562, 46, 66, 100, 50, 14)],
    'DFIRE/dfire2_s': [(401562, 46, 66, 100, 50, 14)],
    'DFIRE/dsdn4a_f': [(401622, 4, 70, 5, 165, 50), (401682, 4, 70, 5, 175, 50), (401742, 71, 120, 10, 170, 14), (401802, 71, 120, 10, 180, 14)],
    'DFIRE/dsdn4a_s': [(401622, 4, 70, 5, 165, 50), (401682, 4, 70, 5, 175, 50), (401742, 71, 120, 10, 170, 14), (401802, 71, 120, 10, 180, 14)],
    'DFIRE/dsdn4c_f': [(401562, 10, 30, 100, 50, 14)],
    'DFIRE/dsdn4c_s': [(401562, 10, 30, 100, 50, 14)],
    'DSDONE/dsdone_f': [(402120, 4, 60, 30, 186, None)],
    'DSDONE/dsdone_s': [(402120, 4, 60, 30, 186, None)],
    'DSLAND/dsland_f': [(402312, 4, 60, 40, 20, 47)],
    'DSLAND/dsland_s': [(402312, 4, 60, 40, 20, 47)],
    'FLEETS/empf_f': [(489732, 4, 60, 20, 180, None)],
    'FLEETS/empf_s': [(489732, 4, 60, 20, 180, None)],
    'FLEETS/plans3_f': [(489792, 4, 60, 50, 180, None)],
    'FLEETS/plans3_s': [(489792, 4, 60, 50, 180, None)],
    'FLEETS/reb_f': [(489672, 4, 60, 20, 16, None)],
    'FLEETS/reb_s': [(489672, 4, 60, 20, 16, None)],
    'FLEETS/totour_f': [(489612, 4, 60, 20, 36, None)],
    'FLEETS/totour_s': [(489612, 4, 60, 20, 36, None)],
    'HANGER1/hang1_f': [(440584, 3, 80, 50, 180, None)],
    'HANGER1/hang1_l': [(440584, 3, 80, 50, 180, None)],
    'HANGER3/hang3a_f': [(441504, 4, 40, 98, 176, None)],
    'HANGER3/hang3a_s': [(441504, 4, 40, 98, 176, None)],
    'HANGER3/hang3x_f': [(441504, 4, 40, 98, 176, None)],
    'HANGER3/hang3x_s': [(441504, 4, 40, 98, 176, None)],
    'HANGER3/hang3y_f': [(441504, 4, 40, 98, 176, None)],
    'HANGER3/hang3y_s': [(441504, 4, 40, 98, 176, None)],
    'HANGER3/reta_f': [(441536, 4, 40, 60, 176, None)],
    'HANGER3/reta_s': [(441536, 4, 40, 60, 176, None)],
    'HANGER3/retx_f': [(441536, 4, 40, 60, 176, None)],
    'HANGER3/retx_s': [(441536, 4, 40, 60, 176, None)],
    'HANGER3/rety_f': [(441536, 4, 40, 60, 176, None)],
    'HANGER3/rety_s': [(441536, 4, 40, 60, 176, None)],
    'INTRO/intro1_f': [(461192, 30, 90, 30, 180, None)],
    'INTRO/intro1_s': [(461192, 30, 90, 30, 180, None)],
    'OUTPOST/out1_f': [(439530, 4, 80, 80, 176, None), (439594, 4, 80, 80, 186, None)],
    'OUTPOST/out2a_f': [(439658, 4, 60, 30, 176, None)],
    'OUTPOST/out2a_s': [(439658, 4, 60, 30, 176, None)],
    'OUTPOST/out2b_f': [(439722, 4, 79, 40, 176, None), (439786, 4, 79, 40, 186, None)],
    'OUTPOST/out2b_s': [(439722, 4, 79, 40, 176, None), (439786, 4, 79, 40, 186, None)],
    'OUTPOST/out3_f': [(439850, 4, 100, 30, 176, None), (439914, 4, 100, 30, 186, None)],
    'OUTPOST/out3_s': [(439850, 4, 100, 30, 176, None), (439914, 4, 100, 30, 186, None)],
    'OUTPOST/out4_f': [(439978, 26, 52, 100, 80, 51), (440042, 60, 85, 10, 40, 14), (440106, 90, 120, 100, 80, 51)],
    'OUTPOST/out4_s': [(439978, 26, 52, 100, 80, 51), (440042, 60, 85, 10, 40, 14), (440106, 90, 120, 100, 80, 51)],
    'OUTPOST/out5_f': [(440170, 40, 76, 60, 146, 51), (440234, 82, 122, 40, 146, 14)],
    'PLANS/plans1_f': [(416370, 4, 80, 5, 6, None), (416430, 4, 80, 5, 16, None)],
    'PLANS/plans1_s': [(416370, 4, 80, 5, 6, None), (416430, 4, 80, 5, 16, None)],
    'PLANS/plans2_f': [(416490, 4, 30, 80, 10, 51), (416550, 31, 70, 10, 24, 14)],
    'PLANS/plans4_f': [(416610, 36, 70, 10, 50, 50)],
    'PLANS/plans4_s': [(416610, 36, 70, 10, 50, 50)],
    'RESCUE/resci_f': [(492296, 3, 20, 200, 8, 14), (492346, 21, 50, 220, 8, 14)],
    'RESCUE/resci_s': [(492296, 3, 20, 200, 8, 14), (492346, 21, 50, 220, 8, 14)],
    'RESCUE/rescr_f': [(492196, 3, 20, 200, 8, 14), (492246, 21, 50, 200, 8, 14)],
    'RESCUE/rescr_s': [(492196, 3, 20, 200, 8, 14), (492246, 21, 50, 200, 8, 14)],
    'SAB1/sab1_f': [(415736, 4, 60, 20, 176, None), (415796, 80, 140, 20, 186, None)],
    'SAB1/sab1_s': [(415736, 4, 60, 20, 176, None), (415796, 80, 140, 20, 186, None)],
    'SAB2/sab2_f': [(415976, 6, 20, 240, 115, 14), (416022, 21, 35, 76, 120, 51), (416068, 36, 64, 220, 115, 14), (416114, 90, 140, 64, 176, None), (416160, 90, 140, 64, 186, None)],
    'SAB2/sab2_s': [(415976, 6, 20, 240, 115, 14), (416022, 21, 35, 76, 120, 51), (416068, 36, 64, 220, 115, 14), (416114, 90, 140, 64, 176, None), (416160, 90, 140, 64, 186, None)],
    'TARKIN/dsdn4b_f': [(382074, 4, 79, 80, 130, 50), (382138, 4, 79, 90, 140, 50)],
    'TORTURE/trfilm_f': [(535710, 70, 140, 60, 8, 15), (535750, 70, 140, 60, 18, 15)],
    'TORTURE/trfilm_s': [(535710, 30, 100, 60, 8, 15), (535750, 30, 100, 60, 18, 15)],
    'TOTRAIN/caret_f': [(536496, 4, 40, 6, 176, None)],
    'TOTRAIN/cawing_f': [(536624, 4, 40, 26, 176, None)],
    'TOTRAIN/csret_f': [(536624, 4, 40, 16, 176, None)],
    'TOTRAIN/cxret_f': [(536496, 4, 40, 6, 176, None)],
    'TOTRAIN/cxwing_f': [(536624, 4, 40, 26, 176, None)],
    'TOTRAIN/cyret_f': [(536496, 4, 40, 6, 176, None)],
    'TOTRAIN/cywing_f': [(536624, 4, 40, 26, 176, None)],
    'TOTRAIN/exit_f': [(536176, 4, 30, 60, 176, None)],
    'TOTRAIN/hyper_f': [(536240, 4, 50, 80, 176, None)],
    'TOTRAIN/taret_f': [(536432, 4, 40, 20, 176, None)],
    'TOTRAIN/tawing_f': [(536560, 4, 40, 40, 176, None)],
    'TOTRAIN/tcfilm_f': [(536368, 4, 50, 14, 176, None)],
    'TOTRAIN/tsret_f': [(536560, 4, 40, 30, 176, None)],
    'TOTRAIN/ttfilm_f': [(536304, 4, 50, 30, 176, None)],
    'TOTRAIN/txret_f': [(536432, 4, 40, 20, 176, None)],
    'TOTRAIN/txwing_f': [(536560, 4, 40, 40, 176, None)],
    'TOTRAIN/tyret_f': [(536432, 4, 40, 20, 176, None)],
    'TOTRAIN/tywing_f': [(536560, 4, 40, 40, 176, None)],
    'YAVIN1/yavin1_f': [(402584, 4, 40, 80, 180, None)],
    'YAVIN1/yavin1_s': [(402584, 4, 40, 80, 180, None)],
    'YAVIN3/yavin3_f': [(415504, 4, 60, 20, 180, 47)],
    'YAVIN3/yavin3_s': [(415504, 4, 60, 20, 180, 47)],
}

# Scene sequences: films the game plays in a row as one cutscene (FRONTEND.OVL scene dispatcher
# 0x5bb:0x000c with next/skip ids per scene; TIE: next/skip columns of the FRONT.OVL scene table).
# music per film: 'start' = the film's own music (as played alone), 'continue' = the piece keeps
# playing (the film's start position is not applied, its hooks and fades are), or a dict naming the
# piece the game starts there (crossfades from the piece before are simplified to a cut; a piece
# the game queues on a marker of the one before starts with the next film).
# Screens drawn by code (titles, credits text) between films are left out; story variants use
# the full (_f) films.
SEQUENCES = {
    'xwing': [
        dict(key='intro', title='Intro',
             films=['LOGO/logo_f', 'INTRO/intro1_f', 'BRIDGE1/brdg1_f', 'INTRO/intro2_f', 'HANGER1/hang1_f', 'BRIDGE2/brdg2_f', 'HANGER2/hang2x_f', 'HANGER3/intro5_f', 'BATTLE1B/bat1b_f', 'BATTLE1/bat1_f', 'BATTLE2/bat2_f', 'BATTLE3/bat3_f', 'BATTLE4/bat4_f', 'XLOGO/xlogo_f', 'CREDITS/crdts_s'],
             music=['start', {'p': 'INMUSIC/inattack', 'beat': 1}, 'continue', 'continue', {'p': 'HR1MUSIC/hangar', 'beat': 1, 'at': 1}, 'continue', 'continue', 'continue', {'p': 'BL1MUSIC/trofight', 'beat': 1}, 'continue', 'continue', 'continue', {'p': 'BL4MUSIC/runs2', 'beat': 1}, 'continue', {'p': 'CDMUSIC/medley', 'beat': 1}]),
        dict(key='to_tour', title='Leaving for a Tour of Duty',
             films=['TOTRAIN/exit_f', 'TOTRAIN/hyper_f', 'FLEETS/totour_f'],
             music=[{'p': 'PNMUSIC/plans', 'beat': 1, 'at': 20}, 'continue', 'continue']),
        dict(key='to_training', title='To the Training Simulator',
             films=['TOTRAIN/exit_f', 'TOTRAIN/hyper_f', 'TOTRAIN/ttfilm_f'],
             music=['start', 'continue', 'continue']),
        dict(key='to_combat', title='To the Combat Chamber',
             films=['TOTRAIN/exit_f', 'TOTRAIN/hyper_f', 'TOTRAIN/tcfilm_f'],
             music=['start', 'continue', 'continue']),
        dict(key='rescued', title='Rescue (Pilot Recovered)',
             films=['RESCUE/rescr_f', 'FLEETS/reb_f', 'MEDICAL/medic_f'],
             music=['start', 'continue', 'continue']),
        dict(key='captured', title='Captured by the Empire',
             films=['RESCUE/resci_f', 'FLEETS/empf_f', 'TORTURE/trfilm_f'],
             music=[{'p': 'RSMUSIC/torture', 'beat': 23}, 'continue', 'continue']),
        dict(key='funeral', title='Funeral',
             films=['FUNERAL/fun1_f', 'FUNERAL/fun2_f'],
             music=['start', 'continue']),
        dict(key='sabotage', title='Sabotage',
             films=['SAB1/sab1_f', 'SAB2/sab2_f', 'SAB1/sab3_f'],
             music=['start', 'continue', 'continue']),
        dict(key='plans', title='The Death Star Plans',
             films=['PLANS/plans1_f', 'PLANS/plans2_f', 'FLEETS/plans3_f', 'PLANS/plans4_f'],
             music=['start', 'continue', 'continue', 'continue']),
        dict(key='outpost', title='Listening Post',
             films=['OUTPOST/out1_f', 'OUTPOST/out2a_f', 'OUTPOST/out2b_f', 'OUTPOST/out3_f', 'OUTPOST/out4_f', 'OUTPOST/out5_f'],
             music=['start', 'continue', 'continue', 'continue', 'continue', 'continue']),
        dict(key='assault', title='Imperial Assault',
             films=['ASSAULT/ass1_f', 'ASSAULT/ass2_f', 'ASSAULT/ass3_f'],
             music=['start', 'continue', {'p': 'ASMUSIC/darth', 'beat': 1}]),
        dict(key='death_star', title='The Death Star',
             films=['DSDONE/dsdone_f', 'DSBAY/dsbay_f', 'DSLAND/dsland_f', 'DFIRE/dsdn4a_f', 'TARKIN/dsdn4b_f', 'DFIRE/dsdn4c_f', 'DFIRE/dfire3_f', 'DFIRE/dfire4_f', 'DFIRE/prison_f'],
             music=['start', 'continue', 'continue', 'continue', 'continue', 'continue', 'continue', 'continue', 'continue']),
        dict(key='death_star_fires', title='The Death Star Fires',
             films=['DFIRE/dfire1_f', 'DFIRE/dfire2_f', 'DFIRE/dfire3_f', 'DFIRE/dfire4_f', 'DFIRE/dfire5_f'],
             music=['start', 'continue', 'continue', 'continue', 'continue']),
        dict(key='yavin_ending', title='Battle of Yavin Ending',
             films=['DSBOOM/dsboom_f', 'YAVIN1/yavin1_f', 'YAVIN2/yavin2_f', 'YAVIN3/yavin3_f', 'AWARDS/medal1_f', 'AWARDS/medal2_f', 'AWARDS/medal3_f'],
             music=['start', 'continue', 'continue', 'continue', 'continue', 'continue', 'continue']),
        dict(key='awards', title='Award Ceremony',
             films=['AWARDS/award1_f', 'AWARDS/award2_f', 'AWARDS/award3_f'],
             music=['start', 'continue', 'continue']),
        dict(key='launch_tour', title='Launch (Tour Mission)',
             films=['HANGER2/hang2x_f', 'HANGER3/hang3x_f'],
             music=['start', 'continue']),
        dict(key='launch_training', title='Launch (Training)',
             films=['HANGER2/neb2x_f', 'TOTRAIN/txwing_f'],
             music=['start', 'continue']),
        dict(key='launch_combat', title='Launch (Combat Chamber)',
             films=['HANGER2/neb2x_f', 'TOTRAIN/cxwing_f'],
             music=['start', 'continue']),
        dict(key='return_tour', title='Return from a Tour Mission',
             films=['HANGER3/reta_f', 'LAND/landa_f', 'HANGER2/repa_f'],
             music=['start', 'continue', 'continue']),
        dict(key='return_training', title='Return from Training',
             films=['BATTLE1B/tenda_f', 'TOTRAIN/taret_f', 'LAND/nebla_f'],
             music=['start', {'p': 'LDMUSIC/swirls', 'beat': 1, 'at': 10}, 'continue']),
        dict(key='return_combat', title='Return from the Combat Chamber',
             films=['TOTRAIN/caret_f', 'LAND/nebla_f', 'HANGER2/nrepa_f'],
             music=[{'p': 'LDMUSIC/swirls', 'beat': 1, 'at': 10}, 'continue', 'continue']),
    ],
    'tie': [
        dict(key='intro', title='Intro',
             films=['LOGO/logo_f', 'STARDEST/stard_f', 'CITY/city1_f', 'EMPEROR/emp1_f', 'SWARM/swarm_f', 'BRIDGE/brdg1_f', 'PLATFORM/plat_f', 'PLATFORM/chase_f', 'TIELOGO/logo'],
             music=['start', {'p': 'TIEMUSIC/tocity', 'beat': 1}, 'continue', 'continue', 'continue', {'p': 'TIEMUSIC/battle', 'beat': 1, 'hooks': [[129, 1]]}, 'continue', 'continue', 'continue']),
        dict(key='scene4', title='TIE Defender Show (Scene 4)',
             films=['SCENE4/scene4a', 'SCENE4/scene4b'],
             music=['start', 'continue']),
        dict(key='scene8', title='Battle (Scene 8)',
             films=['SCENE8/battle8a', 'SCENE8/battle8b', 'SCENE8/battle8c', 'SCENE8/battle8d'],
             music=['start', 'continue', 'continue', 'continue']),
        dict(key='scene9', title='Thrawn (Scene 9)',
             films=['SCENE9/scene9_f', 'SCENE9/scene9b'],
             music=['start', 'continue']),
        dict(key='scene10', title='The Emperor (Scene 10)',
             films=['SCENE10/scene10a', 'SCENE10/scene10b'],
             music=['start', 'continue']),
        dict(key='injured', title='Injured Pilot',
             films=['SCENE2/landsd', 'MEDICAL/medic_f'],
             music=[{'p': 'TIEMUSIC/medical', 'beat': 1}, 'continue']),
        dict(key='secret_order', title='Secret Order Ceremony',
             films=['SECRET/hall1_f', 'SECRET1/sec1_f', 'SECARM/secarm_f'],
             music=[{'p': 'TIEMUSIC/medals', 'beat': 1, 'hooks': [[0, 2]]}, 'continue', 'continue']),
        dict(key='emperor_secret', title="The Emperor's Secret Order",
             films=['CITY/sec_f', 'EMPEROR/seca_f'],
             music=['start', 'continue']),
    ],
}
