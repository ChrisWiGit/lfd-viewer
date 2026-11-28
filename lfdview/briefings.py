"""Mission briefing texts of X-Wing (1993) and TIE Fighter (1994), DOS.

    briefings(game_dir, game)   game = 'xwing' | 'tie'

returns a list of missions in campaign order (training, historical / combat
chamber, then tours / battles). Everything is read from the user's game files
(MISSION/*.BRF, *.XWI, *.TIE and TEXT resources in RESOURCE/*.LFD); no game text
is stored in this module. Standard library only.

Text markup in the returned strings (normalised for both games):
    [ ... ]   highlighted words (X-Wing BRF: per-character highlight array;
              TEXT resources and TIE questions: bytes 0x02 ... 0x01;
              TIE briefing strings: literal '[' ']' already in the file)
    \\n        forced line break (BRF/TIE briefing strings: '$';
              TEXT resources: one NUL string per line; TIE questions: 0x0A)
Leading '>' of briefing title strings is removed (kept in other['briefing_title_raw']).

"""
import json
import os
import struct

from .lfd import blob, find_file, read_lfd, subdir

# ----------------------------------------------------------------- helpers


def _find(d, name):
    """File or folder `name` in folder d ignoring case, or None."""
    return (find_file([d], name) or subdir(d, name)) if d else None


def _u16(d, o):
    return struct.unpack_from('<H', d, o)[0]


def _s16(d, o):
    return struct.unpack_from('<h', d, o)[0]


def _dec(b):
    return b.decode('cp437')


def _cstr(b):
    """Fixed-size NUL padded field -> str (text after the first NUL is junk)."""
    return _dec(b.split(b'\0')[0])


def text_resource(res_dir, lfd, name):
    """TEXT resource: u16 block count, then per block u16 byte length + that many bytes
    = NUL-terminated strings followed by one more NUL. Returns [[bytes line, ...], ...]."""
    p = _find(res_dir, lfd)
    if not p:
        return None
    d = next((blob(p, off, ln) for t, nm, off, ln in read_lfd(p)
              if t == 'TEXT' and nm.lower() == name.lower()), None)
    if d is None:
        return None
    n, o, blocks = _u16(d, 0), 2, []
    for _ in range(n):
        ln = _u16(d, o)
        b = d[o + 2:o + 2 + ln]
        o += 2 + ln
        if b.endswith(b'\0\0'):
            b = b[:-1]
        blocks.append(b.split(b'\0')[:-1])
    if o != len(d):
        raise ValueError('TEXT %s/%s: length mismatch %d != %d' % (lfd, name, o, len(d)))
    return blocks


def ctrl_markup(b):
    """Bytes with 0x02 = highlight on, 0x01 = highlight off (TEXT resources, TIE
    questions) -> str with [ ]. A second 0x02 while on is ignored; an open highlight is
    closed at the end of the string."""
    out, on = [], False
    for c in b:
        if c == 2:
            if not on:
                out.append('[')
                on = True
        elif c == 1:
            if on:
                out.append(']')
                on = False
        else:
            out.append(bytes([c]).decode('cp437'))
    if on:
        out.append(']')
    return ''.join(out)


def lines_text(lines):
    """Block of TEXT lines -> one string, lines joined with \\n, markup converted."""
    return ctrl_markup(b'\n'.join(lines))


def brief_markup(s):
    """Briefing string: '$' is a forced line break (X-Wing FRONTEND.OVL word wrapper
    compares with '$' at file 0x35c79 / 0x35cfb)."""
    return s.replace('$', '\n')


def title_of(s):
    s = s.strip()
    return s[1:].strip() if s.startswith('>') else s


# ----------------------------------------------------------------- X-Wing

# Briefing event commands: number of parameters (s16) after (time, command).
XW_EVENT_PARAMS = {1: 0, 10: 0, 11: 1, 12: 1, 14: 1, 15: 2, 16: 2, 21: 0, 22: 1, 23: 1, 24: 1, 25: 1,
                   26: 0, 27: 3, 28: 3, 29: 3, 30: 3, 41: 0}
XW_TITLE, XW_CAPTION, XW_END = 11, 12, 41
XW_TEXT_TAGS = (27, 28, 29, 30)


