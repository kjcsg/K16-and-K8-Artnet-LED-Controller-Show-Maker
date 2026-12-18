"""Render programs (sequences of effect clips) to frames, and export a show to .led files for the controller."""
import os
import re
import sys
import zipfile
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'k16tool'))
import k16write as W                       # noqa: E402
from effects import render_clip as _effect_clip, EFFECTS   # noqa: E402
import devices                             # noqa: E402
import ledimport                           # noqa: E402

IMPORTS = os.path.join(os.environ.get('DATA', '/data'), 'imports')   # uploaded .led files (recordings)

DEFAULT_TREE = dict(device='k16', ports=12, pixels=155, mirror=2, order='RGBW', fps=40, brightness=80, gamma=2.2, lights=512)


def tree_of(show):
    t = dict(DEFAULT_TREE)
    t.update(show.get('tree') or {})
    return t


def clips_of(program):
    return [c for c in program.get('clips', []) if c.get('effect') in EFFECTS and float(c.get('duration', 0)) > 0]


def program_frames(program, fps):
    return max(1, int(round(sum(float(c['duration']) for c in clips_of(program)) * fps)))


def recording_path(source):
    if not source or not all(ch in '0123456789abcdef' for ch in source):
        raise ValueError('bad recording source')
    return os.path.join(IMPORTS, source + '.led')


def from_wire(wire, tree, C, N):
    """Inverse of to_wire: wire bytes (n, 16, B) -> perceived RGBW (n, C, N, 4), so re-exporting is byte-exact."""
    n, B = wire.shape[0], wire.shape[2]
    ch = len(tree.get('order', 'RGBW'))                    # bytes per pixel: 3 (RGB) or 4 (RGBW)
    v = np.zeros((n, C, N * ch), np.uint8)
    k = min(B, N * ch) // ch * ch
    v[:, :, :k] = wire[:, :C, :k]
    v = v.reshape(n, C, N, ch)
    order = ['RGBW'.index(ch) for ch in tree.get('order', 'RGBW')]
    rgbw = np.zeros((n, C, N, 4), np.uint8)
    rgbw[..., order] = v                                  # to_wire sends channel order[i] as byte i
    b = max(float(tree['brightness']) / 100.0, 1e-3)
    g = float(tree.get('gamma', 2.2))
    return (np.power(rgbw.astype(np.float64) / 255.0, 1.0 / g) / b).astype(np.float32)


def render_recording(clip, t, tree, C, N):
    p = clip.get('params') or {}
    r = ledimport.reader(recording_path(p.get('source')))
    prog = int(p.get('program', 1)) - 1
    if not 0 <= prog < r.count:
        raise ValueError('recording program %d not in file' % (prog + 1))
    total = r.progs[prog]['nframes']
    start = min(max(0, int(p.get('start', 0))), total - 1)
    count = max(1, min(int(p.get('frames', total)), total - start))
    idx = start + np.floor(np.asarray(t) * float(tree['fps']) + 1e-6).astype(np.int64) % count
    uniq, inv = np.unique(idx, return_inverse=True)
    return from_wire(r.wire(prog, uniq), tree, C, N)[inv]


