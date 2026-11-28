"""Cockpit graphics (CP/*.LFD, *.PNL, *.INT) and flight bitmaps (SPECIES.LFD BTMP/BMAP) of
X-Wing (1993) and TIE Fighter (1994), DOS. Pillow + standard library only.

build_cockpits() writes every picture as PNG to extracted/<game>/cockpit/ plus cockpits.js for cockpits.html.

Formats (settled from the flight code, see FORMAT NOTES at the end of this file):

CP/*.LFD  - NOT an LFD archive (no RMAP): three plain LFD chunks in a row, each with the usual
            16-byte header (type[4], name[8], u32 size):
              PANL  cockpit picture, PANL-RLE (below), 320 wide, 189 rows (flight views) or 200 rows
                    (TIE full-screen menus). Drawn at (0,0); a mirrored view is drawn from x=319
                    leftwards (= horizontal flip). Transparent key 0xfd = nothing is transparent.
              MASK  where the 3D view shows through: rect.h rows (rect from the .INT view record),
                    each row = s8 start state (1 = first run is 3D view, -1 = first run is cockpit),
                    then run lengths (u8; a 0 byte adds 256 to the following byte) that sum to
                    rect.w; runs alternate view/cockpit. Placed at rect.x, rect.y.
              PLTT  palette for indices 0..63 (first=0, last=63, 8-bit RGB). Indices 64..255 come
                    from the flight palette VGA.PAC (6-bit RGB).
PANL-RLE  - also used for every sprite in *.PNL. Opcodes per byte b:
              b < 0xfb : run of (b & 3) + 1 pixels of colour (b >> 2) + base
              0xfb c   : base = c (initially 0)
              0xfc c n : n + 1 pixels alternating c, c + 1 (dither), starting with c
              0xfd n c : run of n + 1 pixels of colour c
              0xfe     : next row (x back to the start column)
              0xff     : end of picture
            Pixels equal to the caller's transparent key are skipped (runs only, not 0xfc).
*.PNL     - instrument sprites: PANL-RLE pictures back to back (each ends with 0xff), no header.
*.INT     - view list + instrument layout of one craft:
              X-Wing: 20 view records x 30 bytes, 75 slots x 6 bytes, 11 bytes PNL info (1061)
              TIE:    28 view records x 36 bytes, 95 slots x 6 bytes, 11 bytes PNL info (1589)
            view record: u8 kind, char name[9], s16 x, y, w, h (3D viewport), [TIE: s16 extra],
                         char label[12 | 16]
              kind 0x01      = this record loads CP/<name>.LFD
              kind 0x80 | i  = same pictures as record i
              kind 0xc0 | i  = record i mirrored left-right (X-Wing 10:30, 9:00, 8:30/7:30 views)
              kind 0x00      = unused
            slot: u16 x, u8 y, u8 sprite, u8 b4, u8 b5. sprite = index into the sprite table,
                  b4 = transparent key for generic slots or the view index for per-view slots
                  (X-Wing 0x2e..0x35 and 0x3a..0x49), b5 = extra.
            PNL info: char pnl_name[9], u8 count_a, u8 count_b; the game loads count_a + count_b
                  sprites from CP/<pnl_name>.PNL.
            Sprite table: X-Wing = PARTS.PNL (0x6d = 109 sprites, index 0..108) followed by the
            craft PNL (index 109..). TIE = craft PNL from index 0.
SPECIES.LFD BTMP (X-Wing) / BMAP (TIE): u16 frame count, u16 frame offsets[count]; frame:
            s8 x0, s8 y0, s8 x1, s8 y1 (x0..x1 left..right, y0 top .. y1 bottom with y up),
            u8 key (always 0; nibbles equal to it are not drawn = transparent), then rows: u8 n, u8 left, u8 right, n bytes; each byte =
            colour nibble (high) + run length - 1 (low); 0xff ends the frame.
            The nibble is mapped through a 16-byte colour map per bitmap (palette indices),
            found via the species table in FLIGHT.OVL and stored in the EXE's data segment.
"""
import json
import os
import struct