def parse_brf(d):
    """X-Wing .BRF. Layout (all little endian, verified to end exactly at EOF for all 57
    files):
      0  u16 platform (2)   2 u16 nFG   4 u16 nCoordSets
      6  s16 coords[nCoordSets][nFG][3]
         FG info[nFG] 64 bytes (craft, IFF, count, waves, name[16], cargo[16], special[16], ...)
         u16 nViewportSets, then nViewportSets * 50 bytes (5 viewports x 5 s16)
         u16 nPages, per page: u16 duration, u16 nEventShorts, u16 coordSet, u16 pageType,
             s16 events[nEventShorts]  (events: time, command, params...; 9999,41 = end)
         mission block: 200 bytes header (= XWI 0x02..0xC9: time limit, end event, seed,
             location, 3 x 64 end messages) + nFG * 90 bytes
         u16 nTags (32), per tag: u16 len, char[len]
         u16 nStrings (32), per string: u16 len, char[len], u8 highlight[len] (1 = highlighted)
    """
    plat, nfg, ncs = struct.unpack_from('<3H', d, 0)
    o = 6 + ncs * nfg * 6 + nfg * 64
    nvp = _u16(d, o)
    o += 2 + nvp * 50
    npg = _u16(d, o)
    o += 2
    pages = []
    for _ in range(npg):
        dur, el, cs, pt = struct.unpack_from('<4H', d, o)
        o += 8
        ev = struct.unpack_from('<%dh' % el, d, o)
        o += el * 2
        pages.append(dict(duration=dur, coord_set=cs, type=pt, events=ev))
    mission = d[o:o + 200]
    o += 200 + nfg * 90
    tags = []
    ntag = _u16(d, o)
    o += 2
    for _ in range(ntag):
        ln = _u16(d, o)
        tags.append(_dec(d[o + 2:o + 2 + ln]))
        o += 2 + ln
    nstr = _u16(d, o)
    o += 2
    strings = []
    for _ in range(nstr):
        ln = _u16(d, o)
        txt, hl = d[o + 2:o + 2 + ln], d[o + 2 + ln:o + 2 + 2 * ln]
        o += 2 + 2 * ln
        out, on = [], False
        for c, h in zip(txt, hl):
            if h and not on:
                out.append('[')
                on = True
            elif not h and on:
                out.append(']')
                on = False
            out.append(bytes([c]).decode('cp437'))
        if on:
            out.append(']')
        strings.append(''.join(out))
    if o != len(d):
        raise ValueError('BRF length mismatch %d != %d' % (o, len(d)))
    return dict(platform=plat, pages=pages, mission_header=mission, tags=tags, strings=strings)


def _walk_events(ev, params, end_cmd):
    i = 0
    while i + 1 < len(ev):
        t, c = ev[i], ev[i + 1]
        if c not in params:
            raise ValueError('unknown briefing command %d at %d' % (c, i))
        yield t, c, ev[i + 2:i + 2 + params[c]]
        i += 2 + params[c]
        if c == end_cmd:
            break


def _collect(pages_events, params, end_cmd, title_cmd, caption_cmd, tag_cmds, strings, tags,
             page_break_cmd=None):
    """Captions in display order grouped per briefing page; text tags in order of first use."""
    title = None
    bpages, cur = [], []
    tag_order, used_s, used_t = [], set(), set()
    for ev in pages_events:
        for t, c, p in _walk_events(ev, params, end_cmd):
            if c == title_cmd:
                if title is None and 0 <= p[0] < len(strings):
                    title = p[0]
                used_s.add(p[0])
            elif c == caption_cmd:
                used_s.add(p[0])
                if 0 <= p[0] < len(strings) and strings[p[0]].strip():
                    cur.append(p[0])
            elif c in tag_cmds:
                k = p[0]
                if 0 <= k < len(tags) and tags[k].strip() and k not in used_t:
                    used_t.add(k)
                    tag_order.append(k)
            elif page_break_cmd is not None and c == page_break_cmd:
                if cur:
                    bpages.append(cur)
                cur = []
        if page_break_cmd is None:   # X-Wing: one event list per page
            bpages.append(cur)
            cur = []
    if cur:
        bpages.append(cur)
    return title, bpages, tag_order, used_s, used_t


