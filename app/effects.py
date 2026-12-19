"""Effect library.

Every effect is a pure function of time and position, so the preview, the live output and the exported file match
exactly, and any time window can be rendered on its own.

An effect gets a layout.Space S with one entry per pixel:
  c   0 to 1 around or across the shape (wraps)     h     0 to 1 along or up the shape
  col which column a pixel belongs to               pix   pixel number, for per-pixel randomness
  span   pixels from h = 0 to h = 1

Effects return perceived RGBW in [0, 1], shape (frames, 1, pixels, 4). Gamma and brightness are applied at output.
"""
import numpy as np

EFFECTS = {}


def P(name, type, default, label=None, **kw):
    d = dict(name=name, type=type, default=default, label=label or {'colors': 'Colours', 'color': 'Colour'}.get(name, name.replace('_', ' ').capitalize()))
    d.update(kw)
    return d


def effect(name, label, params, desc=''):
    def deco(fn):
        EFFECTS[name] = dict(fn=fn, label=label, params=params, desc=desc)
        return fn
    return deco


# ---------------------------------------------------------------- helpers
RED, GREEN, BLUE, WHITE = [255, 0, 0, 0], [0, 255, 0, 0], [0, 0, 255, 0], [0, 0, 0, 255]
GOLD, PURPLE, WARM = [255, 120, 0, 0], [140, 0, 255, 0], [255, 60, 0, 180]


def _col(c):
    return np.asarray(c, np.float32)[:4] / 255.0


def _cols(cs):
    cs = cs or [WHITE]
    return np.stack([_col(c) for c in cs])


def hash01(seed, *xs):
    """Deterministic pseudo-random value in [0,1) for integer coordinates (broadcast)."""
    xs = np.broadcast_arrays(*[np.asarray(x) for x in xs])
    h = np.full(xs[0].shape, (int(seed) * 2654435761 + 0x6A09E667) & 0xFFFFFFFF, np.uint32)
    for x in xs:
        h ^= (np.asarray(x).astype(np.int64) & 0xFFFFFFFF).astype(np.uint32)
        h *= np.uint32(0x85EBCA6B)
        h ^= h >> np.uint32(13)
        h *= np.uint32(0xC2B2AE35)
        h ^= h >> np.uint32(16)
    return h.astype(np.float64) / 4294967296.0


def smooth(f):
    return f * f * (3 - 2 * f)


def palette(x, cols, blend='smooth'):
    """x (any shape, periodic in [0,1)) -> colours, shape x.shape + (4,)."""
    cols = np.asarray(cols, np.float32)
    k = len(cols)
    pos = np.mod(x, 1.0) * k
    i0 = np.floor(pos).astype(np.int64) % k
    f = pos - np.floor(pos)
    if blend == 'hard' or k == 1:
        return cols[i0]
    i1 = (i0 + 1) % k
    f = smooth(f)[..., None].astype(np.float32)
    return cols[i0] * (1 - f) + cols[i1] * f


def rainbow(x):
    """Hue wheel, x periodic in [0,1) -> RGBW (W = 0)."""
    hcol = np.mod(x, 1.0)[..., None] * 6.0
    r = np.clip(np.abs(hcol - 3) - 1, 0, 1)
    g = np.clip(2 - np.abs(hcol - 2), 0, 1)
    b = np.clip(2 - np.abs(hcol - 4), 0, 1)
    return np.concatenate([r, g, b, np.zeros_like(r)], -1).astype(np.float32)


def colorize(x, p):
    return rainbow(x) if p.get('rainbow') else palette(x, _cols(p.get('colors')), p.get('blend', 'smooth'))


def mix(a, b, f):
    f = np.asarray(f, np.float32)[..., None]
    return a * (1 - f) + b * f


def full(shape, col):
    return np.broadcast_to(_col(col), shape + (4,)).astype(np.float32)


def vnoise(x, y, seed, xperiod):
    """2D value noise; x periodic with integer period xperiod."""
    x0 = np.floor(x)
    y0 = np.floor(y)
    fx = smooth(x - x0)
    fy = smooth(y - y0)
    xi = x0.astype(np.int64) % xperiod
    xj = (xi + 1) % xperiod
    yi = y0.astype(np.int64)
    a = hash01(seed, xi, yi)
    b = hash01(seed, xj, yi)
    c = hash01(seed, xi, yi + 1)
    d = hash01(seed, xj, yi + 1)
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def grid(t, S):
    T = np.asarray(t, np.float64)[:, None, None]
    return T, S.c, S.h, (len(t), 1, S.M)


