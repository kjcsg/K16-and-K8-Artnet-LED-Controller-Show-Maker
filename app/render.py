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
import layout                              # noqa: E402
import ledimport                           # noqa: E402
import studio                              # noqa: E402

IMPORTS = os.path.join(os.environ.get('DATA', '/data'), 'imports')   # uploaded .led files (recordings)

DEFAULT_TREE = dict(device='k16', ports=12, pixels=155, mirror=2, order='RGBW', fps=40, brightness=80, gamma=2.2, lights=512)


def tree_of(show):
    """Controller settings with defaults filled in."""
    t = dict(DEFAULT_TREE)
    t.update(show.get('tree') or {})
    return t


def clips_of(program):
    return [c for c in program.get('clips', []) if c.get('effect') in EFFECTS and float(c.get('duration', 0)) > 0]


def scenes_of(program):
    """Clips grouped into scenes: a clip marked 'over' plays at the same time as the clip before it."""
    out = []
    for c in clips_of(program):
        if c.get('over') and out:
            out[-1].append(c)
        else:
            out.append([c])
    return out


def program_frames(program, fps):
    return max(1, int(round(sum(float(s[0]['duration']) for s in scenes_of(program)) * fps)))


def recording_path(source):
    if not source or not all(ch in '0123456789abcdef' for ch in source):
        raise ValueError('bad recording source')
    return os.path.join(IMPORTS, source + '.led')


