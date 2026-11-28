"""3D models (X-Wing CRFT, TIE Fighter SHIP): meshes, surface markings, shading tables, OBJ export."""
import json
import math
import os
import struct

from PIL import Image, ImageDraw

from .games import GAMES
from .lfd import blob, find_file


# --------------------------------------------------------------------------
# 3D models (X-Wing: CRFT)
#
# CRFT:  u16 size, u16 component count, u16 offset per component (relative to the offset field)
# component: list of detail levels (u32 max. distance, u16 offset relative to this record),
#            ends with distance 0x7FFFFFFF
# mesh:  u8 type, u8 ?, u8 vertex count, u8 edge count, u8 face count, u8 colour per face,
#        bounding box (6 x s16), vertices (3 x s16; 0x7Fnn = same coordinate as vertex nn/2
#        places back), per face: normal (3 x s16) + u16 offset to its data (relative to this record)
# face:  u8 n (bit 7 = double-sided), n x (vertex, edge), then the first pair and vertex again;
#        n = 2 is a line: u8 n, u16 ?, vertex, vertex, edge, 2 bytes
# Coordinates: x right, y forward is negative, z up. Stored face/vertex normals point inwards.
# --------------------------------------------------------------------------
def _s16(b, p):
    return struct.unpack('<h', b[p:p + 2])[0]


def parse_mesh(b, p, normals=False):
    """normals: TIE Fighter meshes may carry a vertex normal block (6 bytes per vertex) after
    the vertices; None = detect (try with, then without)."""
    if normals is None:
        try:
            return parse_mesh(b, p, True)
        except (ValueError, IndexError, struct.error):
            return parse_mesh(b, p, False)
    nv, nf = b[p + 2], b[p + 4]
    q = p + 5
    colors = list(b[q:q + nf])
    q += nf + 12  # colours, bounding box
    verts = []
    for i in range(nv):
        v = []
        for k in range(3):
            raw = struct.unpack('<H', b[q:q + 2])[0]
            if raw & 0xff00 == 0x7f00:
                back = (raw & 0xff) // 2
                if not 0 < back <= i:
                    raise ValueError('bad vertex reference')
                v.append(verts[i - back][k])
            else:
                v.append(_s16(b, q))
            q += 2
        verts.append(v)
    vnorms = None
    if normals:  # vertex normals (TIE Fighter, used for smooth shading)
        vnorms = [[-_s16(b, q + 6 * i + 2 * k) for k in range(3)] for i in range(nv)]
        q += 6 * nv
    faces = []
    for i in range(nf):
        rec = q + 8 * i
        # stored normals point inwards:
        # negate them so they point outwards
        nrm = [-_s16(b, rec + 2 * k) for k in range(3)]
        fp = rec + struct.unpack('<H', b[rec + 6:rec + 8])[0]
        if fp >= len(b):
            raise ValueError('face offset out of range')
        n = b[fp] & 0x0f  # upper bits are flags; bit 7 = double-sided
        if n == 2:
            vs = [b[fp + 3], b[fp + 4]]
        elif n >= 3:
            vs = [b[fp + 1 + 2 * j] for j in range(n)]
        else:
            raise ValueError('face with %d vertices' % n)
        if any(v >= nv for v in vs):
            raise ValueError('face refers to vertex %d of %d' % (max(vs), nv))
        # bit 7: double-sided; bit 6 (TIE Fighter): smooth (Gouraud from the vertex normals)
        faces.append(dict(v=vs, n=nrm, c=colors[i], d=b[fp] >> 7, s=b[fp] >> 6 & 1))
    try:
        for fi, mk in parse_markings(b, p, q, verts, vnorms):
            faces[fi].setdefault('mk', []).append(mk)
    except (ValueError, IndexError, struct.error):
        pass  # no readable marking table: the faces alone are still valid
    return verts, faces, vnorms


