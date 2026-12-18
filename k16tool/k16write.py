"""k16write: build CANRIA K16 (K-16000-ALL) SD-card .led files from scratch.

Everything here follows the files LedMagic exports (see ../FORMAT.md):

  .led file  = block for ports 1-8, then block for ports 9-16. Each block is
               a 512-byte 'xbltk' table header followed by the programs' group files.
  xbltk hdr  = 512 random bytes; [0:10]='xbltk-````'; int32 LE at 100+4*i:
               [0]=program count, [1]=1, [n+2]=[n+1]+sectors(program n); rest 0.
  program    = 512-byte 'xhmx' header (identical in both blocks) + nf frames + 20480 zero bytes.
  frame      = 24576 bytes per 8-port group: for each of the 3072 wire bytes per port,
               8 bit-plane bytes (MSB first), bit p of each = port p of the group.
               Then scrambled: stored[j] = plain[j ^ M] + K (mod 256).
  K, M       = derived from the header bytes (k16key.derive_keys); the controller does the same.

Input to this module is plain wire data: for each frame and each of the 16 ports, the bytes
exactly as they should leave that port (e.g. G,R,B,W per SK6812 RGBW pixel), up to 3072 bytes.
"""
import os
import struct
import numpy as np

from k16key import derive_keys

PORTS = 16
GROUP = 8
BYTES_PER_PORT = 3072          # 1024 "lights" x 3 bytes
FS = BYTES_PER_PORT * 8        # 24576 bytes per group frame
SECTOR = 512
PAD = 20480
_IDX = np.arange(FS)
HEADER_TAG_AT = 55             # program header filler used for the show tag in one-program files

# Fixed header bytes for K-16000-ALL (type 82 / sub-type 22), 1024 lights per port,
# as produced by LedMagic and identical in all 64 factory programs.
# Bytes 12,13 (frame count), 14 (ms per frame) and 23 (frame count / 65536) are set per program.
_FIXED = {
    0: 0x78, 1: 0x68, 2: 0x6d, 3: 0x78,      # 'xhmx'
    4: 0x30, 5: 0x30, 6: 0x31, 7: 0x02,      # '001', 2 groups of 8 ports
    8: 0xc0, 9: 0x00,                        # frame bytes, all groups (49152)
    10: 0x60, 11: 0x00,                      # frame bytes per group (24576)
    15: 0x1f,                                # controller code 31
    18: 0x00, 19: 0xc0, 20: 0x00,            # 49152 again (24-bit)
    21: 0x55, 22: 0xaa,
    24: 0x10, 26: 0xaa, 27: 0x01, 28: 0x00, 30: 0x00, 31: 0x16,
    32: 0, 33: 0, 34: 0, 35: 1, 36: 17,      # 36 = 17 enables the DES key step
    37: 0x04, 38: 0x00,                      # 1024 lights per port
    39: 0, 40: 0, 41: 0, 42: 0, 43: 0, 44: 0, 45: 0, 49: 0,
    50: 0x00, 51: 0x01, 52: 0x03, 53: 0x02, 54: 0x00,
}


# One-group (8-port) variant, byte for byte as in LedMagic's own 8-port exports: magic version '002',
# one group, and different constants in bytes 27, 31, 37 and 38.
_FIXED8 = dict(_FIXED)
_FIXED8.update({6: 0x32, 7: 0x01, 27: 0xAA, 31: 0x00})


def _sizes(h, lights, used, groups=2):
    """Size fields for 1024 or 512 lights per port (LedMagic: frame = ports x lights x 3)."""
    total, group = groups * GROUP * lights * 3, GROUP * lights * 3
    h[8], h[9] = total >> 8 & 0xFF, total & 0xFF
    h[10], h[11] = group >> 8, group & 0xFF
    h[18], h[19], h[20] = total >> 16, total >> 8 & 0xFF, total & 0xFF
    h[26] = 0xAA if lights == 1024 else 0x55
    used = lights if used is None else used          # LedMagic: max lights on any port
    h[37], h[38] = used >> 8, used & 0xFF


def make_header(nframes, frame_ms=50, rand=os.urandom, lights=1024, used=None, groups=2, tag=None):
    """New program header (random filler like LedMagic's System.Random) and its keys."""
    if not 1 <= nframes < (1 << 24):
        raise ValueError('frame count out of range')
    if not 1 <= frame_ms <= 255:
        raise ValueError('frame_ms must be 1..255')
    h = bytearray(rand(512))
    if groups not in (1, 2):
        raise ValueError('groups must be 1 (8 ports) or 2 (16 ports)')
    if tag:                                          # optional marker in the random filler; keys are derived after
        if len(tag) > 90:
            raise ValueError('tag too long')
        h[HEADER_TAG_AT:HEADER_TAG_AT + len(tag)] = tag
    for i, v in (_FIXED if groups == 2 else _FIXED8).items():
        h[i] = v
    h[12] = (nframes % 65536) >> 8
    h[13] = nframes & 0xFF
    h[14] = frame_ms
    h[23] = nframes >> 16
    if lights != 1024 or used is not None or groups != 2:
        if lights not in (512, 1024):
            raise ValueError('lights must be 512 or 1024')
        _sizes(h, lights, used, groups)
    K, M = derive_keys(list(h))
    return bytes(h), K, M