from PIL import Image

from .games import detect_game
from .images import parse_pltt
from .lfd import blob, find_file, find_resource_dir, read_lfd, subdir
from .resources import Resources


# ----------------------------------------------------------------------------------- helpers

def chunks(path):
    """CP/*.LFD: {type: (name, bytes)} for the chunks PANL, MASK, PLTT."""
    d = open(path, 'rb').read()
    out, p = {}, 0
    while p + 16 <= len(d):
        t = d[p:p + 4].decode('latin1')
        nm = d[p + 4:p + 12].split(b'\0')[0].decode('latin1')
        sz = struct.unpack('<I', d[p + 12:p + 16])[0]
        out[t] = (nm, d[p + 16:p + 16 + sz])
        p += 16 + sz
    return out


def rle_decode(d, p=0, key=None):
    """PANL-RLE picture at d[p:] -> (rows, end). rows = list of lists of colour or None
    (None = skipped because it equals the transparent key)."""
    rows, base = [[]], 0
    while p < len(d):
        a = d[p]
        p += 1
        if a == 0xff:
            break
        if a == 0xfe:
            rows.append([])
            continue
        if a == 0xfb:
            base = d[p]
            p += 1
            continue
        if a == 0xfc:
            c, n = d[p], d[p + 1] + 1
            p += 2
            rows[-1].extend((c if i % 2 == 0 else (c + 1) & 255) for i in range(n))
            continue
        if a == 0xfd:
            n, c = d[p] + 1, d[p + 1]
            p += 2
        else:
            n, c = (a & 3) + 1, ((a >> 2) + base) & 255
        rows[-1].extend([None if c == key else c] * n)
    while rows and not rows[-1]:
        rows.pop()
    return rows, p


def rows_to_image(rows, pal, width=None, height=None, mirror=False):
    w = width or max([len(r) for r in rows] + [1])
    h = height or max(len(rows), 1)
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    px = im.load()
    for y, r in enumerate(rows[:h]):
        for x, c in enumerate(r[:w]):
            if c is not None:
                rgb = pal.get(c, (255, 0, 255))
                px[(w - 1 - x) if mirror else x, y] = rgb + (255,)
    return im


def mask_rows(m, w, h):
    """MASK -> list of rows, each a list of (x0, x1, is_view)."""
    p, out = 0, []
    while p < len(m) and len(out) < h:
        st = struct.unpack('b', m[p:p + 1])[0]
        p += 1
        s, view, spans = 0, st > 0, []
        while s < w and p < len(m):
            v = m[p]
            p += 1
            add = 0
            if v == 0 and p < len(m):
                add, v = 256, m[p]
                p += 1
            spans.append((s, s + add + v, view))
            s += add + v
            view = not view
        out.append(spans)
    return out


# ----------------------------------------------------------------------------------- game