def render_program(program, tree, i0, i1):
    """Perceived RGBW in [0,1] for global frames [i0, i1): shape (n, ports, pixels, 4)."""
    C, N, fps = int(tree['ports']), int(tree['pixels']), float(tree['fps'])
    clips = clips_of(program)
    n = i1 - i0
    out = np.zeros((n, C, N, 4), np.float32)
    if not clips:
        return out

    def render_clip(clip, u, C, N):
        if clip['effect'] == 'recording':
            return render_recording(clip, u, tree, C, N)
        return _effect_clip(clip, u, C, N)

    durs = [float(c['duration']) for c in clips]
    starts = np.concatenate([[0.0], np.cumsum(durs)[:-1]])
    total = program_frames(program, fps)
    fidx = np.arange(i0, i1) % total
    t = fidx / fps
    k = np.clip(np.searchsorted(starts, t, side='right') - 1, 0, len(clips) - 1)
    # Clip 0's fade (the loop seam) is placed at the END of the last clip, with clip 0 running at negative
    # time so it continues seamlessly into frame 0. A program therefore always starts as pure clip 0.
    last = len(clips) - 1
    seam = min(float(clips[0].get('fade', 0) or 0), durs[0], durs[last])
    for j, clip in enumerate(clips):
        sel = np.nonzero(k == j)[0]
        if not len(sel):
            continue
        u = t[sel] - starts[j]
        cur = render_clip(clip, u, C, N)
        fade = min(float(clip.get('fade', 0) or 0), durs[j])
        if fade > 0 and j > 0:
            fsel = np.nonzero(u < fade)[0]
            if len(fsel):
                prev = render_clip(clips[j - 1], durs[j - 1] + u[fsel], C, N)
                a = (u[fsel] / fade)
                a = (a * a * (3 - 2 * a)).astype(np.float32)[:, None, None, None]
                cur[fsel] = prev * (1 - a) + cur[fsel] * a
        if j == last and seam > 0:
            v = u - durs[last]                       # in (-dur, 0]: time relative to the loop point
            fsel = np.nonzero(v >= -seam)[0]
            if len(fsel):
                nxt = render_clip(clips[0], v[fsel], C, N)
                a = (v[fsel] + seam) / seam
                a = (a * a * (3 - 2 * a)).astype(np.float32)[:, None, None, None]
                cur[fsel] = cur[fsel] * (1 - a) + nxt * a
        out[sel] = cur
    return out


def to_display(frames, tree):
    """Preview bytes: perceived 0-255 with master brightness, layout (n, ports, pixels, 4)."""
    b = float(tree['brightness']) / 100.0
    return np.clip(frames * b * 255 + 0.5, 0, 255).astype(np.uint8)


def to_wire(frames, tree):
    """Perceived [0,1] -> controller wire bytes (n, 16, pixels * 3 or 4) in the configured channel order."""
    b = float(tree['brightness']) / 100.0
    g = float(tree.get('gamma', 2.2))
    duty = np.power(np.clip(frames * b, 0, 1), g) * 255.0
    order = ['RGBW'.index(ch) for ch in tree.get('order', 'RGBW')]
    if len(order) == 3:                                    # no white LED: make white from red + green + blue
        duty = np.minimum(duty[..., :3] + duty[..., 3:], 255.0)
    v = np.where(duty > 0.02, np.maximum(duty + 0.5, 1), 0).astype(np.uint8)   # keep faint light visible
    v = v[..., order]
    n, C, N, ch = v.shape
    w = np.zeros((n, 16, N * ch), np.uint8)
    w[:, :C] = v.reshape(n, C, N * ch)
    return w


def export_show(show, path, progress=None, tag=None):
    tree = tree_of(show)
    dev = devices.check_tree(tree)
    groups, lights = dev['groups'], int(tree['lights'])
    fps = float(tree['fps'])
    progs = [p for p in show.get('programs', []) if clips_of(p)]
    if not progs:
        raise ValueError('no programs with clips')
    if len(progs) > 99:
        raise ValueError('at most 99 programs fit on one card')
    total = sum(program_frames(p, fps) for p in progs) * groups     # each program is written once per 8-port block
    done = [0]

    def source(prog):
        def frames(a, b):
            w = to_wire(render_program(prog, tree, a, b), tree)
            done[0] += b - a
            if progress:
                progress(done[0] / total)
            return w
        return frames

    single = dev['files'] == 'programs'
    programs = [W.Program(program_frames(p, fps), source(p), lights=lights, name=p.get('name', ''), groups=groups,
                          tag=tag if single else None) for p in progs]
    tmp = path + '.part'
    try:
        if single:                                          # a zip with one .led per program, in play order
            with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED, compresslevel=1, allowZip64=True) as z:
                for i, p in enumerate(programs):
                    base = re.sub(r'[^A-Za-z0-9]+', '_', p.name).strip('_')[:24] or 'PROGRAM'
                    with z.open('%02d_%s.led' % (i, base), 'w', force_zip64=True) as fh:
                        p.write_block(fh, 0)
        else:
            W.write_led(tmp, programs, tag=tag, groups=groups)
        size = os.path.getsize(tmp)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return size, len(programs)