# Surface markings (stripes, canopies, panels, team colours), decoded from the flight engines
# (X-Wing FLIGHT.OVL 0x1d846, TIE Fighter FLIGHT.OVL 0x248dc; the same layout in both games).
# After the face data (each face 2n+4 bytes, a line 8) mesh types with bit 1 set (0x82/0x83)
# have a BSP tree of nf 3-byte nodes (face, u16 offset); then the marking table:
#   s16 count, count x (u8 face, u16 offset relative to the entry) -> record:
#   u8 k, k colour bytes, k elements: [ff + u32 depth cutoff], u8 n (2 = line,
#   3..16 = polygon, > 16 = thick line with 2 points), n points of 3 bytes (a, u, w).
# A point lies on its face: corner P = face data byte a (a is even), A = the corner before it,
# B = the corner after it; point = P + u/32 (A - P) + w/32 (B - P).
# The engines draw no pixels of their own for a marking: element j recolours the spans of its face
# where an even-odd fill of its outline (in stored order) covers them, later elements on top. So a
# marking is clipped to its face, a self-crossing outline leaves holes, and it shows only where
# its face is visible. Thick lines: w = n - 16 camera units wide (camera = model / 2 in both games,
# so 2w model units; projection 256 / depth), centred; thin lines are 1 pixel.
# Depth cutoff: once the camera depth of the face's first vertex exceeds the u32, this element and
# the rest of the record are skipped (in camera units like the detail-level distances); the
# shipped models use it 14 times in X-Wing (CONTAIN, TRENCH9), 10 times in TIE Fighter, to drop
# details far away; the viewer shows the close-up view, where everything is drawn.
# Colours: see marking_row().
def _sub(a, b):
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _unit(a):
    ln = math.sqrt(_dot(a, a)) or 1.0
    return [t / ln for t in a]


def _seg_x(e, y):
    (x0, y0), (x1, y1) = e
    return x0 + (x1 - x0) * (y - y0) / (y1 - y0)


def _clip_convex(poly, clip):
    """Sutherland-Hodgman: poly clipped to the convex polygon clip (counter-clockwise)."""
    out = poly
    for i in range(len(clip)):
        (ax, ay), (bx, by) = clip[i], clip[(i + 1) % len(clip)]
        side = lambda p: (bx - ax) * (p[1] - ay) - (by - ay) * (p[0] - ax)
        src, out = out, []
        for k in range(len(src)):
            p, q = src[k], src[(k + 1) % len(src)]
            sp, sq = side(p), side(q)
            if sp >= 0:
                out.append(p)
            if (sp >= 0) != (sq >= 0):
                t = sp / (sp - sq)
                out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
        if len(out) < 3:
            return []
    return out


def _area2(poly):
    return sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1]
               for i in range(len(poly)))


def _evenodd_regions(poly):
    """Even-odd fill of a (possibly self-crossing) outline as trapezoids between event lines."""
    n = len(poly)
    edges = [(poly[i], poly[(i + 1) % n]) for i in range(n) if poly[i][1] != poly[(i + 1) % n][1]]
    edges = [e if e[0][1] < e[1][1] else (e[1], e[0]) for e in edges]
    ys = {p[1] for p in poly}
    for i in range(len(edges)):
        for k in range(i + 1, len(edges)):
            (p, q), (r, s) = edges[i], edges[k]
            d = (q[0] - p[0]) * (s[1] - r[1]) - (q[1] - p[1]) * (s[0] - r[0])
            if d:
                t = ((r[0] - p[0]) * (s[1] - r[1]) - (r[1] - p[1]) * (s[0] - r[0])) / d
                v = ((r[0] - p[0]) * (q[1] - p[1]) - (r[1] - p[1]) * (q[0] - p[0])) / d
                if 0 < t < 1 and 0 < v < 1:
                    ys.add(p[1] + t * (q[1] - p[1]))
    ys = sorted(ys)
    out = []
    for y0, y1 in zip(ys, ys[1:]):
        if y1 - y0 < 1e-9:
            continue
        ym = (y0 + y1) / 2
        act = sorted((e for e in edges if e[0][1] <= y0 and e[1][1] >= y1), key=lambda e: _seg_x(e, ym))
        for a, c in zip(act[0::2], act[1::2]):
            out.append([(_seg_x(a, y0), y0), (_seg_x(c, y0), y0), (_seg_x(c, y1), y1), (_seg_x(a, y1), y1)])
    return out


