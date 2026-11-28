"""Digital sounds: Creative VOC data from BLAS / VOIC entries, written as WAV."""
import base64
import json
import os
import struct
import wave

from .games import GAMES
from .lfd import blob

# Sounds: Creative VOC data. X-Wing wraps it in an 'SBL ' container (BLAS),
# TIE Fighter stores plain VOC files (VOIC).
# --------------------------------------------------------------------------
SOUND_TYPES = ('BLAS', 'VOIC')


def voc_blocks(b, q, end):
    """Decodes VOC blocks from b[q:end] -> (sample rate, 8-bit unsigned PCM)."""
    pcm, rate = bytearray(), None
    while q + 4 <= end and b[q] != 0:
        bt = b[q]
        bl = b[q + 1] | b[q + 2] << 8 | b[q + 3] << 16
        if bt == 1:  # sound data: time constant, codec (0 = 8-bit PCM), samples
            rate = rate or round(1000000 / (256 - b[q + 4]))
            if b[q + 5] == 0:
                pcm += b[q + 6:q + 4 + bl]
        elif bt == 2:  # continuation
            pcm += b[q + 4:q + 4 + bl]
        q += 4 + bl
    return (rate or 11025), bytes(pcm)


def parse_sound(b):
    """BLAS or VOIC entry -> (sample rate, 8-bit unsigned PCM) or None."""
    if b[:19] == b'Creative Voice File':
        hdr = struct.unpack('<H', b[20:22])[0]
        return voc_blocks(b, hdr, len(b))
    if b[:4] == b'SBL ':
        p = 8
        while p + 8 <= len(b):
            ct = b[p:p + 4]
            cl = struct.unpack('>I', b[p + 4:p + 8])[0]
            if ct == b'WVdt':
                return voc_blocks(b, p + 8, min(len(b), p + 8 + cl))
            p += 8 + cl
    return None


def sound_file(res, name):
    """Path of the WAV file for a sound name (as seen from the pages) or None."""
    pref = GAMES[res.game].get('sound_pref', ())
    c = [e for t in SOUND_TYPES for e in res.index.get((t, name.lower()), [])]
    if not c:
        return None
    c.sort(key=lambda e: pref.index(e[0]) if e[0] in pref else 99)
    return '%s/sound/%s/%s.wav' % (res.prefix, c[0][0], c[0][4])


def build_sounds(res, out_dir):
    manifest = []
    for (t, _), lst in sorted(res.index.items()):
        if t not in SOUND_TYPES:
            continue
        for lfd, f, off, l, nm in lst:
            r = parse_sound(blob(f, off, l))
            if not r:
                continue
            rate, pcm = r
            if len(pcm) % 2:  # RIFF requires an even data length
                pcm += b'\x80'
            d = os.path.join(out_dir, 'sound', lfd)
            os.makedirs(d, exist_ok=True)
            path = os.path.join(d, nm + '.wav')
            with wave.open(path, 'wb') as w:
                w.setnchannels(1)
                w.setsampwidth(1)
                w.setframerate(rate)
                w.writeframes(pcm)
            with open(path, 'rb') as fi:
                uri = 'data:audio/wav;base64,' + base64.b64encode(fi.read()).decode()
            # The pages play the embedded version (u): media files that the browser loads
            # piece by piece get stuck in some environments.
            manifest.append(dict(l=lfd, n=nm, rate=rate, dur=round(len(pcm) / rate, 2),
                                 f='%s/sound/%s/%s.wav' % (res.prefix, lfd, nm), u=uri))
    manifest.sort(key=lambda x: (x['l'], x['n']))
    with open(os.path.join(out_dir, 'sounds.js'), 'w', encoding='utf-8') as fo:
        fo.write('window.LFD_SOUNDS=' + json.dumps(manifest, separators=(',', ':')) + ';')
    return manifest
