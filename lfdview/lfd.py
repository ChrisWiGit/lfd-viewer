"""LFD archives and case-insensitive file lookup in the game folder."""
import os
import struct


def read_lfd(path):
    """Returns [(type, name, offset, length)]. The offset points to the payload."""
    with open(path, 'rb') as f:
        d = f.read()
    n = struct.unpack('<I', d[12:16])[0] // 16
    off = 16 + n * 16
    res = []
    for i in range(n):
        t, nm, ln = struct.unpack('<4s8sI', d[16 + i * 16:32 + i * 16])
        if d[off:off + 4] != t:
            break
        res.append((t.decode('latin1'), nm.split(b'\0')[0].decode('latin1'), off + 16, ln))
        off += 16 + ln
    return res


_file_cache = {}


def blob(path, off, ln):
    d = _file_cache.get(path)
    if d is None:
        _file_cache.clear()
        with open(path, 'rb') as f:
            d = _file_cache[path] = f.read()
    return d[off:off + ln]


# DOS file names are case-insensitive; on Linux the copy may be RESOURCE/, resource/,
# Species.lfd ... All file lookups below therefore ignore case.
def lfd_files(d):
    """All *.lfd files in folder d (any case), sorted by name."""
    try:
        names = os.listdir(d)
    except OSError:
        return []
    return [os.path.join(d, n) for n in sorted(names, key=str.upper)
            if n.lower().endswith('.lfd') and os.path.isfile(os.path.join(d, n))]


def subdir(d, name):
    """Subfolder of d whose name matches `name` ignoring case, or None."""
    try:
        for n in os.listdir(d):
            if n.lower() == name.lower() and os.path.isdir(os.path.join(d, n)):
                return os.path.join(d, n)
    except OSError:
        pass
    return None


def find_resource_dir(game_dir):
    cands = [game_dir, subdir(game_dir, 'resource')]
    res = subdir(game_dir, 'res')  # older layout of this project
    if res:
        cands.append(subdir(res, 'resource'))
    for cand in cands:
        if cand and lfd_files(cand):
            return cand
    return None


def find_file(dirs, name):
    """File `name` (any case) in one of `dirs`, or None."""
    for d in dirs:
        try:
            for n in os.listdir(d):
                if n.lower() == name.lower() and os.path.isfile(os.path.join(d, n)):
                    return os.path.join(d, n)
        except OSError:
            pass
    return None