def _marking_tris(face3d, pts3d, width):
    """Triangles (3D points, 3 per triangle) of one marking element on its face, filled and
    clipped like the engines do it."""
    nrm = [0.0, 0.0, 0.0]  # Newell normal of the face
    for i in range(len(face3d)):
        p, q = face3d[i], face3d[(i + 1) % len(face3d)]
        nrm = [nrm[0] + (p[1] - q[1]) * (p[2] + q[2]), nrm[1] + (p[2] - q[2]) * (p[0] + q[0]),
               nrm[2] + (p[0] - q[0]) * (p[1] + q[1])]
    nrm = _unit(nrm)
    o = face3d[0]
    e1 = _unit(max((_sub(q, o) for q in face3d[1:]), key=lambda v: _dot(v, v)))
    e2 = _cross(nrm, e1)

    def to2(p):
        d = _sub(p, o)
        return (_dot(d, e1), _dot(d, e2))

    face = [to2(p) for p in face3d]
    if _area2(face) < 0:
        face.reverse()
    poly = [to2(p) for p in pts3d]
    if width:  # thick line -> rectangle in the face plane
        (ax, ay), (bx, by) = poly
        dl = math.hypot(bx - ax, by - ay) or 1.0
        px, py = -(by - ay) / dl * width / 2, (bx - ax) / dl * width / 2
        poly = [(ax + px, ay + py), (bx + px, by + py), (bx - px, by - py), (ax - px, ay - py)]
    # common case: a convex outline inside the face -> keep it as it is
    if _is_convex(poly) and abs(_area2(poly)) > 1e-6 and all(_inside(p, face) for p in poly):
        regions = [poly]
    else:
        regions = []
        for reg in _evenodd_regions(poly):
            if _area2(reg) < 0:
                reg.reverse()
            c = _clip_convex(reg, face)
            if len(c) >= 3 and abs(_area2(c)) > 1e-6:
                regions.append(c)
    out = []
    for c in regions:
        for k in range(1, len(c) - 1):
            for x_, y_ in (c[0], c[k], c[k + 1]):
                out.append([round(o[i] + x_ * e1[i] + y_ * e2[i], 2) for i in range(3)])
    return out


def _is_convex(poly):
    s = 0
    for i in range(len(poly)):
        a, b, c = poly[i], poly[(i + 1) % len(poly)], poly[(i + 2) % len(poly)]
        z = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
        if z:
            if s and (z > 0) != (s > 0):
                return False
            s = z
    return True


def _inside(p, face):
    """p inside or on the counter-clockwise convex polygon face (small tolerance)."""
    for i in range(len(face)):
        (ax, ay), (bx, by) = face[i], face[(i + 1) % len(face)]
        ln = math.hypot(bx - ax, by - ay) or 1.0
        if ((bx - ax) * (p[1] - ay) - (by - ay) * (p[0] - ax)) / ln < -0.01:
            return False
    return True


def _interp_normals(face3d, fnorm, pts):
    """Vertex normals at points of a face: linear in the plane through 3 of its corners."""
    best = None
    for i in range(1, len(face3d) - 1):
        a = _cross(_sub(face3d[i], face3d[0]), _sub(face3d[i + 1], face3d[0]))
        if best is None or _dot(a, a) > best[0]:
            best = (_dot(a, a), i)
    i = best[1]
    p0, p1, p2 = face3d[0], face3d[i], face3d[i + 1]
    n0, n1, n2 = fnorm[0], fnorm[i], fnorm[i + 1]
    nn = _cross(_sub(p1, p0), _sub(p2, p0))
    den = _dot(nn, nn) or 1.0
    out = []
    for p in pts:
        l1 = _dot(_cross(_sub(p, p0), _sub(p2, p0)), nn) / den
        l2 = _dot(_cross(_sub(p1, p0), _sub(p, p0)), nn) / den
        l0 = 1 - l1 - l2
        out.append([round(l0 * n0[k] + l1 * n1[k] + l2 * n2[k], 1) for k in range(3)])
    return out