SPEED = dict(min=-5, max=5, step=0.05)
COLORS = 'colors'
BLEND = P('blend', 'select', 'smooth', options=['smooth', 'hard'])
RB = P('rainbow', 'bool', False, 'Rainbow instead of colours')


# ---------------------------------------------------------------- effects
@effect('solid', 'Solid colour', [P('color', 'color', WARM)], 'Everything in one colour.')
def solid(t, S, p, seed):
    _, _, _, shape = grid(t, S)
    return full(shape, p['color'])


@effect('fade', 'Colour fade', [P('colors', COLORS, [RED, GREEN, BLUE]), P('seconds', 'number', 3, 'Seconds per colour', min=0.2, max=60, step=0.1)],
        'Everything fades from colour to colour.')
def fade(t, S, p, seed):
    T, _, _, shape = grid(t, S)
    cols = _cols(p['colors'])
    x = T / (p['seconds'] * len(cols))
    return np.broadcast_to(palette(x, cols), shape + (4,)).astype(np.float32)


@effect('bands', 'Rising bands', [RB, P('colors', COLORS, [RED, GREEN]), P('count', 'number', 2, 'Repeats from bottom to top', min=0.25, max=20, step=0.25),
                                   P('speed', 'number', 0.3, 'Speed (repeats/s)', **SPEED), BLEND],
        'Horizontal rings of colour that travel up (or down with negative speed).')
def bands(t, S, p, seed):
    T, c, h, shape = grid(t, S)
    x = h * p['count'] - T * p['speed']
    return np.broadcast_to(colorize(x, p), shape + (4,)).astype(np.float32)


@effect('spin', 'Spinning stripes', [RB, P('colors', COLORS, [RED, WHITE]), P('count', 'number', 2, 'Stripes', min=1, max=12, step=1),
                                      P('speed', 'number', 0.25, 'Speed', **SPEED), BLEND],
        'Vertical stripes that move around or across the shape.')
def spin(t, S, p, seed):
    T, c, h, shape = grid(t, S)
    x = c * p['count'] + T * p['speed'] * 2
    return np.broadcast_to(colorize(x, p), shape + (4,)).astype(np.float32)


@effect('spiral', 'Spiral', [RB, P('colors', COLORS, [RED, WHITE]), P('count', 'number', 1, 'Arms', min=1, max=12, step=1),
                             P('turns', 'number', 1.5, 'Twist (turns bottom to top)', min=-10, max=10, step=0.25),
                             P('speed', 'number', 0.3, 'Speed', **SPEED), P('blend', 'select', 'hard', options=['smooth', 'hard'])],
        'Candy-cane style spiral. Use hard blend for stripes, smooth for a soft swirl.')
def spiral(t, S, p, seed):
    T, c, h, shape = grid(t, S)
    x = c * p['count'] + h * p['turns'] * 2 - T * p['speed'] * 2
    return colorize(x, p).astype(np.float32)


@effect('wipe', 'Colour wipe', [P('colors', COLORS, [RED, GREEN, WHITE]), P('seconds', 'number', 2, 'Seconds per wipe', min=0.2, max=60, step=0.1),
                                 P('direction', 'select', 'up', options=['up', 'down', 'around']), P('edge', 'number', 0.05, 'Edge softness', min=0, max=0.5, step=0.01)],
        'Each colour fills the shape over the previous one.')
def wipe(t, S, p, seed):
    T, c, h, shape = grid(t, S)
    cols = _cols(p['colors'])
    k = len(cols)
    u = T / p['seconds']
    n = np.floor(u).astype(np.int64)
    fr = u - n
    pos = {'up': h, 'down': 1 - h, 'around': c}[p['direction']] * np.ones(shape)
    e = max(p['edge'], 1e-3)
    f = np.clip((fr * (1 + e) - pos) / e, 0, 1)
    return mix(cols[(n - 1) % k] * np.ones(shape + (1,)), cols[n % k] * np.ones(shape + (1,)), f).astype(np.float32)


@effect('chase', 'Chase', [P('colors', COLORS, [RED, GREEN]), P('background', 'color', [0, 0, 0, 0]), P('spacing', 'number', 10, 'Spacing (LEDs)', min=2, max=80, step=1),
                           P('length', 'number', 3, 'Dot length (LEDs)', min=1, max=40, step=1), P('speed', 'number', 20, 'Speed (LEDs/s)', min=-200, max=200, step=1)],
        'Dots of colour running up the strings (down with negative speed).')
