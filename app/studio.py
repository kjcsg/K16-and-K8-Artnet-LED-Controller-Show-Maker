"""The three make-your-own clips: motion builder, paint by hand, and imported pictures.

Each renderer returns (colour, cover): perceived RGBW already multiplied by cover, shape (frames, pixels, 4), and how much of what
is underneath it hides, shape (frames, pixels). Positions are fractions of the area around the chosen lights, so a clip
also fits other designs. x runs left to right and y bottom to top, as seen from the chosen side.
"""
import numpy as np

import media
from leds import num

VIEWS = ('front', 'side', 'top', 'around')
KINDS = ('ball', 'ring', 'band', 'stripes', 'box', 'sparkle', 'fill')


def color(c):
    c = list(c) if isinstance(c, (list, tuple)) else []
    return [num(v, 0, 255, 0) / 255.0 for v in (c + [0, 0, 0, 0])[:4]]


def area(lo, hi, view):
    """The flat area pictures and pieces are placed on, around a box of lights."""
    size, mid = np.maximum(hi - lo, 0.02), (lo + hi) / 2
    radius = float(max(size[0], size[2]) / 2)
    W = {'front': size[0], 'side': size[2], 'top': size[0], 'around': 2 * np.pi * radius}[view]
    H = size[2] if view == 'top' else size[1]
    return dict(view=view, mid=[float(v) for v in mid], radius=radius, w=float(W), h=float(H))


def flatten(pos, a):
    """World positions -> metres from the left and bottom edge of the area."""
    d = pos - np.array(a['mid'])
    v = a['view']
    if v == 'around':
        x = np.mod(np.arctan2(d[:, 0], d[:, 2]) / (2 * np.pi) + 0.5, 1.0) * a['w']
    else:
        x = (-d[:, 2] if v == 'side' else d[:, 0]) + a['w'] / 2
    return x, (-d[:, 2] if v == 'top' else d[:, 1]) + a['h'] / 2


def _areas(S, p):
    """[(which pixels, x, y, area)]: one area for everything, or one for each shape."""
    view = p.get('view') if p.get('view') in VIEWS else 'front'
    out, pos = [], S.seen(view)
    for sel, lo, hi in S.boxes(bool(p.get('each'))):
        a = area(lo, hi, view)
        x, y = flatten(pos[sel], a)
        out.append((sel, x, y, a))
    return out


# ---------------------------------------------------------------- motion builder
FIELDS = ('x', 'y', 'size', 'turn', 'bright')


def key_table(piece):
    keys = [k for k in (piece.get('keys') or [])[:200] if isinstance(k, dict)] or [{}]
    rows = [[num(k.get('t'), 0, 36000, 0), num(k.get('x'), -20, 20, 0.5), num(k.get('y'), -20, 20, 0.5), num(k.get('size'), 0, 10, 0.2),
             num(k.get('turn'), -36000, 36000, 0), num(k.get('bright'), 0, 1, 1)] + color(k.get('color') or [255, 255, 255, 0]) for k in keys]
    rows.sort(key=lambda r: r[0])
    return np.array(rows, np.float64)


def piece_time(t, length, loop):
    if length <= 0 or loop == 'once':
        return np.clip(t, 0, max(length, 0))
    if loop == 'bounce':
        u = np.mod(t, 2 * length)
        return np.where(u > length, 2 * length - u, u)
    return np.mod(t, length)


def state(piece, t):
    """Position, size, angle, brightness and colour of a piece at times t: (len(t), 9)."""
    K = key_table(piece)
    u = piece_time(np.asarray(t, np.float64), K[-1, 0], piece.get('loop') or 'once')
    j = np.clip(np.searchsorted(K[:, 0], u, side='right') - 1, 0, len(K) - 1)
    n = np.minimum(j + 1, len(K) - 1)
    gap = K[n, 0] - K[j, 0]
    f = np.clip((u - K[j, 0]) / np.where(gap > 0, gap, 1), 0, 1)
    ease = piece.get('ease') or 'smooth'
    f = np.zeros_like(f) if ease == 'jump' else f * f * (3 - 2 * f) if ease == 'smooth' else f
    return (K[j] * (1 - f[:, None]) + K[n] * f[:, None])[:, 1:]