class Game:
    def __init__(self, game_dir):
        self.dir = game_dir
        self.res_dir = find_resource_dir(game_dir)
        self.game = detect_game(game_dir, self.res_dir)
        self.cp = subdir(game_dir, 'cp')
        self.res = Resources(self.res_dir, self.game)
        dirs = [game_dir, self.res_dir]
        pac = find_file(dirs, 'VGA.PAC')
        self.flight_pal = dict(self.res.std)  # 0..63 base palette
        pb = open(pac, 'rb').read()
        for i in range(min(192, len(pb) // 3)):
            self.flight_pal[64 + i] = tuple(v * 4 for v in pb[i * 3:i * 3 + 3])
        self.ovl = open(find_file(dirs, 'FLIGHT.OVL'), 'rb').read()
        exe = find_file(dirs, 'XWING.EXE' if self.game == 'xwing' else 'TIE.EXE')
        self.exe = open(exe, 'rb').read()
        # MSC data segment (DGROUP) starts 8 bytes before "MS Run-Time Library"
        self.ds = self.exe.find(b'MS Run-Time Library') - 8

    def cp_file(self, name):
        return find_file([self.cp], name)

    def palette_for(self, pltt):
        pal = dict(self.flight_pal)
        if pltt:
            pal.update(parse_pltt(pltt))
        return pal


# ----------------------------------------------------------------------------------- INT

def parse_int(g, path):
    d = open(path, 'rb').read()
    xw = g.game == 'xwing'
    nrec, rs, nslot = (20, 30, 75) if xw else (28, 36, 95)
    views = []
    for i in range(nrec):
        r = d[i * rs:(i + 1) * rs]
        kind = r[0]
        name = r[1:10].split(b'\0')[0].decode('latin1')
        x, y, w, h = struct.unpack('<4h', r[10:18])
        extra = struct.unpack('<h', r[18:20])[0] if not xw else None
        label = (r[18:30] if xw else r[20:36]).split(b'\0')[0].decode('latin1')
        views.append(dict(index=i, kind=kind, name=name, rect=[x, y, w, h], label=label,
                          y_offset=extra))
    p = nrec * rs
    slots = []
    for i in range(nslot):
        x, y, spr, b4, b5 = struct.unpack('<HBBBB', d[p + 6 * i:p + 6 * i + 6])
        slots.append(dict(index=i, x=x, y=y, sprite=spr, b4=b4, b5=b5))
    p += 6 * nslot
    pnl = d[p:p + 9].split(b'\0')[0].decode('latin1')
    ca, cb = d[p + 9], d[p + 10]
    return dict(views=views, slots=slots, pnl=pnl, pnl_count=ca + cb, pnl_counts=[ca, cb],
                size_ok=(p + 11 == len(d)))


def resolve_view(views, i):
    """-> (record index that holds the file, mirrored)"""
    k = views[i]['kind']
    mirror = False
    seen = 0
    while k & 0x80 and seen < 8:
        if k & 0x40:
            mirror = not mirror
        i = k & 0x3f
        k = views[i]['kind']
        seen += 1
    return i, mirror


# ----------------------------------------------------------------------------------- cockpits

def decode_cockpit(g, path, rect=None, mirror=False):
    """CP/*.LFD -> (RGBA image, info). The 3D-view region (MASK) is transparent."""
    c = chunks(path)
    pal = g.palette_for(c.get('PLTT', ('', b''))[1])
    rows, _ = rle_decode(c['PANL'][1], key=0xfd)
    im = rows_to_image(rows, pal, 320, len(rows))
    info = dict(panl=c['PANL'][0], mask=c.get('MASK', ('',))[0], pltt=c.get('PLTT', ('',))[0],
                size=list(im.size))
    if rect and 'MASK' in c:
        x0, y0, w, h = rect
        px = im.load()
        mr = mask_rows(c['MASK'][1], w, h)
        nview = 0
        for yy, spans in enumerate(mr):
            for a, b, view in spans:
                if view:
                    for xx in range(a, b):
                        X, Y = x0 + xx, y0 + yy
                        if 0 <= X < im.size[0] and 0 <= Y < im.size[1]:
                            px[X, Y] = (0, 0, 0, 0)
                            nview += 1
        info['mask_rows'] = len(mr)
        info['view_pixels'] = nview
    if mirror:
        im = im.transpose(Image.FLIP_LEFT_RIGHT)
    return im, info


CRAFT_OF = {'XWING': 'X-wing', 'YWING': 'Y-wing', 'AWING': 'A-wing', 'TIEFTR': 'TIE Fighter',
            'TIEINT': 'TIE Interceptor', 'TIEBMB': 'TIE Bomber', 'TIEADV': 'TIE Advanced',
            'TIEDLX': 'TIE Defender', 'GUNBOAT': 'Assault Gunboat', 'MISBOAT': 'Missile Boat'}


def cockpit_views(g):
    """All views of all crafts (one entry per INT view record that shows a picture)."""
    out = []
    ints = sorted(n for n in os.listdir(g.cp) if n.upper().endswith('.INT'))
    for n in ints:
        craft = n[:-4].upper()
        it = parse_int(g, os.path.join(g.cp, n))
        for v in it['views']:
            if v['kind'] == 0:
                continue
            src, mirror = resolve_view(it['views'], v['index'])
            fname = it['views'][src]['name']
            path = g.cp_file(fname + '.LFD') if fname else None
            if not path:
                continue
            im, info = decode_cockpit(g, path, it['views'][src]['rect'], mirror)
            out.append(dict(craft=craft, craft_name=CRAFT_OF.get(craft, craft), view=v['index'],
                            label=v['label'] or fname, file=os.path.basename(path), mirrored=mirror,
                            source_view=src, kind='0x%02x' % v['kind'], rect=v['rect'],
                            y_offset=v['y_offset'], high=v['label'].endswith('HIGH'),
                            image=im, **info))
    return out


def all_cp_lfds(g):
    """Every CP/*.LFD on its own (also the ones no INT references), unmirrored."""
    refs = {}
    for n in os.listdir(g.cp):
        if n.upper().endswith('.INT'):
            it = parse_int(g, os.path.join(g.cp, n))
            for v in it['views']:
                if v['kind'] == 1:
                    refs.setdefault(v['name'].upper(), (n[:-4].upper(), v))
    out = []
    for n in sorted(os.listdir(g.cp)):
        if not n.upper().endswith('.LFD'):
            continue
        base = n[:-4].upper()
        craft, v = refs.get(base, (None, None))
        rect = v['rect'] if v else None
        inferred = False
        if rect is None:  # film-room screens (CAMERA, FILM, CRT): no INT names them
            rect, inferred = infer_rect(os.path.join(g.cp, n)), True
        im, info = decode_cockpit(g, os.path.join(g.cp, n), rect)
        out.append(dict(file=n, craft=craft, label=v['label'] if v else '', rect=rect,
                        rect_inferred=inferred, image=im, **info))
    return out


def infer_rect(path):
    """Viewport of a CP/*.LFD that no INT names: the MASK width is the one whose rows all sum to
    it; the position is where every MASK view pixel falls on PANL colour 0."""
    c = chunks(path)
    m = c['MASK'][1]
    rows, _ = rle_decode(c['PANL'][1])
    for w in range(320, 7, -1):
        p, n, ok = 0, 0, True
        while p < len(m) - 2:
            p += 1
            s = 0
            while s < w and p < len(m):
                v = m[p]
                p += 1
                if v == 0 and p < len(m):
                    v = 256 + m[p]
                    p += 1
                s += v
            if s != w:
                ok = False
                break
            n += 1
        if ok and n:
            break
    else:
        return None
    mr = mask_rows(m, w, n)
    for x0 in range(0, 321 - w):
        for y0 in range(0, len(rows) - n + 1):
            if all(all(c == 0 for c in rows[y0 + yy][x0 + a:x0 + b])
                   for yy, sp in enumerate(mr) for a, b, view in sp if view):
                return [x0, y0, w, n]
    return None


# ----------------------------------------------------------------------------------- PNL

def pnl_sprites(g, path, pal):
    d = open(path, 'rb').read()
    p, out = 0, []
    while p < len(d):
        rows, p2 = rle_decode(d, p)
        if p2 == p:
            break
        out.append(dict(offset=p, rows=rows, image=rows_to_image(rows, pal) if rows else None))
        p = p2
    return out


def sprite_table(g, it, pal):
    """The game's sprite table for a craft: list of (file, index in file, sprite)."""
    table = []
    if g.game == 'xwing':
        parts = g.cp_file('PARTS.PNL')
        for i, s in enumerate(pnl_sprites(g, parts, pal)[:0x6d]):
            table.append(('PARTS.PNL', i, s))
    craft = g.cp_file(it['pnl'] + '.PNL')
    for i, s in enumerate(pnl_sprites(g, craft, pal)[:it['pnl_count']]):
        table.append((os.path.basename(craft), i, s))
    return table


def instrument_preview(g, cockpit_img, it, table, pal, view_index=0):
    """Forward cockpit with every slot's base sprite drawn at its position (first state).
    Generic slots use b4 as transparent key; per-view slots are drawn only for their view."""
    im = cockpit_img.copy()
    xw = g.game == 'xwing'
    for s in it['slots']:
        if s['x'] == 0 and s['y'] == 0:
            continue
        per_view = xw and (0x2e <= s['index'] <= 0x35 or 0x3a <= s['index'] <= 0x49)
        if per_view and s['b4'] != view_index:
            continue
        if s['sprite'] >= len(table):
            continue
        rows = table[s['sprite']][2]['rows']
        key = None if per_view else s['b4']
        for y, r in enumerate(rows):
            for x, c in enumerate(r):
                if c is None or c == key:
                    continue
                X, Y = s['x'] + x, s['y'] + y
                if 0 <= X < im.size[0] and 0 <= Y < im.size[1]:
                    im.putpixel((X, Y), pal.get(c, (255, 0, 255)) + (255,))
    return im


# ----------------------------------------------------------------------------------- BTMP/BMAP

def bitmap_frames(b):
    n = struct.unpack('<H', b[:2])[0]
    offs = struct.unpack('<%dH' % n, b[2:2 + 2 * n])
    out = []
    for o in offs:
        x0, y0, x1, y1 = struct.unpack('<4b', b[o:o + 4])
        flag = b[o + 4]
        p = o + 5
        rows = []
        h = y0 - y1 + 1
        while p + 3 <= len(b) and b[p] != 0xff and len(rows) < h:
            cnt, left, right = b[p], b[p + 1], b[p + 2]
            p += 3
            row = [None] * left
            for k in range(cnt):
                v = b[p + k]
                row += [v >> 4] * ((v & 15) + 1)
            p += cnt
            rows.append(row)
        out.append(dict(x0=x0, y0=y0, x1=x1, y1=y1, flag=flag, rows=rows))
    return out


def species_colour_maps(g):
    """Bitmap resource name -> 16-byte colour map (palette indices), from the species table."""
    names = [(t, n) for t, n, o, l in read_lfd(os.path.join(g.res_dir, _species(g)))]
    maps = {}

    def cmap(ptr):
        o = g.ds + ptr
        return list(g.exe[o:o + 16])

    if g.game == 'xwing':
        # species table: 118 records x 18 bytes at FLIGHT.OVL 0x2ad95 (segment 0x2f1e:0x465 with
        # the overlay loaded at segment 0x48b). +0 alias, +1 flags, +4 size, +14 colour map.
        # Records with flags != 0 and no alias take the next SPECIES.LFD resource in order.
        base = 0x2a930 + 0x465
        it = iter(names)
        for k in range(118):
            r = g.ovl[base + 18 * k:base + 18 * k + 18]
            if r[0] or not r[1]:
                continue
            t, n = next(it, (None, None))
            ptr = struct.unpack('<H', r[14:16])[0]
            if t == 'BTMP' and ptr and n not in maps:
                maps[n] = dict(map=cmap(ptr), ptr=ptr, species=k, size=struct.unpack('<H', r[4:6])[0])
    else:
        # species table at FLIGHT.OVL 0x34e70 (segment 0x3b09, overlay at 0x622), 18-byte records;
        # loaded records (+0 == 3) name their SPECIES.LFD resource in +17 and the colour map in +12.
        base = 0x34e70
        for k in range(161):
            r = g.ovl[base + 18 * k:base + 18 * k + 18]
            if r[0] != 3 or r[17] >= len(names):
                continue
            t, n = names[r[17]]
            ptr = struct.unpack('<H', r[12:14])[0]
            if t == 'BMAP' and ptr and n not in maps:
                maps[n] = dict(map=cmap(ptr), ptr=ptr, species=k, size=struct.unpack('<H', r[4:6])[0])
        # planets: a table of 8 colour map pointers follows the eight planet maps (DS 0x16f8)
        p1 = maps.get('PLANET1', {}).get('ptr')
        if p1:
            tab = g.ds + p1 + 8 * 16
            for i in range(8):
                ptr = struct.unpack('<H', g.exe[tab + 2 * i:tab + 2 * i + 2])[0]
                n = 'PLANET%d' % (i + 1)
                if n not in maps:
                    maps[n] = dict(map=cmap(ptr), ptr=ptr, species=None, size=None)
        # EXPLO08 has no species record of its own; explosions share the fire ramp of EXPLO1
        if 'EXPLO08' not in maps and 'EXPLO1' in maps:
            maps['EXPLO08'] = dict(maps['EXPLO1'], species=None)
    return maps


def _species(g):
    for n in os.listdir(g.res_dir):
        if n.upper() == 'SPECIES.LFD':
            return n
    return 'SPECIES.LFD'


def flight_bitmaps(g):
    path = os.path.join(g.res_dir, _species(g))
    maps = species_colour_maps(g)
    pal = g.flight_pal
    out = []
    seen = {}
    for t, n, o, l in read_lfd(path):
        if t not in ('BTMP', 'BMAP'):
            continue
        seen[n] = seen.get(n, 0) + 1
        b = blob(path, o, l)
        m = maps.get(n)
        cm = m['map'] if m else list(range(0xd0, 0xe0))
        for fi, f in enumerate(bitmap_frames(b)):
            w = max([f['x1'] - f['x0'] + 1] + [len(r) for r in f['rows']])
            h = len(f['rows'])
            im = Image.new('RGBA', (max(w, 1), max(h, 1)), (0, 0, 0, 0))
            px = im.load()
            for y, r in enumerate(f['rows']):
                for x, c in enumerate(r):
                    if c is not None and c != f['flag']:  # nibble == frame byte 4 (0): skipped
                        px[x, y] = pal.get(cm[c], (255, 0, 255)) + (255,)
            out.append(dict(type=t, name=n, dup=seen[n] - 1, frame=fi, frames=struct.unpack('<H', b[:2])[0],
                            x0=f['x0'], y0=f['y0'], x1=f['x1'], y1=f['y1'], size=[w, h],
                            colour_map=cm, colour_map_ptr=m['ptr'] if m else None,
                            species=m['species'] if m else None, world_size=m['size'] if m else None,
                            image=im))
    return out


# ----------------------------------------------------------------------------------- render all

def build_cockpits(game_dir, game, out_dir):
    """Renders cockpit views, cockpit pictures, instrument sprites and flight bitmaps to
    extracted/<game>/cockpit/ and writes cockpits.js (window.LFD_COCKPITS) for cockpits.html."""
    try:
        g = Game(game_dir)
    except (OSError, ValueError, KeyError) as e:
        print('  cockpits not read: %r' % e)
        return None
    if not getattr(g, 'cp', None):
        return None
    data_dir = out_dir
    out_dir = os.path.join(out_dir, 'cockpit')
    os.makedirs(out_dir, exist_ok=True)
    pre = g.game
    meta = dict(game=g.game, views=[], cp_files=[], sprites=[], bitmaps=[])

    def save(im, name):
        im.save(os.path.join(out_dir, name))
        return name

    for v in cockpit_views(g):
        im = v.pop('image')
        v['png'] = save(im, '%s_view_%s_%02d.png' % (pre, v['craft'], v['view']))
        meta['views'].append(v)
    for c in all_cp_lfds(g):
        im = c.pop('image')
        c['png'] = save(im, '%s_cp_%s.png' % (pre, c['file'][:-4].upper()))
        meta['cp_files'].append(c)
    # sprites, per PNL file, with the palette of the craft's first cockpit
    for n in sorted(os.listdir(g.cp)):
        if not n.upper().endswith('.INT'):
            continue
        it = parse_int(g, os.path.join(g.cp, n))
        first = g.cp_file(it['views'][0]['name'] + '.LFD')
        pal = g.palette_for(chunks(first)['PLTT'][1])
        table = sprite_table(g, it, pal)
        craft = n[:-4].upper()
        for gi, (f, i, s) in enumerate(table):
            if s['image'] is None:
                continue
            if f.upper() == 'PARTS.PNL' and craft != 'XWING':
                continue  # PARTS.PNL rendered once (with the X-wing palette)
            nm = '%s_pnl_%s_%03d.png' % (pre, f[:-4].upper(), i)
            save(s['image'], nm)
            meta['sprites'].append(dict(file=f, index=i, table_index=gi, craft=craft,
                                        size=list(s['image'].size), png=nm))
    # files not reachable from an INT (TIE PARTS/CAMERAP, X-Wing CAMERAP)
    done = {(s['file'].upper()) for s in meta['sprites']}
    for n in sorted(os.listdir(g.cp)):
        if n.upper().endswith('.PNL') and n.upper() not in done:
            pal = g.palette_for(chunks(g.cp_file('CAMERA.LFD'))['PLTT'][1]) if g.cp_file('CAMERA.LFD') else g.flight_pal
            for i, s in enumerate(pnl_sprites(g, os.path.join(g.cp, n), pal)):
                if s['image'] is None:
                    continue
                nm = '%s_pnl_%s_%03d.png' % (pre, n[:-4].upper(), i)
                save(s['image'], nm)
                meta['sprites'].append(dict(file=n, index=i, table_index=None, craft=None,
                                            size=list(s['image'].size), png=nm))
    for b in flight_bitmaps(g):
        im = b.pop('image')
        b['png'] = save(im, '%s_bm_%s%s_%02d.png' % (pre, b['name'], '_%d' % b['dup'] if b['dup'] else '', b['frame']))
        meta['bitmaps'].append(b)
    with open(os.path.join(data_dir, 'cockpits.js'), 'w', encoding='utf-8', newline='\n') as fo:
        fo.write('window.LFD_COCKPITS=' + json.dumps(meta, separators=(',', ':')) + ';')
    return meta



# FORMAT NOTES (code locations, file offsets)
# X-Wing FLIGHT.OVL (overlay loaded at segment 0x48b: file = (seg - 0x48b) * 16 + off; game DS =
# XWING.EXE DGROUP = file 0x3b470):
#   0x1abb7  PANL-RLE draw (args: far ptr, x, y, key, mirror; mirror = std, x starts at 319)
#   0x30ae0  reads <craft>.INT: 20 x 30 bytes -> DS:0xda1a, 75 x 6 -> DS:0xddfa, 11 -> DS:0xdcaa
#   0x30ab0  loads PARTS.PNL as sprites 0..0x6c; 0x30c7a loads <pnl>.PNL from 0x6d, count = a + b
#   0x30ef8  loads CP/<name>.LFD (3 chunks; PLTT bytes >> 2 into the DAC copy, first/last skipped)
#   0x30bb4  view switch: kind >= 0xc0 mirror, >= 0x80 reference; PLTT 0..63 set, PANL drawn with
#            key 0xfd, MASK converted by 0x31170 (mirrored: runs reversed, start sign flipped)
#   0x30942  generic slot draw: sprite[slot.sprite + state] at (x, y), key = slot.b4
#   0x307f6 / 0x30882  per-view slots 0x2e.. / 0x3a.. (b4 = view index; damage bits craft+0x9a/0x9c)
#   0x232aa  BTMP frame draw (header s8 x0,y0,x1,y1, flag; scale 0x100 = 1:1),
#   0x23282  builds the 16-entry colour table from the species colour map (0x80..0x87 = base + n)
#   0x3c58   species loader (SPECIES.LFD -> 18-byte records at segment 0x2f1e:0x465)
# TIE FLIGHT.OVL (overlay at segment 0x622; DS = TIE.EXE file 0x54430):
#   0x21d87  PANL-RLE draw (same code), 0x21e3e = same but one solid colour
#   0x4b1c8  reads <craft>.INT: 28 x 36 -> DS:0xdee0, 95 x 6 -> DS:0xe3a8, 11 -> DS:0xe312
#   0x4b372  loads <pnl>.PNL from index 0, count = a + b
#   species table segment 0x3b09 (file 0x34e70), colour maps at DS 0x15e8.., planet map table DS 0x16f8