def parse_markings(b, mp, recs, verts, vnorms=None):
    """-> [(face, dict(c=colour byte, j=element index, t=triangle points | l=line points, vn))]"""
    nf = b[mp + 4]
    p = 0  # end of the face data (TIE Fighter does not always store it in face order)
    for i in range(nf):
        fp = recs + 8 * i + struct.unpack('<H', b[recs + 8 * i + 6:recs + 8 * i + 8])[0]
        n = b[fp] & 0x0f  # TIE Fighter sets more flag bits than X-Wing
        p = max(p, fp + (8 if n == 2 else 2 * n + 4))
    t = p + (3 * nf if b[mp] & 2 else 0)
    cnt = _s16(b, t)
    if cnt <= 0:
        return []
    if cnt > nf:
        raise ValueError('bad marking count')
    out = []
    for i in range(cnt):
        e = t + 2 + 3 * i
        face = b[e]
        r = e + struct.unpack('<H', b[e + 1:e + 3])[0]
        if face >= nf or r >= len(b):
            raise ValueError('bad marking entry')
        rec = recs + 8 * face
        fd = rec + struct.unpack('<H', b[rec + 6:rec + 8])[0] + 1  # v0 e0 v1 e1 .. v0 e0 v1
        nfv = b[fd - 1] & 0x0f
        if nfv < 3:
            raise ValueError('marking on a line')
        fidx = [b[fd + 2 * m] for m in range(nfv)]
        face3d = [verts[v] for v in fidx]
        k = b[r]
        if not 0 < k <= 16:
            raise ValueError('bad marking record')
        cols, p = b[r + 1:r + 1 + k], r + 1 + k
        for j in range(k):
            if b[p] == 0xff:  # depth cutoff, see above
                p += 5
            n, width = b[p], 0
            p += 1
            if n > 0x10:
                width, n = 2 * (n - 0x10), 2  # model units
            if n < 2:
                raise ValueError('bad marking element')
            pts = []
            for _ in range(n):
                a, u, w = b[p:p + 3]
                p += 3
                if a & 1 or not 2 <= a <= 2 * nfv or u > 32 or w > 32:
                    raise ValueError('bad marking point')
                P, A, B = verts[b[fd + a]], verts[b[fd + a - 2]], verts[b[fd + a + 2]]
                pts.append([P[x] + u / 32 * (A[x] - P[x]) + w / 32 * (B[x] - P[x]) for x in range(3)])
            mk = dict(c=cols[j], j=j)
            if n == 2 and not width:
                mk['l'] = [[round(t_, 2) for t_ in q] for q in pts]
            else:
                mk['t'] = _marking_tris(face3d, pts, width)
                if not mk['t']:
                    continue
            if vnorms:
                mk['vn'] = _interp_normals(face3d, [vnorms[v] for v in fidx], mk.get('t') or mk['l'])
            out.append((face, mk))
    return out


def parse_ship(b):
    """TIE Fighter SHIP: the header before the meshes (hit zones, hardpoints ...) is not decoded.
    The detail-level lists have the CRFT layout, so they are located directly: runs of records
    (u32 distance ascending, u16 offset to a valid mesh) ending with distance 0x7FFFFFFF."""
    comps = []
    for p in range(0, len(b) - 5):
        if b[p:p + 4] != b'\xff\xff\xff\x7f':
            continue
        start = p
        while start >= 6:
            d = struct.unpack('<I', b[start - 6:start - 2])[0]
            if 0 < d < struct.unpack('<I', b[start:start + 4])[0]:
                start -= 6
            else:
                break
        lods = []
        for r_ in range(start, p + 6, 6):
            d = struct.unpack('<I', b[r_:r_ + 4])[0]
            mp = r_ + struct.unpack('<H', b[r_ + 4:r_ + 6])[0]
            try:
                if mp + 5 >= len(b) or b[mp] & 0xfc != 0x80:
                    raise ValueError('no mesh header')
                verts, faces, vn = parse_mesh(b, mp, None)
                lods.append(dict(dist=d, verts=verts, faces=faces, vn=vn))
            except (ValueError, IndexError, struct.error):
                lods = []  # earlier records were not part of this list
                if r_ == p:
                    break
        if lods and lods[-1]['dist'] == 0x7fffffff:
            comps.append(lods)
    if not comps:
        raise ValueError('no meshes found')
    return comps


def parse_crft(b):
    comps = []
    for c in range(struct.unpack('<H', b[2:4])[0]):
        ep = 4 + 2 * c
        p = ep + struct.unpack('<H', b[ep:ep + 2])[0]
        lods = []
        while True:
            dist = struct.unpack('<I', b[p:p + 4])[0]
            verts, faces, vn = parse_mesh(b, p + struct.unpack('<H', b[p + 4:p + 6])[0])
            lods.append(dict(dist=dist, verts=verts, faces=faces, vn=vn))
            p += 6
            if dist == 0x7fffffff:
                break
        comps.append(lods)
    return comps