def chase(t, S, p, seed):
    T, c, h, shape = grid(t, S)
    cols = _cols(p['colors'])
    s = h * S.span - T * p['speed']
    pos = np.mod(s, p['spacing'])
    b = np.clip(p['length'] - pos, 0, 1) * np.clip(pos + 1, 0, 1)
    idx = np.floor(s / p['spacing']).astype(np.int64) % len(cols)
    return mix(full(shape, p['background']), cols[idx], b).astype(np.float32)


@effect('meteors', 'Meteors', [P('color', 'color', [0, 120, 255, 120]), P('background', 'color', [0, 0, 0, 0]), P('count', 'number', 2, 'Meteors per string', min=1, max=8, step=1),
                               P('speed', 'number', 0.4, 'Speed (shape heights/s)', min=0.05, max=4, step=0.05), P('trail', 'number', 0.3, 'Trail length', min=0.02, max=1, step=0.01),
                               P('direction', 'select', 'down', options=['down', 'up'])],
        'Falling stars with fading tails.')
def meteors(t, S, p, seed):
    T, c, h, shape = grid(t, S)
    col = S.col
    hh = h if p['direction'] == 'down' else 1 - h
    tr = p['trail']
    b = np.zeros(shape, np.float32)
    head = np.zeros(shape, np.float32)
    for j in range(int(p['count'])):
        ph = (j + 0.8 * hash01(seed, col, j)) / p['count']
        spd = p['speed'] * (0.75 + 0.5 * hash01(seed + 1, col, j))
        y = 1 + 0.02 - np.mod(T * spd / (1 + tr) + ph, 1.0) * (1 + tr + 0.04)
        d = hh - y
        bj = np.where((d >= 0) & (d <= tr), (1 - d / tr) ** 2, 0)
        b = np.maximum(b, bj)
        head = np.maximum(head, np.clip(1 - np.abs(d) * S.span, 0, 1))
    out = mix(full(shape, p['background']), full(shape, p['color']), b)
    out[..., 3] = np.maximum(out[..., 3], head * 0.8)
    return out.astype(np.float32)


@effect('twinkle', 'Twinkle', [P('colors', COLORS, [WARM, [255, 0, 0, 0], [0, 255, 0, 0]]), P('background', 'color', [0, 0, 0, 0]),
                               P('density', 'number', 0.5, 'Density', min=0.02, max=1, step=0.01), P('speed', 'number', 0.6, 'Twinkles per second', min=0.05, max=10, step=0.05)],
        'Seeds gently fade on and off in random colours.')
def twinkle(t, S, p, seed):
    T, c, h, shape = grid(t, S)
    col, pix = S.col, S.pix
    cols = _cols(p['colors'])
    rate = p['speed'] * (0.6 + 0.8 * hash01(seed, col, pix))
    u = T * rate + hash01(seed + 1, col, pix)
    n = np.floor(u)
    active = hash01(seed + 2, col, pix, n) < p['density']
    b = np.sin(np.pi * (u - n)) ** 2 * active
    pick = (hash01(seed + 3, col, pix, n) * len(cols)).astype(np.int64)
    return mix(full(shape, p['background']), cols[pick], b).astype(np.float32)


@effect('sparkle', 'Sparkle', [P('background', 'color', [0, 0, 80, 0]), P('color', 'color', WHITE, 'Sparkle colour'),
                               P('rate', 'number', 0.3, 'Sparkles per seed per second', min=0.01, max=5, step=0.01), P('decay', 'number', 0.25, 'Flash length (s)', min=0.03, max=2, step=0.01)],
        'Quick bright flashes over a background colour. True white looks great here.')
def sparkle(t, S, p, seed):
    T, c, h, shape = grid(t, S)
    col, pix = S.col, S.pix
    slot = p['decay'] * 3
    u = T / slot + hash01(seed, col, pix)
    n = np.floor(u)
    on = hash01(seed + 1, col, pix, n) < p['rate'] * slot
    age = (u - n) * slot
    b = np.exp(-age / (p['decay'] * 0.35)) * on
    return mix(full(shape, p['background']), full(shape, p['color']), np.clip(b, 0, 1)).astype(np.float32)


@effect('snow', 'Snowfall', [P('background', 'color', [0, 0, 40, 0]), P('color', 'color', WHITE, 'Snow colour'), P('count', 'number', 4, 'Flakes per string', min=1, max=20, step=1),
                             P('speed', 'number', 0.12, 'Fall speed (shape heights/s)', min=0.02, max=2, step=0.01), P('size', 'number', 1.5, 'Flake size (LEDs)', min=0.5, max=6, step=0.5)],
        'Gentle snowflakes drifting down.')