def set_frames_in_header(h, nframes, frame_ms=None):
    """Return a copy of an existing header with a new frame count, plus its new keys."""
    h = bytearray(h)
    h[12] = (nframes % 65536) >> 8
    h[13] = nframes & 0xFF
    h[23] = nframes >> 16
    if frame_ms is not None:
        h[14] = frame_ms
    K, M = derive_keys(list(h))
    return bytes(h), K, M


def pack_group(wire):
    """wire: (n, 8, B) uint8 wire bytes for 8 ports -> (n, 8*B) plain bit-plane frames."""
    wire = np.asarray(wire, np.uint8)
    n, _, b = wire.shape
    bits = np.unpackbits(wire[..., None], axis=-1)          # (n, 8 ports, B, 8 planes) MSB first
    bits = bits.transpose(0, 2, 3, 1)                         # (n, B, 8 planes, 8 ports)
    return np.packbits(bits, axis=-1, bitorder='little').reshape(n, b * 8)


def scramble(plain, K, M):
    idx = np.arange(plain.shape[-1]) ^ M                      # M < 256, sizes are multiples of 256
    return ((plain[..., idx].astype(np.int16) + K) & 0xFF).astype(np.uint8)


class Program:
    """One program: header + a frame source.

    frames: callable(i0, i1) -> (i1-i0, 16, <=3072) uint8 wire bytes, or an array of shape
            (nframes, 16, <=3072). Missing bytes per port are zero (dark).
    raw:    alternatively, (header, [block1_bytes, block2_bytes]) already encoded (e.g. a factory
            program copied verbatim).
    """

    def __init__(self, nframes=None, frames=None, frame_ms=50, header=None, raw=None, name='',
                 lights=1024, used=None, groups=2, tag=None):
        self.name = name
        self.lights = lights
        self.bpp = lights * 3                      # wire bytes per port per frame
        self.fs = self.bpp * GROUP                 # bytes per group frame
        if raw is not None:
            self.header, self.blocks = raw
            self.nframes = int.from_bytes(self.header[12:14], 'big') + (self.header[23] << 16)
            return
        if header is None:
            self.header, self.K, self.M = make_header(nframes, frame_ms, lights=lights, used=used,
                                                         groups=groups, tag=tag)
        else:
            self.header, self.K, self.M = set_frames_in_header(header, nframes, frame_ms)
        self.nframes = nframes
        self.frames = frames
        self.blocks = None

    def sectors(self):
        n = SECTOR + self.nframes * self.fs + PAD
        assert n % SECTOR == 0
        return n // SECTOR

    def _chunk(self, i0, i1):
        if callable(self.frames):
            w = self.frames(i0, i1)
        else:
            w = self.frames[i0:i1]
        w = np.asarray(w, np.uint8)
        if w.shape[0] != i1 - i0 or w.shape[1] != PORTS or w.shape[2] > self.bpp:
            raise ValueError('frame chunk shape %r' % (w.shape,))
        if w.shape[2] < self.bpp:
            w = np.concatenate([w, np.zeros((w.shape[0], PORTS, self.bpp - w.shape[2]), np.uint8)], 2)
        return w

    def write_block(self, fh, group, chunk=32):
        """Write this program's group file (header, frames, padding) for group 0 or 1."""
        fh.write(self.header)
        if self.blocks is not None:
            fh.write(self.blocks[group])
            return
        for i0 in range(0, self.nframes, chunk):
            i1 = min(self.nframes, i0 + chunk)
            w = self._chunk(i0, i1)[:, group * GROUP:(group + 1) * GROUP]
            fh.write(scramble(pack_group(w), self.K, self.M).tobytes())
        fh.write(bytes(PAD))


def _table_header(programs, rand=os.urandom, tag=None):
    h = bytearray(rand(512))
    h[0:10] = b'xbltk-````'
    if tag:                                   # optional marker in the random filler (bytes 10-99)
        if len(tag) > 90:
            raise ValueError('tag too long')
        h[10:10 + len(tag)] = tag
    tab = [0] * 101
    tab[0] = len(programs)
    tab[1] = 1
    for n, p in enumerate(programs):
        tab[n + 2] = tab[n + 1] + p.sectors()
    h[100:504] = struct.pack('<101i', *tab)
    return bytes(h), tab


def write_program(path, program):
    """Write one 8-port program as a file of its own (header, frames, padding; no table header)."""
    with open(path, 'wb') as fh:
        program.write_block(fh, 0)
    return os.path.getsize(path)


def write_led(path, programs, tag=None, groups=2):
    """Write a complete .led card file: the ports 1-8 block, then (groups=2, K16) the ports 9-16 block.
    tag: optional bytes (<= 90) placed in both table headers' random filler, bytes 10-99."""
    if not 1 <= len(programs) <= 99:
        raise ValueError('1..99 programs supported by the table')
    with open(path, 'wb') as fh:
        for group in range(groups):
            th, tab = _table_header(programs, tag=tag)
            start = fh.tell()
            fh.write(th)
            for p in programs:
                p.write_block(fh, group)
            assert fh.tell() - start == tab[len(programs) + 1] * SECTOR
    return os.path.getsize(path)


def factory_program(ledfile, p):
    """Copy factory program p verbatim (both blocks) from a k16led.LedFile."""
    blocks = []
    hdr = None
    for copy in (0, 1):
        h, H = ledfile.header(p, copy)
        n = (ledfile.table[p + 1] - ledfile.table[p]) * SECTOR
        data = bytes(ledfile.m[h:h + n])
        hdr = H if hdr is None else hdr
        blocks.append(data[512:])
    return Program(raw=(hdr, blocks), name='factory %d' % (p + 1))