def _cover(piece, st, t, x, y, a, ids, seed):
    from effects import hash01
    kind = piece.get('type')
    if kind == 'fill':
        return np.ones((len(t), len(x)), np.float32)
    D = max(a['w'], a['h'])
    dx = x[None] - st[:, 0:1] * a['w']
    if a['view'] == 'around':
        dx = np.mod(dx + a['w'] / 2, a['w']) - a['w'] / 2
    dy = y[None] - st[:, 1:2] * a['h']
    size = np.maximum(st[:, 2:3], 0) * D
    soft, eps = num(piece.get('soft'), 0, 1, 0.3), 0.004 * D
    thick = num(piece.get('thick'), 0.001, 5, 0.06) * D
    if kind in ('ball', 'ring', 'sparkle'):
        r = np.hypot(dx, dy)
        d, e = (size - r, size * soft) if kind != 'ring' else (thick / 2 - np.abs(r - size), thick / 2 * soft)
    else:
        q = np.radians(st[:, 3:4])
        across = dy * np.cos(q) - dx * np.sin(q)
        if kind == 'stripes':
            gap = num(piece.get('gap'), 0.01, 5, 0.3) * D
            across = np.mod(across + gap / 2, gap) - gap / 2
        d, e = size / 2 - np.abs(across), size / 2 * soft
        if kind == 'box':
            along = dx * np.cos(q) + dy * np.sin(q)
            d = np.minimum(d, num(piece.get('length'), 0.001, 10, 0.4) * D / 2 - np.abs(along))
    c = np.clip(d / (e + eps), 0, 1)
    if kind == 'sparkle':
        rate = num(piece.get('rate'), 0.1, 20, 2)
        u = np.asarray(t)[:, None] * rate + hash01(seed, ids)[None]
        cell = np.floor(u).astype(np.int64)
        c = c * (hash01(seed + 1, ids[None], cell) < num(piece.get('density'), 0, 1, 0.4)) * np.sin(np.pi * (u - cell))
    return c.astype(np.float32)


def motion(t, S, p, seed):
    out, cover = np.zeros((len(t), S.M, 4), np.float32), np.zeros((len(t), S.M), np.float32)
    pieces = [q for q in (p.get('pieces') or [])[:60] if isinstance(q, dict) and q.get('type') in KINDS and not q.get('hidden')]
    for sel, x, y, a in _areas(S, p):
        O, C = out[:, sel], cover[:, sel]
        for n, q in enumerate(pieces):
            trail = num(q.get('trail'), 0, 10, 0)
            steps = 12 if trail > 0 and q['type'] != 'fill' else 1
            ink, al = None, None
            for k in range(steps):                                   # a trail is the piece as it was a moment ago, fainter
                tt = t - trail * k / steps
                st = state(q, tt)
                c = _cover(q, st, tt, x, y, a, S.flat[sel], seed + 97 * n) * (st[:, 4:5] * (1 - k / steps) ** 1.5).astype(np.float32)
                rgb = c[..., None] * st[:, None, 5:].astype(np.float32)
                ink, al = (rgb, c) if ink is None else (np.maximum(ink, rgb), np.maximum(al, c))
            if q.get('blend') == 'add':
                O, C = O + ink, np.maximum(C, al)
            else:
                O, C = O * (1 - al[..., None]) + ink, 1 - (1 - C) * (1 - al)
        out[:, sel], cover[:, sel] = O, C
    return np.clip(out, 0, 1), cover


# ---------------------------------------------------------------- paint by hand
def unpack(text, n):
    """'12:ff000000,3:' -> painted colours of n lights. An empty colour is a light that was not painted."""
    out, on, i = np.zeros((n, 4), np.float32), np.zeros(n, np.float32), 0
    for run in text.split(',') if text else []:
        k, _, c = run.partition(':')
        j = min(n, i + max(int(k), 0))
        if c:
            out[i:j], on[i:j] = np.frombuffer(bytes.fromhex(c), np.uint8)[:4] / 255.0, 1
        i = j
        if i >= n:
            break
    return out, on


def _painted(S, frame):
    col, on = np.zeros((S.M, 4), np.float32), np.zeros(S.M, np.float32)
    px = frame.get('px') or {}
    for si in np.unique(S.shape).tolist():
        rows = px.get(S.ids[si])
        if not rows:
            continue
        mine = np.nonzero(S.shape == si)[0]
        for k in np.unique(S.str[mine]).tolist():
            if k < len(rows) and rows[k]:
                at = mine[S.str[mine] == k]
                c, o = unpack(rows[k], int(S.idx[at].max()) + 1)
                col[at], on[at] = c[S.idx[at]], o[S.idx[at]]
    return col, on


