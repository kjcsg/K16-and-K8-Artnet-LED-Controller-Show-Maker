"""Read .led files back: program list, the show tag this app writes, and decoded wire frames.

A .led file stores only finished frames (see ../FORMAT.md). Effect settings can't be recovered from it,
so exports from this app carry a small tag in the table header's random filler (bytes 10-99, which LedMagic
fills with System.Random bytes, so the controller can't depend on them). The tag names a snapshot of the show
that the server keeps; importing a tagged file reopens that show. Untagged files import as recorded frames.
"""
import os
import struct
import sys
from collections import OrderedDict

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'k16tool'))
import k16write                   # noqa: E402
from k16key import derive_keys    # noqa: E402

SECTOR = 512
TAG_MAGIC = b'K16SHOW'
TAG_VER = 1
TAG_AT = 10              # table header filler: [10:100)
TAG_LEN = 90


def make_tag(snap_id, name):
    """snap_id: 32 hex chars. Returns 90 bytes for table header bytes 10-99 (random-padded)."""
    nm = (name or '').encode('utf-8')[:60]
    t = TAG_MAGIC + bytes([TAG_VER]) + bytes.fromhex(snap_id) + bytes([len(nm)]) + nm
    return t + os.urandom(TAG_LEN - len(t))


def parse_tag(th, at=TAG_AT):
    t = th[at:at + TAG_LEN]
    if not t.startswith(TAG_MAGIC) or t[7] != TAG_VER:
        return None
    n = t[24]
    if n > 60:
        return None
    return dict(id=t[8:24].hex(), name=t[25:25 + n].decode('utf-8', 'replace'))


class LedReader:
    """Random access to the programs of a .led file (ports 1-8 block, then on a K16 the ports 9-16 block)."""

    def __init__(self, path):
        self.path = path
        self.m = np.memmap(path, dtype=np.uint8, mode='r')
        size = len(self.m)
        th = bytes(self.m[:SECTOR])
        if size < 2 * SECTOR:
            raise ValueError('not a .led card file (too small)')
        self.block2 = None
        if th[:4] == b'xhmx':                                         # one program in a file of its own
            if th[7] != 1:
                raise ValueError('this is one port group of a larger program; import the whole card file instead')
            self.tag = parse_tag(th, k16write.HEADER_TAG_AT)
            self.count = n = 1
            self.offs = [0, size]
        elif th[:5] == b'xbltk':
            self.tag = parse_tag(th)
            n = struct.unpack('<i', th[100:104])[0]
            if not 1 <= n <= 99:
                raise ValueError('bad program count %d' % n)
            tab = struct.unpack('<%di' % (n + 2), th[100:100 + 4 * (n + 2)])
            self.count = n
            self.offs = [tab[i + 1] * SECTOR for i in range(n + 1)]   # program starts + block end
            if self.offs[0] < SECTOR or any(y <= x for x, y in zip(self.offs, self.offs[1:])) or self.offs[n] > size:
                raise ValueError('file is damaged or truncated')
            end = self.offs[n]
            if bytes(self.m[end:end + 5]) == b'xbltk':
                if size < 2 * end:
                    raise ValueError('file is truncated')
                self.block2 = end                                     # ports 9-16
        elif th[:2] == b'PK':
            raise ValueError('this is a zip file; unzip it and import one of the .led files inside')
        else:
            raise ValueError('not a .led card file this app can read')
        self.progs = []
        for p in range(n):
            a = self.offs[p]
            H = bytes(self.m[a:a + SECTOR])
            if H[:4] != b'xhmx':
                raise ValueError('program %d has no xhmx header' % (p + 1))
            nf = (H[12] << 8 | H[13]) + (H[23] << 16)
            fs = H[10] << 8 | H[11]                                   # bytes per 8-port group frame
            if fs not in (12288, 24576):
                raise ValueError('program %d: odd frame size %d' % (p + 1, fs))
            K, M = derive_keys(H)
            avail = (self.offs[p + 1] - a - SECTOR) // fs
            if min(nf, avail) < 1:
                raise ValueError('program %d has no frames' % (p + 1))
            self.progs.append(dict(nframes=min(nf, avail), fs=fs, bpp=fs // 8, lights=fs // 24, K=K, M=M))

    def info(self):
        return [dict(program=i + 1, frames=p['nframes'], lights=p['lights']) for i, p in enumerate(self.progs)]

    def _group(self, base, p, idx):
        pr = self.progs[p]
        fs, K, M = pr['fs'], pr['K'], pr['M']
        a = base + self.offs[p] + SECTOR
        raw = np.stack([np.asarray(self.m[a + i * fs:a + (i + 1) * fs]) for i in idx])
        j = np.arange(fs) ^ M
        plain = ((raw[:, j].astype(np.int16) - K) & 0xFF).astype(np.uint8)    # plain[j] = stored[j ^ M] - K
        x = plain.reshape(len(idx), fs // 8, 8)                                 # (n, wire byte, plane)
        bits = np.unpackbits(x[..., None], axis=-1, bitorder='little')           # (n, B, plane, port)
        return np.packbits(bits.transpose(0, 3, 1, 2), axis=-1)[..., 0]         # (n, port, B), MSB first

    def wire(self, p, idx):
        """Wire bytes (len(idx), 16, bpp) for frame numbers idx of program p (0-based)."""
        idx = np.asarray(idx, np.int64)
        pr = self.progs[p]
        out = np.zeros((len(idx), 16, pr['bpp']), np.uint8)
        if not len(idx):
            return out
        out[:, :8] = self._group(0, p, idx)
        if self.block2 is not None:
            out[:, 8:] = self._group(self.block2, p, idx)
        return out


_cache = OrderedDict()


def reader(path):
    r = _cache.get(path)
    if r is None:
        r = LedReader(path)
        _cache[path] = r
        while len(_cache) > 4:
            _cache.popitem(last=False)
    else:
        _cache.move_to_end(path)
    return r