def snow(t, S, p, seed):
    T, c, h, shape = grid(t, S)
    col = S.col
    px = h * S.span
    b = np.zeros(shape)
    for j in range(int(p['count'])):
        ph = hash01(seed, col, j)
        spd = p['speed'] * (0.6 + 0.8 * hash01(seed + 1, col, j))
        y = (1.05 - np.mod(T * spd + ph, 1.0) * 1.1) * S.span
        b = np.maximum(b, np.clip(1 - np.abs(px - y) / p['size'], 0, 1))
    return mix(full(shape, p['background']), full(shape, p['color']), b).astype(np.float32)


FIRE = {
    'classic': [[0, 0, 0, 0], [120, 0, 0, 0], [255, 30, 0, 0], [255, 110, 0, 0], [255, 190, 0, 40], [255, 200, 60, 255]],
    'blue': [[0, 0, 0, 0], [0, 0, 120, 0], [0, 40, 255, 0], [0, 160, 255, 0], [80, 200, 255, 60], [120, 220, 255, 255]],
    'green': [[0, 0, 0, 0], [0, 80, 0, 0], [0, 200, 0, 0], [120, 255, 0, 0], [200, 255, 60, 60], [220, 255, 140, 255]],
    'purple': [[0, 0, 0, 0], [60, 0, 90, 0], [150, 0, 255, 0], [255, 0, 200, 0], [255, 120, 255, 60], [255, 200, 255, 255]],
}


@effect('fire', 'Fire', [P('scheme', 'select', 'classic', 'Colours', options=list(FIRE)), P('height', 'number', 0.6, 'Flame height', min=0.1, max=1.5, step=0.05),
                         P('speed', 'number', 1.0, 'Speed', min=0.1, max=5, step=0.1)],
        'Flickering flames rising from the bottom.')
def fire(t, S, p, seed):
    T, c, h, shape = grid(t, S)
    s = p['speed']
    n1 = vnoise(c * 6 * np.ones(shape), h * 7 - T * 2.2 * s, seed, 6)
    n2 = vnoise(c * 12 * np.ones(shape), h * 15 - T * 4.0 * s, seed + 7, 12)
    heat = (0.65 * n1 + 0.35 * n2) * 1.3 - h / p['height']
    heat = np.clip(heat * 1.4 + 0.15, 0, 1)
    cols = _cols(FIRE[p['scheme']])
    pos = heat * (len(cols) - 1)
    i0 = np.clip(np.floor(pos).astype(np.int64), 0, len(cols) - 2)
    return mix(cols[i0], cols[i0 + 1], pos - i0).astype(np.float32)


@effect('strobe', 'Strobe', [P('color', 'color', WHITE), P('rate', 'number', 4, 'Flashes per second', min=0.5, max=20, step=0.5), P('duty', 'number', 0.2, 'On fraction', min=0.05, max=0.9, step=0.05)],
        'Flashing. Note: the lights can only change as fast as the controller speed allows.')
def strobe(t, S, p, seed):
    T, c, h, shape = grid(t, S)
    on = (np.mod(T * p['rate'], 1.0) < p['duty']) * np.ones(shape)
    return mix(np.zeros(shape + (4,), np.float32), full(shape, p['color']), on).astype(np.float32)


@effect('pulse', 'Breathe', [P('colors', COLORS, [RED, GREEN]), P('period', 'number', 3, 'Seconds per breath', min=0.3, max=30, step=0.1),
                             P('low', 'number', 0.05, 'Dimmest level', min=0, max=1, step=0.01)],
        'Everything breathes in and out, changing colour each breath.')
def pulse(t, S, p, seed):
    T, c, h, shape = grid(t, S)
    cols = _cols(p['colors'])
    u = T / p['period']
    b = p['low'] + (1 - p['low']) * (0.5 - 0.5 * np.cos(2 * np.pi * u))
    idx = np.floor(u).astype(np.int64) % len(cols)
    return (cols[idx] * b[..., None] * np.ones(shape + (1,))).astype(np.float32)


@effect('plasma', 'Plasma', [RB, P('colors', COLORS, [[255, 0, 80, 0], [0, 60, 255, 0], [0, 255, 120, 0]]), P('scale', 'number', 1.5, 'Pattern size', min=0.2, max=6, step=0.1),
                             P('speed', 'number', 0.5, 'Speed', min=0, max=5, step=0.05)],
        'Slowly swirling blobs of colour.')
def plasma(t, S, p, seed):
    T, c, h, shape = grid(t, S)
    s, k = p['speed'], p['scale']
    v = (np.sin(2 * np.pi * (2 * c + 0.13 * s * T)) + np.sin(2 * np.pi * (h * k * 1.3 - 0.21 * s * T))
         + np.sin(2 * np.pi * (2 * c + h * k * 0.7 + 0.17 * s * T)) + np.sin(2 * np.pi * (4 * c - h * k * 0.5 - 0.11 * s * T)))
    x = v / 8 + 0.5 + 0.03 * s * T
    return colorize(x, p).astype(np.float32)