def parse_xwi(d):
    """X-Wing .XWI: u16 platform 2, u16 time limit (minutes), u16 end event, u16 seed,
    u16 location, char[64] x 3 end-of-mission messages at 0x0A, u16 nFG at 0xCA,
    u16 nObjectGroups at 0xCC; FG 0x94 bytes, objects 0x46 bytes (checked = file size)."""
    plat, tl, ee, rs, loc = struct.unpack_from('<5H', d, 0)
    msgs = [_cstr(d[0x0a + i * 64:0x4a + i * 64]) for i in range(3)]
    nfg, nobj = struct.unpack_from('<2H', d, 0xca)
    ok = 0xce + nfg * 0x94 + nobj * 0x46 == len(d)
    return dict(time_limit_min=tl, end_event=ee, end_messages=msgs, size_ok=ok,
                fg_names=[_cstr(d[0xce + i * 0x94:0xce + i * 0x94 + 16]) for i in range(nfg)])


def _xw_mission(mdir, mid, group, number, title, desc, category, group_index):
    m = dict(id=mid.upper(), file=None, group=group, number=number, title=title,
             pages=[], tags=[], questions=[],
             other=dict(category=category, group_index=group_index, description=desc))
    o = m['other']
    bp = _find(mdir, mid + '.brf')
    xp = _find(mdir, mid + '.xwi')
    files = []
    if bp:
        files.append(os.path.relpath(bp, os.path.dirname(mdir)))
        with open(bp, 'rb') as f:
            b = parse_brf(f.read())
        strings, tags = b['strings'], b['tags']
        title_i, bpages, tag_order, used_s, used_t = _collect(
            [p['events'] for p in b['pages']], XW_EVENT_PARAMS, XW_END, XW_TITLE, XW_CAPTION,
            XW_TEXT_TAGS, strings, tags)
        if title_i is not None:
            o['briefing_title_raw'] = strings[title_i]
            o['briefing_title'] = title_of(strings[title_i])
        o['briefing_pages'] = [dict(type=p['type'], captions=[brief_markup(strings[i]) for i in cp])
                               for p, cp in zip(b['pages'], bpages)]
        m['pages'] = [brief_markup(strings[i]) for cp in bpages for i in cp]
        m['tags'] = [brief_markup(tags[k]) for k in tag_order]
        o['unused_strings'] = [brief_markup(s) for i, s in enumerate(strings)
                               if s.strip() and i not in used_s]
        o['unused_tags'] = [t for i, t in enumerate(tags) if t.strip() and i not in used_t]
    if xp:
        files.append(os.path.relpath(xp, os.path.dirname(mdir)))
        with open(xp, 'rb') as f:
            x = parse_xwi(f.read())
        o['time_limit_min'] = x['time_limit_min']
        o['end_messages'] = [s for s in x['end_messages'] if s.strip()]
    m['file'] = files
    return m


def xwing(game_dir):
    res = _find(game_dir, 'resource') or game_dir
    mdir = _find(game_dir, 'mission')
    out = []
    # comships: block 0 craft names, block 1 'Tour n' names, block 2 TEXT resource names
    com = text_resource(res, 'missions.lfd', 'comships')
    crafts = [_dec(s) for s in com[0]]
    resnames = [_dec(s) for s in com[2]]
    # training: TEXT level = [file names], [titles], description per level
    lv = text_resource(res, 'missions.lfd', 'level')
    if lv:
        for i, (fn, tt) in enumerate(zip(lv[0], lv[1])):
            m = _xw_mission(mdir, _dec(fn), 'Training', i + 1, _dec(tt), lines_text(lv[2 + i]),
                            'training', 0)
            m['pages'] = [m['other']['description']]
            out.append(m)
    # historical missions per craft (xcombat, ycombat, acombat, bcombat ...)
    for ci, rn in enumerate(resnames[:len(crafts)]):
        blk = text_resource(res, 'missions.lfd', rn)
        if not blk:
            continue
        for i, (fn, tt) in enumerate(zip(blk[0], blk[1])):
            out.append(_xw_mission(mdir, _dec(fn), 'Historical: ' + crafts[ci], i + 1, _dec(tt),
                                   lines_text(blk[2 + i]), 'historical', ci + 1))
    # tours: XWING.LFD TEXT tours = [Tour I..], [scene names], then per tour title +
    # description lines, then scene descriptions
    tours = text_resource(res, 'xwing.lfd', 'tours')
    tour_names = [_dec(s) for s in tours[0]] if tours else []
    for ti, rn in enumerate(resnames[len(crafts):]):
        blk = text_resource(res, 'missions.lfd', rn)
        if not blk:
            continue
        name = tour_names[ti] if ti < len(tour_names) else rn
        tdesc = tours[2 + ti] if tours and 2 + ti < len(tours) else []
        ttitle = _dec(tdesc[0]) if tdesc else ''
        group = name + (': ' + ttitle if ttitle else '')
        for i, (fn, tt) in enumerate(zip(blk[0], blk[1])):
            m = _xw_mission(mdir, _dec(fn), group, i + 1, _dec(tt), lines_text(blk[2 + i]),
                            'tour', ti + 1)
            m['other']['group_description'] = lines_text(tdesc[1:])
            out.append(m)
    return out