def from_wire(wire, tree, comp):
    """Inverse of to_wire: wire bytes (n, ports, B) -> perceived RGBW (n, pixels, 4), so re-exporting is byte-exact."""
    n, P, B = wire.shape
    rgbw = np.zeros((n, comp.M, 4), np.uint8)
    for g in comp.segments:
        ch = len(g['order'])
        k = min(g['count'], max(0, B - g['byte']) // ch)
        if g['port'] < P and k:
            v = wire[:, g['port'], g['byte']:g['byte'] + k * ch].reshape(n, k, ch)
            f = g['flat']
            rgbw[:, f:f + k, ['RGBW'.index(x) for x in g['order']]] = v
    b = max(float(tree['brightness']) / 100.0, 1e-3)
    g = float(tree.get('gamma', 2.2))
    return (np.power(rgbw.astype(np.float64) / 255.0, 1.0 / g) / b).astype(np.float32)


def render_recording(clip, t, tree, comp):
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
    return from_wire(r.wire(prog, uniq), tree, comp)[inv]


def render_scene(scene, u, tree, comp):
    """One clip plus the clips layered over it. Layers replace the pixels they are aimed at, or add light to them."""
    out = None
    for clip in scene:
        if clip['effect'] == 'recording':
            part, sel = render_recording(clip, u, tree, comp), None
        else:
            targets, only = clip.get('targets') or None, layout.part_of(clip)
            own = clip['effect'] in studio.RENDER
            space, sel = comp.space('each' if own or clip['effect'] == 'tester' else clip.get('map') or 'each', targets, only)
            if own and len(sel):
                part, cover = studio.render(clip, u, space)
                if out is not None and clip.get('blend') != 'add':      # show what is underneath where nothing is drawn
                    part = part + out[:, sel] * (1 - cover[..., None])
            else:
                part = _effect_clip(clip, u, space) if len(sel) else None
            if not targets and not only:
                sel = None
        if out is None:
            if sel is None:
                out = part
                continue
            out = np.zeros((len(u), comp.M, 4), np.float32)
        if part is None:
            continue
        at = slice(None) if sel is None else sel
        out[:, at] = np.maximum(out[:, at], part) if clip.get('blend') == 'add' else part
    return out


def render_program(program, tree, i0, i1, comp=None):
    """Perceived RGBW in [0,1] for frames [i0, i1): shape (n, pixels, 4)."""
    comp = comp or layout.of_show({}, tree)
    fps = float(tree['fps'])
    clips = scenes_of(program)
    n = i1 - i0
    out = np.zeros((n, comp.M, 4), np.float32)
    if not clips or not comp.M:
        return out
    durs = [float(s[0]['duration']) for s in clips]
    starts = np.concatenate([[0.0], np.cumsum(durs)[:-1]])
    total = program_frames(program, fps)
    fidx = np.arange(i0, i1) % total
    t = fidx / fps
    k = np.clip(np.searchsorted(starts, t, side='right') - 1, 0, len(clips) - 1)
    # Clip 0's fade (the loop seam) is placed at the END of the last clip, with clip 0 running at negative
    # time so it continues seamlessly into frame 0. A program therefore always starts as pure clip 0.
    last = len(clips) - 1
    seam = min(float(clips[0][0].get('fade', 0) or 0), durs[0], durs[last])
    for j, clip in enumerate(clips):
        sel = np.nonzero(k == j)[0]
        if not len(sel):
            continue
        u = t[sel] - starts[j]
        cur = render_scene(clip, u, tree, comp)
        fade = min(float(clip[0].get('fade', 0) or 0), durs[j])
        if fade > 0 and j > 0:
            fsel = np.nonzero(u < fade)[0]
            if len(fsel):
                prev = render_scene(clips[j - 1], durs[j - 1] + u[fsel], tree, comp)
                a = (u[fsel] / fade)
                a = (a * a * (3 - 2 * a)).astype(np.float32)[:, None, None]
                cur[fsel] = prev * (1 - a) + cur[fsel] * a
        if j == last and seam > 0:
            v = u - durs[last]                       # in (-dur, 0]: time relative to the loop point
            fsel = np.nonzero(v >= -seam)[0]
            if len(fsel):
                nxt = render_scene(clips[0], v[fsel], tree, comp)
                a = (v[fsel] + seam) / seam
                a = (a * a * (3 - 2 * a)).astype(np.float32)[:, None, None]
                cur[fsel] = cur[fsel] * (1 - a) + nxt * a
        out[sel] = cur
    return out


def to_display(frames, tree):
    """Preview bytes: perceived 0-255 with master brightness, layout (n, pixels, 4)."""
    b = float(tree['brightness']) / 100.0
    return np.clip(frames * b * 255 + 0.5, 0, 255).astype(np.uint8)


def to_wire(frames, tree, comp):
    """Perceived [0,1] (n, pixels, 4) -> controller wire bytes (n, ports, bytes), each LED in its own colour order."""
    b = float(tree['brightness']) / 100.0
    g = float(tree.get('gamma', 2.2))
    duty = np.power(np.clip(frames * b, 0, 1), g) * 255.0
    n = len(frames)
    w = np.zeros((n, max(comp.ports, 16), max(comp.used, default=0)), np.uint8)
    for s in comp.segments:
        d = duty[:, s['flat']:s['flat'] + s['count']]
        if len(s['order']) == 3:                            # no white LED: make white from red + green + blue
            d = np.minimum(d[..., :3] + d[..., 3:], 255.0)
        v = np.where(d > 0.02, np.maximum(d + 0.5, 1), 0).astype(np.uint8)   # keep faint light visible
        v = v[..., ['RGBW'.index(x) for x in s['order']]]
        w[:, s['port'], s['byte']:s['byte'] + s['count'] * len(s['order'])] = v.reshape(n, -1)
    return w


def export_show(show, path, progress=None, tag=None):
    """Write the show for the SD card. Returns (size, programs). Designs that need several controllers give a zip with
    one folder per controller."""
    tree = tree_of(show)
    dev = devices.check_tree(tree)
    comp = layout.of_show(show, tree)
    if not comp.M:
        raise ValueError('the design has no LEDs')
    groups, lights, D = dev['groups'], int(tree['lights']), dev['ports']
    fps = float(tree['fps'])
    progs = [p for p in show.get('programs', []) if clips_of(p)]
    if not progs:
        raise ValueError('no programs with clips')
    if len(progs) > 99:
        raise ValueError('at most 99 programs fit on one card')
    total = sum(program_frames(p, fps) for p in progs) * groups * comp.controllers     # rendered once per 8-port block
    done = [0]

    def source(prog, k):
        def frames(a, b):
            w = to_wire(render_program(prog, tree, a, b, comp), tree, comp)[:, k * D:(k + 1) * D]
            done[0] += b - a
            if progress:
                progress(done[0] / total)
            return np.concatenate([w, np.zeros((b - a, 16 - w.shape[1], w.shape[2]), np.uint8)], 1)
        return frames

    single = dev['files'] == 'programs'
    tmp = path + '.part'

    def programs(k):
        return [W.Program(program_frames(p, fps), source(p, k), lights=lights, name=p.get('name', ''), groups=groups,
                          tag=tag if single else None) for p in progs]
    try:
        if not is_zip(dev, comp):
            W.write_led(tmp, programs(0), tag=tag, groups=groups)
        else:
            base = os.path.splitext(os.path.basename(path))[0]
            with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED, compresslevel=1, allowZip64=True) as z:
                for k in range(comp.controllers):
                    folder = 'controller-%d/' % (k + 1) if comp.controllers > 1 else ''
                    if single:
                        for i, p in enumerate(programs(k)):
                            name = re.sub(r'[^A-Za-z0-9]+', '_', p.name).strip('_')[:24] or 'PROGRAM'
                            with z.open('%s%02d_%s.led' % (folder, i, name), 'w', force_zip64=True) as fh:
                                p.write_block(fh, 0)
                    else:
                        W.write_led(tmp + '2', programs(k), tag=tag, groups=groups)
                        z.write(tmp + '2', '%s%s.led' % (folder, base))
        size = os.path.getsize(tmp)
        os.replace(tmp, path)
    finally:
        for f in (tmp, tmp + '2'):
            if os.path.exists(f):
                os.remove(f)
    return size, len(progs)


def is_zip(dev, comp):
    return dev['files'] == 'programs' or comp.controllers > 1