def find_shade_table(ob):
    """Start of the shading table: first row begins with palette index 64, and at least 20
    rows of 16 non-decreasing indices follow."""
    def ramp(o):
        row = ob[o:o + 16]
        return len(row) == 16 and row[0] >= 16 and all(row[i] <= row[i + 1] for i in range(15))
    o = ob.find(b'\x40')
    while o >= 0:
        if all(ramp(o + 16 * k) for k in range(20)):
            return o
        o = ob.find(b'\x40', o + 1)
    return -1


def _flight_tables(res, dirs):
    """(palette dict, FLIGHT.OVL bytes, shade table offset) or None."""
    pac, ovl = find_file(dirs, 'VGA.PAC'), find_file(dirs, 'FLIGHT.OVL')
    if not pac or not ovl:
        return None
    pal = dict(res.std)
    pb = open(pac, 'rb').read()
    for i in range(min(192, len(pb) // 3)):
        pal[64 + i] = tuple(v * 4 for v in pb[i * 3:i * 3 + 3])
    ob = open(ovl, 'rb').read()
    t0 = find_shade_table(ob)
    return (pal, ob, t0) if t0 >= 0 else None


MARK_LIT = 4 * 49  # first of 256 constant rows (literal palette index), see flight_shades


def _hex_rows(pal, idx_rows):
    """Shade rows of palette indices -> 4 blocks (0..3 steps lighter) of '#rrggbb' rows."""
    return [['#%02x%02x%02x' % pal.get(max(0, i - d), (255, 0, 255)) for i in row]
            for d in range(4) for row in idx_rows]


def flight_shades(res, dirs):
    """Colour id -> 16 shades (brightest first) as '#rrggbb', from the flight palette (VGA.PAC
    for indices 64..255) and the shading table in FLIGHT.OVL.
    Rows 0..48: colour ids (id c uses table row c - 1; 0 is never used). Then 3 more blocks of 49
    for markings whose colour subtracts 1..3 from the palette index (lighter): row = id + 49 * step.
    Then 256 constant rows (MARK_LIT + palette index) for markings with a literal palette colour."""
    t = _flight_tables(res, dirs)
    if not t:
        return None
    pal, ob, t0 = t
    idx = [ob[t0 + 16 * k:t0 + 16 * k + 16] for k in range(48)]
    rows = _hex_rows(pal, [idx[0]] + idx)
    return rows + [['#%02x%02x%02x' % pal.get(i, (255, 0, 255))] * 16 for i in range(256)]


def flight_extras(res, dirs, game):
    """Runtime colours of the flight engine, for the viewer:
    team: colour id 14 (stripes) is replaced per craft by one of three ramps (red, gold, blue),
          stored in FLIGHT.OVL at a fixed distance from the shading table;
    cycle: palette slots the game animates (TIE Fighter 248-250: green, red, blue lights)."""
    t = _flight_tables(res, dirs)
    cfg = GAMES[game]
    out = {}
    if not t:
        return out
    pal, ob, t0 = t
    if cfg.get('team_rows'):
        o = t0 + cfg['team_rows']
        rows = [ob[o + 16 * k:o + 16 * k + 16] for k in range(3)]
        if all(len(r) == 16 and r[0] >= 64 and list(r) == sorted(r) for r in rows):
            out['team'] = [_hex_rows(pal, [r]) for r in rows]  # [team][step] -> row
    if cfg.get('cycle'):
        exe, off, first, phases = cfg['cycle']
        path = find_file(dirs, exe)
        if path:
            eb = open(path, 'rb').read()[off:off + 9 * phases]
            idx = [ob[t0 + 16 * k] for k in range(48)]
            if len(eb) == 9 * phases:
                ids = {first + s_: [c + 1 for c in range(48) if idx[c] == first + s_
                                    and len(set(ob[t0 + 16 * c:t0 + 16 * c + 16])) == 1]
                       for s_ in range(3)}
                out['cycle'] = dict(hz=cfg['cycle_hz'], slots=[
                    dict(ids=ids[first + s_], colours=['#%02x%02x%02x' % tuple(
                        v * 4 for v in eb[9 * ph + 3 * s_:9 * ph + 3 * s_ + 3]) for ph in range(phases)])
                    for s_ in range(3) if ids[first + s_]])
    return out


def marking_row(game, c, face):
    """Shade row of a marking colour byte c (see flight_shades).
    X-Wing (FLIGHT.OVL 0x1dad0): id = bits 0-4, bits 5-7 = palette index minus that many.
    TIE Fighter (0x24b90): id = bits 0-5, bits 6-7 = palette index minus that many on flat faces;
    on smooth faces the marking is shaded like the face, and c >= 0x40 is a literal palette index."""
    if game == 'tie':
        if face.get('s'):
            return MARK_LIT + c if c >= 0x40 else c & 0x3f
        return (c & 0x3f) + 49 * (c >> 6)
    return (c & 0x1f) + 49 * min(3, c >> 5)


def render_model_png(comps, shades, path, size=(480, 300)):
    """Flat-shaded still image of detail level 0 (start page poster)."""
    w, h = size
    cy, sy, cp, sp = math.cos(0.6), math.sin(0.6), math.cos(-0.45), math.sin(-0.45)

    def rot(v):
        v = (v[0], v[1], -v[2])  # z up in the model, screen y points down
        xa = v[0] * cy - v[1] * sy
        ya = v[0] * sy + v[1] * cy
        return xa, ya * cp - v[2] * sp, ya * sp + v[2] * cp  # screen x, depth, screen y

    polys, pts = [], []
    for lods in comps:
        lod = lods[0]
        P = [rot(v) for v in lod['verts']]
        pts += P
        for f in lod['faces']:
            vs = [P[i] for i in f['v']]
            polys.append((sum(p[1] for p in vs) / len(vs), len(polys), vs, f, None))
            for mk in f.get('mk', []):  # drawn on top of their face
                mpts = mk.get('t') or mk['l']
                step = 2 if 'l' in mk else 3
                for k in range(0, len(mpts), step):
                    polys.append((polys[-1][0], len(polys), [rot(v) for v in mpts[k:k + step]], f, mk))
    xs, zs = [p[0] for p in pts], [p[2] for p in pts]
    s = 0.86 * min(w / (max(xs) - min(xs) + 1), h / (max(zs) - min(zs) + 1))
    mx, mz = (max(xs) + min(xs)) / 2, (max(zs) + min(zs)) / 2
    im = Image.new('RGB', size, (11, 15, 20))
    dr = ImageDraw.Draw(im)
    light = (0.45, -0.45, -0.77)
    for _, _, vs, f, mk in sorted(polys, key=lambda t: (-t[0], t[1])):
        xy = [(w / 2 + (p[0] - mx) * s, h / 2 + (p[2] - mz) * s) for p in vs]
        ramp = shades[(f['c'] & 0x7f) % 49]
        if mk:
            ramp = shades[mk['r']]
        if len(f['v']) == 2:
            dr.line(xy, fill=ramp[3])
            continue
        n = rot(f['n'])
        if n[1] > 0:
            if not f['d']:
                continue
            n = tuple(-t for t in n)
        ln = math.sqrt(sum(t * t for t in n)) or 1
        lit = 0.2 + 0.8 * max(0.0, -sum(n[i] / ln * light[i] for i in range(3)))
        col = ramp[min(15, int((1 - lit) * 16))]
        if len(xy) == 2:  # thin line marking
            dr.line(xy, fill=col)
        else:
            dr.polygon(xy, fill=col)
    im.save(path)


def write_obj(comps, shades, name, out_dir):
    """Detail level 0 as Wavefront OBJ + MTL (y up, 1/100 of the game units, nose towards +z).
    Markings are extra faces lifted slightly off their face (material m<colour byte>)."""
    faces = [f for lods in comps for f in lods[0]['faces']]
    mats = {'c%d' % (f['c'] & 0x7f): (f['c'] & 0x7f) % 49 for f in faces}
    mats.update({'m%d' % mk['r']: mk['r'] for f in faces for mk in f.get('mk', [])})
    with open(os.path.join(out_dir, name + '.mtl'), 'w') as fo:
        for m, row in sorted(mats.items()):
            r_, g_, b_ = (int(shades[row][3][i:i + 2], 16) / 255 for i in (1, 3, 5))
            fo.write('newmtl %s\nKd %.3f %.3f %.3f\n\n' % (m, r_, g_, b_))
    lines = ['# %s - extracted with LFD Viewer' % name, 'mtllib %s.mtl' % name]
    out = lambda x_, y_, z_: 'v %.2f %.2f %.2f' % (x_ / 100, z_ / 100, -y_ / 100)
    base = 1
    for ci, lods in enumerate(comps):
        lod = lods[0]
        lines.append('o %s_part%d' % (name, ci))
        lines += [out(*v) for v in lod['verts']]
        n_v = len(lod['verts'])
        body, marks = [], []
        cur = None
        for f in lod['faces']:
            if 'c%d' % (f['c'] & 0x7f) != cur:
                cur = 'c%d' % (f['c'] & 0x7f)
                body.append('usemtl ' + cur)
            body.append(('l ' if len(f['v']) == 2 else 'f ') + ' '.join(str(base + v) for v in f['v']))
            ln = math.sqrt(sum(t * t for t in f['n'])) or 1
            for mk in f.get('mk', []):
                marks.append('usemtl m%d' % mk['r'])
                pts, step = (mk['t'], 3) if 't' in mk else (mk['l'], 2)
                lift = 0.5 + 0.2 * mk['j']  # later elements lie on top
                for p in pts:
                    lines.append(out(*(p[i] + lift * f['n'][i] / ln for i in range(3))))
                for k in range(0, len(pts), step):
                    marks.append(('l ' if step == 2 else 'f ') +
                                 ' '.join(str(base + n_v + k + m) for m in range(step)))
                n_v += len(pts)
        lines += body + marks
        base += n_v
    with open(os.path.join(out_dir, name + '.obj'), 'w') as fo:
        fo.write('\n'.join(lines) + '\n')


def face_json(fc):
    """[colour, flags (1 double-sided, 2 smooth), vertex indices, normal(, markings)]
    marking: [shade row, element index, points (triangles, or a line if the 5th entry is 1),
    vertex normals or 0, 0|1]"""
    out = [fc['c'], fc['d'] | fc['s'] << 1, fc['v'], fc['n']]
    if fc.get('mk'):
        out.append([[mk['r'], mk['j'], mk.get('t') or mk['l'], mk.get('vn') or 0, int('l' in mk)]
                    for mk in fc['mk']])
    return out


def build_models(res, out_dir, dirs, poster_name=None):
    shades = flight_shades(res, dirs)
    models = []
    for (t, _), lst in sorted(res.index.items()):
        if t not in ('CRFT', 'SHIP'):
            continue
        lfd, f, off, l, name = lst[0]
        try:
            comps = (parse_crft if t == 'CRFT' else parse_ship)(blob(f, off, l))
        except Exception as e:  # malformed entry
            print('  error in model %s: %r' % (name, e))
            continue
        for lods in comps:
            for lod in lods:
                for fc in lod['faces']:
                    for mk in fc.get('mk', []):
                        mk['r'] = marking_row(res.game, mk['c'], fc)
        models.append(dict(n=name, l=lfd, parts=[[dict(d=lod['dist'], v=lod['verts'],
                           f=[face_json(fc) for fc in lod['faces']],
                           **({'vn': lod['vn']} if lod['vn'] else {})) for lod in lods]
                           for lods in comps]))
        if shades:
            od = os.path.join(out_dir, 'models', 'obj')
            os.makedirs(od, exist_ok=True)
            write_obj(comps, shades, name, od)
            if name == poster_name:
                render_model_png(comps, shades, os.path.join(out_dir, 'poster-models.png'))
    if models:
        os.makedirs(os.path.join(out_dir, 'models'), exist_ok=True)
        with open(os.path.join(out_dir, 'models', 'index.js'), 'w', encoding='utf-8') as fo:
            extra = flight_extras(res, dirs, res.game)
            fo.write('window.LFD_MODELS=' + json.dumps(dict(shades=shades, models=models, **extra),
                                                       separators=(',', ':')) + ';')
    return models