# ----------------------------------------------------------------- TIE Fighter

TIE_EVENT_PARAMS = {3: 0, 4: 1, 5: 1, 6: 2, 7: 2, 8: 0, 17: 0, 34: 0}
TIE_EVENT_PARAMS.update({c: 1 for c in range(9, 17)})    # FG tag 1..8
TIE_EVENT_PARAMS.update({c: 4 for c in range(18, 26)})   # text tag 1..8: tag, x, y, colour
TIE_PAGE, TIE_TITLE, TIE_CAPTION, TIE_END = 3, 4, 5, 34
TIE_TEXT_TAGS = tuple(range(18, 26))
POST_WHEN = {4: 'success', 5: 'failure'}
POST_KIND = {1: 'primary', 2: 'bonus/secret'}


def _qa(b):
    """Question text: question line, 0x0A, answer (with 0x0A line breaks, 0x02/0x01)."""
    if b.endswith(b'\xff'):          # file terminator stored inside the last entry
        b = b[:-1]
    q, _, a = b.partition(b'\n')
    return ctrl_markup(q).strip(), ctrl_markup(a).rstrip()


def parse_tie(d):
    """TIE Fighter .TIE. Layout (verified to end exactly at EOF for all 83 files):
      0x000 s16 -1, u16 nFG, u16 nMessages, u16 3, bytes 0x08..0x17
      0x018 char[64] x 6 end-of-mission messages
      0x198 2 bytes, 0x19A char[12] x 4 IFF names
      0x1CA FG[nFG] 0x124 bytes; Message[nMessages] 0x5A bytes (char[64] text first);
            global goals 3 x 0x1C
      briefing: s16 running time, s16 ?, s16 start length, s16 nEventShorts, s16 0,
            s16 events[400] (fixed 800 bytes; used: nEventShorts, ends with 9999,34)
            32 x tag (u16 len, char[len]); 32 x string (u16 len, char[len])
      10 x pre-mission question (u16 len, char[len]); slots 0-4 officer, 5-9 secret order
      10 x post-mission question (u16 len, u8 condition, u8 type, char[len-2])
    """
    nfg, nmsg = struct.unpack_from('<HH', d, 2)
    end_msgs = [_cstr(d[0x18 + i * 64:0x58 + i * 64]) for i in range(6)]
    o = 0x1ca + nfg * 0x124
    inflight = [_cstr(d[o + i * 0x5a:o + i * 0x5a + 64]) for i in range(nmsg)]
    o += nmsg * 0x5a + 3 * 0x1c
    el = _s16(d, o + 6)
    ev = struct.unpack_from('<%dh' % el, d, o + 10)
    o += 10 + 800
    tags, strings = [], []
    for lst in (tags, strings):
        for _ in range(32):
            ln = _u16(d, o)
            lst.append(_dec(d[o + 2:o + 2 + ln]))
            o += 2 + ln
    pre = []
    for k in range(10):
        ln = _u16(d, o)
        if ln:
            pre.append((k, _qa(d[o + 2:o + 2 + ln])))
        o += 2 + ln
    post = []
    for k in range(10):
        ln = _u16(d, o)
        if ln:
            cond, typ = d[o + 2], d[o + 3]
            post.append((k, cond, typ, _qa(d[o + 4:o + 2 + ln])))
        o += 2 + ln
    if o != len(d):
        raise ValueError('TIE length mismatch %d != %d' % (o, len(d)))
    return dict(end_messages=end_msgs, inflight=inflight, events=ev, tags=tags,
                strings=strings, pre=pre, post=post)


