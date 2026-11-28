"""FILM scripts: chunk parsing, the interpreter that pre-renders every frame, and the film's sound events."""
import base64
import json
import os
import struct
import zlib

from PIL import Image

from .filmtables import film_music
from .games import GAMES
from .images import parse_pltt, sprite_frames
from .lfd import blob
from .music import midi_effect
from .sound import sound_file
from .subtitles import film_subtitles

W, H = 320, 200


def film_chunks(b):
    p = 6
    out = []
    while p + 16 <= len(b):
        t = b[p:p + 4].decode('latin1').strip('\0')
        nm = b[p + 4:p + 12].split(b'\0')[0].decode('latin1')
        ln = struct.unpack('<I', b[p + 12:p + 16])[0]
        if ln < 16:
            break
        out.append((t, nm, b[p + 16:p + ln]))
        p += ln
    return out


def film_blocks(d):
    p = 6
    bl = []
    while p + 4 <= len(d):
        ln, op = struct.unpack('<HH', d[p:p + 4])
        if ln < 4:
            break
        args = struct.unpack('<%dh' % ((ln - 4) // 2), d[p + 4:p + ln]) if ln > 4 else ()
        bl.append((op, args))
        p += ln
    return bl


# TIE Fighter films carry their sound themselves: one VOIC chunk per sound instance, named after
# the VOIC resource; its opcodes (FRONT.OVL handler 1220:1d14): 19 play, 20 stop, 21 volume v,
# 22 fade (target, time), 24 s (1 = play as speech), 25 (play, vol, fade target, fade time),
# 28 = 25 + (pan, pan target, pan time); 23, 26, 27 have no audible effect. Volume and pan are
# 0..127 (pan 64 = centre); fade times are iMUSE units, taken as 1/60 s.
# Film sound entry: [tick, path, name, events]; events [tick, 'v'|'f'|'p'|'pf'|'s', a, b].
def voic_events(res, name, blocks):
    path = sound_file(res, name)
    if not path:
        return []
    out, cur, tick = [], None, 0
    for op, a in blocks:
        if op == 3:
            tick = a[0] if a else tick
        elif op == 2:
            break
        play = (op == 19) or (op in (25, 28) and a and a[0])
        if play:
            cur = [tick, path, name, []]
            out.append(cur)
        if cur is None:
            continue
        ev = cur[3]
        if op == 20:
            ev.append([tick, 's'])
        elif op == 21 and a:
            ev.append([tick, 'v', a[0]])
        elif op == 22 and len(a) >= 2:
            ev.append([tick, 'f', a[0], a[1]])
        elif op in (25, 28):
            if len(a) > 1 and a[1]:
                ev.append([tick, 'v', a[1]])
            if len(a) > 3 and (a[2] or a[3]):
                ev.append([tick, 'f', a[2], a[3]])
            if op == 28 and len(a) > 6:
                if a[4]:
                    ev.append([tick, 'p', a[4]])
                if a[5] or a[6]:
                    ev.append([tick, 'pf', a[5], a[6]])
    for e in out:
        if not e[3]:
            del e[3]
    return out


def build_films(res, lfd, out_dir):
    f, ents = res.entries[lfd]
    sprites = {}

    def sprite(t, nm):
        k = (t, nm)
        if k not in sprites:
            b = res.get(t, nm, lfd)
            if b:
                frs = [list(p.items()) for p in sprite_frames(t, b)]
                xs = [x for fr in frs for (x, _), _ in fr] or [0]
                ys = [y for fr in frs for (_, y), _ in fr] or [0]
                sprites[k] = dict(fr=frs, bb=(min(xs), max(xs), min(ys), max(ys)))
            else:
                sprites[k] = None
        return sprites[k]

    index = []
    for t, name, off, l in ents:
        if t != 'FILM':
            continue
        try:
            index.append(build_film(res, lfd, name, blob(f, off, l), sprite, out_dir))
        except Exception as e:
            print('  error in film %s/%s: %r' % (lfd, name, e))
    return index


def build_film(res, lfd, name, fb, sprite, out_dir):
    dur = struct.unpack('<H', fb[2:4])[0]
    actors, pal_events, fade_ticks, sounds, missing = [], [], set(), [], []
    table = GAMES[res.game]['film_sounds'](lfd, name)
    poster = GAMES[res.game]['posters'].get('films')
    poster_tick = round(dur * poster[2]) if poster and poster[:2] == (lfd, name) else None
    for ct, cn, d in film_chunks(fb):
        if ct == 'END':
            continue
        bl = film_blocks(d)
        if ct == 'CUST':
            t = 0
            for op, a in bl:
                if op == 3:
                    t = a[0]
                if op == 10 and a[0] and a[0] in table:
                    path = sound_file(res, table[a[0]]) or midi_effect(res, table[a[0]])
                    if path:
                        sounds.append([t, path, table[a[0]]])
        elif ct == 'VOIC':
            sounds += voic_events(res, cn, bl)
        elif ct == 'VIEW':
            # 17 = undo a flash: the palette set last fades back to the previous one
            t = 0
            for op, a in bl:
                if op == 3:
                    t = a[0]
                if op == 17:
                    fade_ticks.add(t)
        elif ct == 'PLTT':
            pb = res.get('PLTT', cn, lfd)
            t = 0
            for op, a in bl:
                if op == 3:
                    t = a[0]
                if op == 15:
                    pal_events.append((t, parse_pltt(pb) if pb else {}))
        elif ct in ('DELT', 'ANIM'):
            if sprite(ct, cn) is None and cn not in missing:
                missing.append(cn)  # referenced by the film, but not in any archive
            actors.append(dict(t=ct, spr=sprite(ct, cn), ev=bl, x=0.0, y=0.0, vx=0.0, vy=0.0, vis=0,
                               z=0, frame=0.0, step=0.0, clip=None, dclip=(0, 0, 0, 0),
                               fx=0, fy=0, ptr=0))
    # Commands of the actor scripts (derived from the data):
    #   3 t          continue from tick t
    #   4 x y        position (offset to the position stored in the picture itself)
    #   5 vx vy fx fy velocity in pixels/tick, fx/fy = fractional part in 1/256
    #   6 z          depth, larger = further back
    #   7 n f        set animation frame (f in 1/256)
    #   8 s f        animation step per tick (f in 1/256), wraps around
    #  11 x1 y1 x2 y2 clip rectangle,  12 d1 d2 d3 d4 move the clip rectangle per tick
    #  13 v          visible,  14 h v  mirror horizontally / vertically
    pal = dict(res.std)
    prev = bytes(W * H)
    out = bytearray()
    lastpal = None
    undo = {}   # colours before the last palette change
    fade = {}   # index -> target colour of a running fade
    last_pal_tick = -1
    for tick in range(dur + 1):
        for t_, p in pal_events:
            if t_ == tick:
                undo = {i: pal.get(i, (0, 0, 0)) for i in p}
                pal.update(p)
                last_pal_tick = tick
                for i in p:
                    fade.pop(i, None)
        # 17 after a flash palette (X-Wing: one tick later) fades back to the previous colours.
        # 17 in the same tick as a palette change (TIE Fighter scene cuts) keeps the new palette.
        if tick in fade_ticks and last_pal_tick < tick:
            fade.update(undo)
        for i, tgt in list(fade.items()):
            c = pal.get(i, (0, 0, 0))
            n = tuple(cv + max(-20, min(20, tv - cv)) for cv, tv in zip(c, tgt))
            pal[i] = n
            if n == tgt:
                del fade[i]
        for a in actors:
            ev = a['ev']
            while a['ptr'] < len(ev):
                op, ar = ev[a['ptr']]
                if op == 3:
                    if ar[0] > tick:
                        break
                    a['ptr'] += 1
                    continue
                a['ptr'] += 1
                if op == 4:
                    a['x'], a['y'] = float(ar[0]), float(ar[1])
                elif op == 5:
                    a['vx'] = ar[0] + (ar[2] / 256.0 if len(ar) == 4 else 0)
                    a['vy'] = ar[1] + (ar[3] / 256.0 if len(ar) == 4 else 0)
                elif op == 6:
                    a['z'] = ar[0]
                elif op == 7:
                    a['frame'] = ar[0] + (ar[1] / 256.0 if len(ar) == 2 else 0)
                elif op == 8:
                    a['step'] = ar[0] + (ar[1] / 256.0 if len(ar) == 2 else 0)
                elif op == 11:
                    a['clip'] = [float(v) for v in ar[:4]]
                elif op == 12:
                    a['dclip'] = tuple(ar[:4])
                elif op == 13:
                    a['vis'] = ar[0]
                elif op == 14:
                    a['fx'], a['fy'] = ar[0], ar[1]
        buf = bytearray(W * H)
        for a in sorted(actors, key=lambda a: -a['z']):  # stable: equal depth in script order
            sp = a['spr']
            if not a['vis'] or not sp:
                continue
            frs = sp['fr']
            px = frs[int(a['frame']) % len(frs)]
            x0, x1, y0, y1 = sp['bb']
            ox, oy = int(round(a['x'])), int(round(a['y']))
            c0, c1, c2, c3 = (int(v) for v in a['clip']) if a['clip'] else (0, 0, W, H)
            c0, c1, c2, c3 = max(c0, 0), max(c1, 0), min(c2, W), min(c3, H)
            for (x, y), v in px:
                if a['fx']:
                    x = x0 + x1 - x
                if a['fy']:
                    y = y0 + y1 - y
                sx, sy = x + ox, y + oy
                if c0 <= sx < c2 and c1 <= sy < c3:
                    buf[sy * W + sx] = v
        for a in actors:
            a['x'] += a['vx']
            a['y'] += a['vy']
            if a['clip'] and any(a['dclip']):
                a['clip'] = [c + d for c, d in zip(a['clip'], a['dclip'])]
            if a['step'] and a['spr'] and a['t'] == 'ANIM':
                a['frame'] = (a['frame'] + a['step']) % len(a['spr']['fr'])
        pbytes = bytes(c for i in range(256) for c in pal.get(i, (0, 0, 0)))
        if tick == poster_tick:  # still frame for the start page
            im = Image.frombytes('P', (W, H), bytes(buf))
            im.putpalette(pbytes)
            im.convert('RGB').save(os.path.join(out_dir, 'poster-films.png'))
        if pbytes != lastpal:
            out += b'\x01' + pbytes
            lastpal = pbytes
        else:
            out += b'\x00'
        cur = bytes(buf)
        out += bytes(x ^ y for x, y in zip(cur, prev))
        prev = cur
    comp = zlib.compress(bytes(out), 9)
    d = os.path.join(out_dir, 'films', lfd)
    os.makedirs(d, exist_ok=True)
    key = '%s/%s' % (lfd, name)
    with open(os.path.join(d, name + '.js'), 'w') as fo:
        fo.write('window.FILMS=window.FILMS||{};window.FILMS[%s]={w:%d,h:%d,n:%d,d:"%s"};'
                 % (json.dumps(key), W, H, dur + 1, base64.b64encode(comp).decode()))
    cfg = GAMES[res.game]
    for t, snd_name, ev in cfg.get('film_code_sounds', {}).get((lfd, name), []):
        path = sound_file(res, snd_name)
        if path:
            sounds.append([t, path, snd_name] + ([ev] if ev else []))
    sounds.sort(key=lambda e: e[0])
    out = dict(lfd=lfd, name=name, ticks=dur + 1, actors=len(actors), snd=sounds, missing=missing)
    if cfg.get('film_rate'):
        out['tps'], ch = cfg['film_rate'](lfd, name)
        if ch:
            out['tpsCh'] = ch
    mus = film_music(res, lfd, name)
    if mus:
        out['mus'] = mus
    sub = film_subtitles(res, lfd, name)
    if sub:
        out['sub'] = sub
    return out


def build_sequences(res, out_dir):
    """extracted/<game>/films/sequences.js (window.LFD_SEQUENCES): the scene sequences whose films
    exist in this copy of the game; music overrides become 'midi:<LFD>/<name>' pieces."""
    from .filmtables import SEQUENCES
    have = {'%s/%s' % (l[0][0], l[0][4]) for (t, _), l in res.index.items() if t == 'FILM'}
    out = []
    for s in SEQUENCES.get(res.game, []):
        films, music = [], []
        for f, m in zip(s['films'], s['music']):
            if f not in have:
                continue
            if isinstance(m, dict):
                m = dict(p='midi:' + m['p'], beat=m.get('beat', 1), tick=m.get('tick', 0), at=m.get('at', 0),
                         hooks=m.get('hooks', []), fades=[])
            films.append(f)
            music.append(m)
        if len(films) >= 2:
            out.append(dict(key=s['key'], title=s['title'], films=films, music=music))
    d = os.path.join(out_dir, 'films')
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, 'sequences.js'), 'w', encoding='utf-8', newline='\n') as fo:
        fo.write('window.LFD_SEQUENCES=' + json.dumps(out, separators=(',', ':')) + ';')
    return out
