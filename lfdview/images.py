"""Image formats (PLTT palettes, DELT pictures, ANIM animations) and PNG output."""
import os
import struct

from PIL import Image

from .lfd import blob


def parse_pltt(b):
    s, e = b[0], b[1]
    pal = {}
    for i in range(s, e + 1):
        o = 2 + (i - s) * 3
        if o + 3 > len(b):
            break
        pal[i] = tuple(b[o:o + 3])
    return pal


def delt_paint(b):
    """DELT: {(x, y): colour index}"""
    px = {}
    p = 8
    while p + 6 <= len(b):
        size, x, y = struct.unpack('<HHH', b[p:p + 6])
        p += 6
        n = size >> 1
        if size == 0:
            break
        if size & 1:
            cnt = 0
            while cnt < n and p < len(b):
                c = b[p]
                p += 1
                k = c >> 1
                if c & 1:
                    v = b[p]
                    p += 1
                    for _ in range(k):
                        px[(x + cnt, y)] = v
                        cnt += 1
                else:
                    for _ in range(k):
                        px[(x + cnt, y)] = b[p]
                        p += 1
                        cnt += 1
        else:
            for i in range(n):
                px[(x + i, y)] = b[p]
                p += 1
    return px


def parse_anim(b):
    cnt = struct.unpack('<H', b[:2])[0]
    p = 2
    frames = []
    for _ in range(cnt):
        if p + 4 > len(b):
            break
        sz = struct.unpack('<I', b[p:p + 4])[0]
        p += 4
        frames.append(b[p:p + sz])
        p += sz
    return frames


def sprite_frames(t, b):
    if t == 'DELT':
        return [delt_paint(b)]
    return [delt_paint(fr) for fr in parse_anim(b)]


def smoothness(pxs, pal):
    """Mean colour difference of neighbouring pixels. The smaller, the better the palette fits."""
    tot = n = 0
    for px in pxs:
        for (x, y), v in px.items():
            w = px.get((x + 1, y))
            if w is None:
                continue
            a, c = pal.get(v), pal.get(w)
            n += 1
            if a is None or c is None:
                tot += 765
            else:
                tot += abs(a[0] - c[0]) + abs(a[1] - c[1]) + abs(a[2] - c[2])
    return tot / n if n else 0


def render_pngs(pxs, pal):
    xs = [k[0] for p in pxs for k in p]
    ys = [k[1] for p in pxs for k in p]
    if not xs:
        return None
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    w, h = x1 - x0 + 1, y1 - y0 + 1
    ims = []
    for px in pxs:
        im = Image.new('RGBA', (w, h), (0, 0, 0, 0))
        pp = im.load()
        for (x, y), v in px.items():
            pp[x - x0, y - y0] = pal.get(v, (255, 0, 255)) + (255,)
        ims.append(im)
    return ims


def build_images(res, lfd, out_dir):
    f, ents = res.entries[lfd]
    pals = [(nm, parse_pltt(blob(f, off, l))) for t, nm, off, l in ents if t == 'PLTT']
    manifest = []
    for t, nm, off, l in ents:
        if t not in ('DELT', 'ANIM'):
            continue
        try:
            pxs = sprite_frames(t, blob(f, off, l))
            best = None
            for pn, pp in (pals or [(None, {})]):
                cand = dict(res.std)
                cand.update(pp)
                sc = smoothness(pxs, cand)
                if best is None or sc < best[0] - 1e-9:
                    best = (sc, cand)
            ims = render_pngs(pxs, best[1])
        except Exception as e:  # skip broken entries
            print('  error in %s/%s: %r' % (lfd, nm, e))
            continue
        if not ims:
            continue
        d = os.path.join(out_dir, 'img', lfd)
        os.makedirs(d, exist_ok=True)
        files = []
        for i, im in enumerate(ims):
            fn = '%s.png' % nm if t == 'DELT' else '%s_%02d.png' % (nm, i)
            im.save(os.path.join(d, fn))
            files.append('%s/img/%s/%s' % (res.prefix, lfd, fn))
        manifest.append(dict(l=lfd, n=nm, t=t, w=ims[0].width, h=ims[0].height, f=files))
    return manifest