def _tie_mission(mdir, mid, group, number, desc, category, group_index):
    m = dict(id=mid.upper(), file=None, group=group, number=number, title='',
             pages=[], tags=[], questions=[],
             other=dict(category=category, group_index=group_index, description=desc))
    o = m['other']
    p = _find(mdir, mid + '.tie')
    if not p:
        o['missing'] = True
        return m
    m['file'] = [os.path.relpath(p, os.path.dirname(mdir))]
    with open(p, 'rb') as f:
        t = parse_tie(f.read())
    strings, tags = t['strings'], t['tags']
    title_i, bpages, tag_order, used_s, used_t = _collect(
        [t['events']], TIE_EVENT_PARAMS, TIE_END, TIE_TITLE, TIE_CAPTION, TIE_TEXT_TAGS,
        strings, tags, page_break_cmd=TIE_PAGE)
    if title_i is not None:
        o['briefing_title_raw'] = strings[title_i]
        m['title'] = title_of(strings[title_i])
    o['briefing_pages'] = [[brief_markup(strings[i]) for i in cp] for cp in bpages]
    m['pages'] = [brief_markup(strings[i]) for cp in bpages for i in cp]
    m['tags'] = [brief_markup(tags[k]) for k in tag_order]
    o['unused_strings'] = [brief_markup(s) for i, s in enumerate(strings) if s.strip() and i not in used_s]
    o['unused_tags'] = [s for i, s in enumerate(tags) if s.strip() and i not in used_t]
    m['questions'] = [list(qa) for k, qa in t['pre']]
    o['question_kinds'] = ['officer' if k < 5 else 'secret_order' for k, qa in t['pre']]
    o['debriefing'] = [dict(when=POST_WHEN.get(c, c), kind=POST_KIND.get(ty, ty), q=qa[0], a=qa[1])
                       for k, c, ty, qa in t['post']]
    em = t['end_messages']
    o['end_messages'] = dict(primary_complete=[s for s in em[0:2] if s],
                             bonus_complete=[s for s in em[2:4] if s],
                             primary_failed=[s for s in em[4:6] if s])
    o['inflight_messages'] = [s for s in t['inflight'] if s]
    return m


def tie(game_dir):
    res = _find(game_dir, 'resource') or game_dir
    mdir = _find(game_dir, 'mission')
    out = []
    # training course
    tt = text_resource(res, 'tietext0.lfd', 'tietext0')
    m = _tie_mission(mdir, 'train', 'Training', 1, lines_text(tt[3]) if tt and len(tt) > 3 else '',
                     'training', 0)
    if not m['title']:
        m['title'] = 'Training'   # no title string in TRAIN.TIE
    if not m['pages'] and m['other']['description']:
        m['pages'] = [m['other']['description']]
    out.append(m)
    # combat chamber: SHIPn.LFD TEXT shipn: [craft name], ..., block 5 file names,
    # blocks 6.. descriptions
    n = 1
    while True:
        blk = text_resource(res, 'ship%d.lfd' % n, 'ship%d' % n)
        if not blk:
            break
        craft = _dec(blk[0][0])
        for i, fn in enumerate(blk[5]):
            out.append(_tie_mission(mdir, _dec(fn), 'Combat Chamber: ' + craft, i + 1,
                                    lines_text(blk[6 + i]) if 6 + i < len(blk) else '',
                                    'historical', n))
        n += 1
    # battles: BATTLEn.LFD TEXT battlen: [name, cutscene name], [title, summary, cutscene
    # description 2 lines], [galaxy map image, system, coords], [mission files], descriptions
    n = 1
    while True:
        blk = text_resource(res, 'battle%d.lfd' % n, 'battle%d' % n)
        if not blk:
            break
        name = _dec(blk[0][0])
        info = [_dec(s) for s in blk[1]]
        group = name + (': ' + info[0] if info else '')
        for i, fn in enumerate(blk[3]):
            m = _tie_mission(mdir, _dec(fn), group, i + 1,
                             lines_text(blk[4 + i]) if 4 + i < len(blk) else '', 'battle', n)
            m['other']['group_summary'] = info[1] if len(info) > 1 else ''
            m['other']['cutscene'] = ' '.join(s.strip() for s in info[2:])
            m['other']['system'] = _dec(blk[2][1]) if len(blk[2]) > 1 else ''
            out.append(m)
        n += 1
    return out


def briefings(game_dir, game):
    return xwing(game_dir) if game == 'xwing' else tie(game_dir)


def build_briefings(game_dir, game, out_dir):
    """extracted/<game>/briefings.js (window.LFD_BRIEFINGS): the missions in campaign order."""
    try:
        missions = briefings(game_dir, game)
    except (OSError, ValueError, struct.error) as e:
        print('  briefings not read: %r' % e)
        missions = []
    with open(os.path.join(out_dir, 'briefings.js'), 'w', encoding='utf-8') as fo:
        fo.write('window.LFD_BRIEFINGS=' + json.dumps(missions, separators=(',', ':'), ensure_ascii=False) + ';')
    return missions