def paint(t, S, p, seed):
    frames = [f for f in (p.get('frames') or [])[:2000] if isinstance(f, dict)]
    if not frames:
        return np.zeros((len(t), S.M, 4), np.float32), np.zeros((len(t), S.M), np.float32)
    dur = np.array([num(f.get('s'), 0.02, 3600, 0.5) for f in frames])
    ends = np.cumsum(dur)
    u = np.mod(np.asarray(t) + 1e-6, ends[-1])
    j = np.minimum(np.searchsorted(ends, u, side='right'), len(frames) - 1)
    n = (j + 1) % len(frames)
    f = ((u - (ends[j] - dur[j])) / dur[j]).astype(np.float32) if p.get('change') == 'fade' else np.zeros(len(u), np.float32)
    need = np.unique(np.concatenate([j, n[f > 0]]))
    got = [_painted(S, frames[i]) for i in need]
    col, on = np.stack([g[0] for g in got]), np.stack([g[1] for g in got])
    a, b = np.searchsorted(need, j), np.searchsorted(need, np.where(f > 0, n, j))
    f2 = f[:, None]
    return col[a] * (1 - f2[..., None]) + col[b] * f2[..., None], on[a] * (1 - f2) + on[b] * f2


# ---------------------------------------------------------------- pictures, GIFs and video
def picture(t, S, p, seed):
    out, cover = np.zeros((len(t), S.M, 4), np.float32), np.zeros((len(t), S.M), np.float32)
    if not p.get('media'):
        return out, cover
    arr, info = media.load(p['media'])
    F, h, w = arr.shape[:3]
    u = np.asarray(t, np.float64) * num(p.get('speed'), 0, 20, 1) * info['fps'] + 1e-6
    play = p.get('play') or 'repeat'
    if play == 'once':
        fi = np.clip(np.floor(u), 0, F - 1)
    elif play == 'bounce' and F > 1:
        fi = np.mod(np.floor(u), 2 * F - 2)
        fi = np.where(fi >= F, 2 * F - 2 - fi, fi)
    else:
        fi = np.mod(np.floor(u), F)
    uniq, which = np.unique(fi.astype(np.int64), return_inverse=True)
    img = arr[uniq].astype(np.float32) / 255.0
    if p.get('black'):                                                # dark parts let the layer below through
        img[..., 3] *= img[..., :3].max(-1)
    else:
        img[..., :3] *= img[..., 3:]
    for sel, x, y, a in _areas(S, p):
        mw = max(num(p.get('w'), 0.01, 50, 1) * a['w'], 1e-3)
        mh = mw * h / w * num(p.get('stretch'), 0.05, 20, 1)
        im = img
        while min(im.shape[1:3]) > 3 and mw / im.shape[2] * 2 < S.pitch:   # average the picture down to what the lights can show
            H2, W2 = im.shape[1] // 2, im.shape[2] // 2
            im = (im[:, :H2 * 2:2, :W2 * 2:2] + im[:, 1:H2 * 2:2, :W2 * 2:2] + im[:, :H2 * 2:2, 1:W2 * 2:2] + im[:, 1:H2 * 2:2, 1:W2 * 2:2]) / 4
        ih, iw = im.shape[1:3]
        T = np.asarray(t)[:, None]
        dx = x[None] - (num(p.get('x'), -20, 20, 0.5) + num(p.get('vx'), -20, 20, 0) * T) * a['w']
        dy = y[None] - (num(p.get('y'), -20, 20, 0.5) + num(p.get('vy'), -20, 20, 0) * T) * a['h']
        if a['view'] == 'around':
            dx = np.mod(dx + a['w'] / 2, a['w']) - a['w'] / 2
        q = np.radians(num(p.get('turn'), -36000, 36000, 0))
        U = (dx * np.cos(q) + dy * np.sin(q)) / mw + 0.5
        V = 0.5 - (dy * np.cos(q) - dx * np.sin(q)) / mh
        if p.get('flip'):
            U = 1 - U
        if p.get('tile'):
            U, V = np.mod(U, 1.0), np.mod(V, 1.0)
        inside = ((U >= 0) & (U <= 1) & (V >= 0) & (V <= 1)).astype(np.float32)
        px, py = np.clip(U * iw - 0.5, 0, iw - 1), np.clip(V * ih - 0.5, 0, ih - 1)
        x0, y0 = np.floor(px).astype(np.int64), np.floor(py).astype(np.int64)
        x1, y1 = np.minimum(x0 + 1, iw - 1), np.minimum(y0 + 1, ih - 1)
        fx, fy = (px - x0).astype(np.float32)[..., None], (py - y0).astype(np.float32)[..., None]
        k = which.reshape(-1)[:, None]
        v = (im[k, y0, x0] * (1 - fx) + im[k, y0, x1] * fx) * (1 - fy) + (im[k, y1, x0] * (1 - fx) + im[k, y1, x1] * fx) * fy
        v = v * inside[..., None]
        out[:, sel, :3], cover[:, sel] = v[..., :3], v[..., 3]
    return out, cover


RENDER = dict(motion=motion, paint=paint, picture=picture)


def render(clip, t, S):
    from effects import defaults
    p = defaults(clip['effect'])
    p.update(clip.get('params') or {})
    return RENDER[clip['effect']](np.asarray(t, np.float64), S, p, int(clip.get('seed', 1)))