@effect('tester', 'String tester', [
    P('pattern', 'select', 'solid', options=['solid', 'red, green, blue, white', 'fill up', 'single dot']),
    P('color', 'color', WHITE, 'Colour (not used by red, green, blue, white)'),
    P('seconds', 'number', 5, 'Seconds per port', min=0.5, max=120, step=0.5),
    P('first', 'number', 1, 'First port', min=1, max=256, step=1),
    P('last', 'number', 16, 'Last port', min=1, max=256, step=1)],
    'Lights one port at a time, in port order, with everything else off. Set first and last to the same port to stay on it. '
    'Strings that share a port always light together.')
def tester(t, S, p, seed):
    T = np.asarray(t, np.float64) + 1e-6
    C = S.ports
    a = min(max(int(p['first']), 1), C) - 1
    b = min(max(int(p['last']), 1), C) - 1
    step = 1 if b >= a else -1
    sec = max(float(p['seconds']), 0.05)
    k = np.floor(T / sec).astype(np.int64)
    port = a + step * (k % (abs(b - a) + 1))
    f = T / sec - k                                          # 0..1 within this port's turn
    col = np.broadcast_to(_col(p['color']), (len(T), 4))
    on = S.port[None, :] == port[:, None]
    if p['pattern'] == 'fill up':
        on = on & (S.at[None, :] <= np.floor(f[:, None] * S.plen[None, :]))
    elif p['pattern'] == 'single dot':
        on = on & (S.at[None, :] == np.floor(f[:, None] * S.plen[None, :]))
    elif p['pattern'] == 'red, green, blue, white':
        col = _cols([RED, GREEN, BLUE, WHITE])[np.minimum((f * 4).astype(int), 3)]
    return (on[..., None] * col[:, None, :]).astype(np.float32)[:, None]


_VIEW = [P('view', 'hidden', 'front'), P('each', 'hidden', False)]


def _studio(t, S, p, seed):
    raise RuntimeError('drawn by studio.py')


effect('motion', 'Motion builder (assisted)', [P('pieces', 'hidden', [])] + _VIEW,
       'You place pieces and say where they start and end. The app works out the motion in between.')(_studio)
effect('paint', 'Paint by hand (fully manual)', [P('frames', 'hidden', [dict(s=0.5, px={})]), P('change', 'hidden', 'jump')],
       'You colour the lights yourself, one frame at a time.')(_studio)
effect('picture', 'Picture, GIF or video (import)', [P('media', 'hidden', '')] + _VIEW + [
    P('x', 'hidden', 0.5), P('y', 'hidden', 0.5), P('w', 'hidden', 1), P('turn', 'hidden', 0), P('stretch', 'hidden', 1), P('flip', 'hidden', False), P('tile', 'hidden', False),
    P('black', 'hidden', False), P('vx', 'hidden', 0), P('vy', 'hidden', 0), P('speed', 'hidden', 1), P('play', 'hidden', 'repeat')],
       'You import a file, then place, size and rotate it on the lights.')(_studio)
STUDIO = ('motion', 'paint', 'picture')


@effect('recording', 'Imported recording', [
    P('start', 'number', 0, 'First frame', min=0, max=9999999, step=1),
    P('frames', 'number', 1, 'Frames to play (then it repeats)', min=1, max=9999999, step=1)],
    'Frames decoded from an imported .led file. Its original effect settings are not stored in the file, '
    'so only trimming is possible.')
def recording(t, S, p, seed):
    raise RuntimeError('recordings are rendered by render.py')   # needs the tree settings and the file


def defaults(name):
    return {q['name']: q['default'] for q in EFFECTS[name]['params']}


def render_clip(clip, t, S):
    """Perceived RGBW in [0, 1] for the pixels of Space S at times t: shape (len(t), S.M, 4)."""
    e = EFFECTS[clip['effect']]
    p = defaults(clip['effect'])
    p.update(clip.get('params') or {})
    out = e['fn'](np.asarray(t, np.float64), S, p, int(clip.get('seed', 1)))
    out = np.clip(np.asarray(out, np.float32), 0, 1)
    return np.array(np.broadcast_to(out, (len(t), 1, S.M, 4)), np.float32)[:, 0]   # writable copy


def catalog():
    return [dict(name=k, label=v['label'], desc=v['desc'], params=v['params'], hidden=(k == 'recording'), studio=(k in STUDIO))
            for k, v in EFFECTS.items()]
