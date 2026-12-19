"""Turn a design (shapes with real measurements) into LED positions, port wiring and the coordinates effects use.

All lengths are metres. x points right, y up and z towards the viewer. Every pixel has a flat index, ordered by port and
then by position on the port. Shapes whose strings share a port draw the same pixel in more than one place.
"""
import json
import math
from collections import OrderedDict

import numpy as np

import devices
import leds
from leds import num

MAX_PIXELS = 60000
MAX_PORTS = 256


def L(name, label, default, lo=0.0, hi=200.0):
    return dict(name=name, label=label, kind='length', default=default, min=lo, max=hi)


def Q(name, label, default, lo, hi, step=1):
    return dict(name=name, label=label, kind='number', default=default, min=lo, max=hi, step=step)


def O(name, label, default, options):
    return dict(name=name, label=label, kind='select', default=default, options=options)


# multi: the shape is made of several strings, so "strings per port" applies
SHAPES = OrderedDict([
    ('line', dict(label='Straight line', multi=False, params=[L('length', 'Length', 3.0, 0.01)])),
    ('path', dict(label='Custom path (draw it)', multi=False, params=[O('closed', 'Ends', 'open', ['open', 'joined'])])),
    ('arch', dict(label='Arch', multi=False, params=[L('width', 'Width', 2.4, 0.01), L('height', 'Height', 1.2, 0.01)])),
    ('circle', dict(label='Circle / wreath', multi=False, params=[L('diameter', 'Diameter', 1.0, 0.01)])),
    ('rect', dict(label='Rectangle / window', multi=False, params=[L('width', 'Width', 1.2, 0.01), L('height', 'Height', 1.5, 0.01)])),
    ('star', dict(label='Star', multi=False, params=[Q('points', 'Points', 5, 3, 24), L('diameter', 'Diameter', 1.0, 0.01),
                                                    Q('inner', 'Inner size (%)', 40, 5, 100)])),
    ('heart', dict(label='Heart', multi=False, params=[L('width', 'Width', 1.0, 0.01), L('height', 'Height', 0.95, 0.01)])),
    ('cane', dict(label='Candy cane', multi=False, params=[L('height', 'Height', 1.2, 0.02), L('width', 'Hook width', 0.45, 0.01)])),
    ('spiral', dict(label='Spiral / wrapped pole', multi=False, params=[
        L('height', 'Height', 2.0, 0.01), L('bottom', 'Bottom diameter', 1.0), L('top', 'Top diameter', 0.1),
        Q('turns', 'Turns', 8, 0.25, 200, 0.25)])),
    ('tree', dict(label='Tree / cone', multi=True, params=[
        Q('strings', 'Strings', 16, 1, 256), L('height', 'Height', 3.0, 0.01), L('bottom', 'Bottom diameter', 1.8), L('top', 'Top diameter', 0.15),
        Q('angle', 'How far around (degrees)', 360, 10, 360), O('feed', 'Data enters at', 'bottom', ['bottom', 'top'])])),
    ('matrix', dict(label='Matrix / panel', multi=True, params=[
        L('width', 'Width', 1.6), L('height', 'Height', 0.8), Q('strings', 'Rows or columns', 16, 1, 512),
        O('run', 'Strings run', 'up and down', ['up and down', 'side to side'])])),
    ('curtain', dict(label='Curtain / icicles', multi=True, params=[
        L('width', 'Width', 4.0), Q('strings', 'Drops', 20, 1, 512), L('drop', 'Longest drop', 0.6, 0.01),
        O('pattern', 'Drop lengths', 'icicles', ['all the same', 'icicles', 'zigzag', 'swag'])])),
    ('burst', dict(label='Starburst / spokes', multi=True, params=[
        Q('strings', 'Spokes', 12, 1, 256), L('outer', 'Outer diameter', 1.5, 0.01), L('inner', 'Inner diameter', 0.15)])),
    ('sphere', dict(label='Ball', multi=True, params=[Q('strings', 'Strings around', 12, 1, 256), L('diameter', 'Diameter', 0.8, 0.01)])),
    ('box', dict(label='Box / cube outline', multi=True, params=[
        L('width', 'Width', 0.8, 0.01), L('height', 'Height', 0.8, 0.01), L('depth', 'Depth', 0.8, 0.01)])),
])


def catalog():
    return [dict(type=k, **v) for k, v in SHAPES.items()]


def _params(shape):
    out = {}
    given = shape.get('params') or {}
    for q in SHAPES[shape['type']]['params']:
        v = given.get(q['name'], q['default'])
        out[q['name']] = (v if v in q['options'] else q['default']) if q['kind'] == 'select' else num(v, q['min'], q['max'], q['default'])
    return out


def _arc(a0, a1, rx, ry, cx=0.0, cy=0.0, n=181):
    a = np.linspace(a0, a1, n)
    return np.stack([cx + rx * np.cos(a), cy + ry * np.sin(a), 0 * a], 1)


def paths(shape):
    """The shape's strings before rotation: list of (points (k, 3), closed)."""
    t, p = shape['type'], _params(shape)
    if t == 'line':
        return [(np.array([[-p['length'] / 2, 0, 0], [p['length'] / 2, 0, 0]]), False)]
    if t == 'path':
        pts = [[num(v, -500, 500, 0.0) for v in (list(q) + [0, 0, 0])[:3]] for q in (shape.get('points') or [])[:2000]]
        if len(pts) < 2:
            pts = [[-1.0, 0, 0], [1.0, 0, 0]]
        return [(np.array(pts, float), p['closed'] == 'joined')]
    if t == 'arch':
        return [(_arc(math.pi, 0, p['width'] / 2, p['height']), False)]
    if t == 'circle':
        return [(_arc(-math.pi / 2, -2.5 * math.pi, p['diameter'] / 2, p['diameter'] / 2, n=361), True)]
    if t == 'rect':
        w, h = p['width'] / 2, p['height'] / 2
        return [(np.array([[-w, -h, 0], [-w, h, 0], [w, h, 0], [w, -h, 0]]), True)]
    if t == 'star':
        n = int(p['points'])
        a = -math.pi / 2 - math.pi / n - np.arange(2 * n) * math.pi / n + (math.pi / n if n % 2 == 0 else 0) + math.pi / n
        r = np.where(np.arange(2 * n) % 2 == (1 if n % 2 else 0), 1.0, p['inner'] / 100) * p['diameter'] / 2
        return [(np.stack([r * np.cos(a), r * np.sin(a), 0 * a], 1), True)]
    if t == 'heart':
        a = math.pi + np.linspace(0, 2 * math.pi, 361)
        x, y = 16 * np.sin(a) ** 3, 13 * np.cos(a) - 5 * np.cos(2 * a) - 2 * np.cos(3 * a) - np.cos(4 * a)
        y = (y - y.min()) / (y.max() - y.min()) - 0.5
        return [(np.stack([x / 32 * p['width'], y * p['height'], 0 * x], 1), True)]
    if t == 'cane':
        r = min(p['width'] / 2, p['height'] / 2)
        top = p['height'] / 2 - r
        hook = _arc(math.pi, -0.25, r, r, r, top, 91)
        q = np.concatenate([[[0, -p['height'] / 2, 0]], hook])
        return [(q - [r, 0, 0], False)]
    if t == 'spiral':
        n = int(max(64, p['turns'] * 48))
        f = np.linspace(0, 1, n)
        r = (p['bottom'] * (1 - f) + p['top'] * f) / 2
        a = math.pi / 2 - 2 * math.pi * p['turns'] * f
        return [(np.stack([r * np.cos(a), (f - 0.5) * p['height'], r * np.sin(a)], 1), False)]
    n = int(p.get('strings', 1))
    k = np.arange(n)
    if t == 'tree':
        full = p['angle'] >= 359.9
        step = math.radians(p['angle']) / (n if full or n == 1 else n - 1)
        a = k * step if full else math.pi / 2 - math.radians(p['angle']) / 2 + k * step
        out = []
        for x in a:
            d = np.array([math.cos(x), 0, math.sin(x)])
            q = np.stack([d * p['bottom'] / 2 + [0, -p['height'] / 2, 0], d * p['top'] / 2 + [0, p['height'] / 2, 0]])
            out.append((q if p['feed'] == 'bottom' else q[::-1], False))
        return out
    if t == 'matrix':
        w, h = p['width'] / 2, p['height'] / 2
        f = k / max(n - 1, 1) * 2 - 1 if n > 1 else np.zeros(1)
        if p['run'] == 'up and down':
            return [(np.array([[x * w, -h, 0], [x * w, h, 0]]), False) for x in f]
        return [(np.array([[-w, y * h, 0], [w, y * h, 0]]), False) for y in f]
    if t == 'curtain':
        x = (k / max(n - 1, 1) - 0.5) * p['width'] if n > 1 else np.zeros(1)
        f = {'all the same': np.ones(n), 'icicles': np.array([0.55, 0.85, 0.4, 1.0, 0.65])[k % 5], 'zigzag': np.where(k % 2, 1.0, 0.5),
             'swag': 0.35 + 0.65 * np.sin(np.pi * k / max(n - 1, 1)) ** 2}[p['pattern']]
        return [(np.array([[a, p['drop'] / 2, 0], [a, p['drop'] / 2 - b * p['drop'], 0]]), False) for a, b in zip(x, f)]
    if t == 'burst':
        a = math.pi / 2 - 2 * math.pi * k / n
        i, o = min(p['inner'], p['outer']) / 2, p['outer'] / 2
        return [(np.array([[i * math.cos(x), i * math.sin(x), 0], [o * math.cos(x), o * math.sin(x), 0]]), False) for x in a]
    if t == 'sphere':
        v = np.linspace(-math.pi / 2 + 0.12, math.pi / 2 - 0.12, 61)
        r = p['diameter'] / 2
        return [(np.stack([r * np.cos(v) * math.cos(a), r * np.sin(v), r * np.cos(v) * math.sin(a)], 1), False) for a in 2 * math.pi * k / n]
    if t == 'box':
        w, h, d = p['width'] / 2, p['height'] / 2, p['depth'] / 2
        c = [(-w, d), (w, d), (w, -d), (-w, -d)]
        out = [np.array([[c[i][0], y, c[i][1]], [c[(i + 1) % 4][0], y, c[(i + 1) % 4][1]]]) for y in (-h, h) for i in range(4)]
        return [(q, False) for q in out + [np.array([[x, -h, z], [x, h, z]]) for x, z in c]]
    raise ValueError('unknown shape')


def _sample(pts, closed, fit, count, spacing):
    """Pixels along a path. Returns (positions, path length)."""
    if closed:
        pts = np.concatenate([pts, pts[:1]])
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    s = np.concatenate([[0.0], np.cumsum(seg)])
    length = float(s[-1])
    if fit == 'count':
        n = int(count)
        at = np.arange(n) * (length / (n if closed else max(n - 1, 1)))
    else:
        n = max(1, int(length / spacing + 1e-6) + (0 if closed else 1))
        if n > MAX_PIXELS:
            raise ValueError('too many LEDs (the limit is %d pixels)' % MAX_PIXELS)
        at = np.arange(n) * spacing
    return np.stack([np.interp(at, s, pts[:, i]) for i in range(3)], 1), length


def rotation(deg):
    x, y, z = [math.radians(num(v, -3600, 3600, 0.0)) for v in (list(deg or []) + [0, 0, 0])[:3]]
    cx, sx, cy, sy, cz, sz = math.cos(x), math.sin(x), math.cos(y), math.sin(y), math.cos(z), math.sin(z)
    rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return ry @ rx @ rz


def from_tree(tree):
    """Layout for shows made before the designer: one tree, wired the way the old tree settings described."""
    ports, mirror, order = int(tree.get('ports', 12)), int(tree.get('mirror', 2)), tree.get('order', 'RGBW')
    return dict(unit='ft', leds=[], shapes=[dict(
        id='tree', name='Tree', type='tree', params=dict(strings=ports * mirror, height=3.0, bottom=2.5, top=0.2, angle=360, feed='bottom'),
        pos=[0, 1.5, 0], rot=[0, 0, 0], led='seed-12v-rgbw-50' if len(order) == 4 else 'bullet-12v-100', order=order,
        fit='count', count=int(tree.get('pixels', 155)), perPort=mirror, share='same data', zigzag=False, chain=False, port=0, reverse=False)])


class Space:
    """Where each pixel sits, as effects see it. Arrays are (1, 1, M); regular() gives the plain ports x pixels grid."""

    def __init__(self, c, h, col, pix, span, port, at, plen):
        self.c, self.h, self.col, self.pix, self.span = [np.asarray(v)[None, None, :] for v in (c, h, col, pix, span)]
        self.port, self.at, self.plen = port, at, plen                # for the string tester
        self.M = len(port)
        self.ports = int(port.max()) + 1 if self.M else 1
        self.boxes = None                                             # set by Compiled.space, for studio.py

    def locate(self, comp, sel):
        """Real positions, for the clips that place things on the design."""
        f = comp.f
        self.flat, self.pos, self.shape, self.str, self.idx = sel, f['pos'][sel], f['shape'][sel], f['str'][sel], f['idx'][sel]
        self.ids = [s['id'] for s in comp.shapes]
        self.pitch = float(np.median(np.array([s['actual'] for s in comp.shapes])[self.shape])) if len(sel) else 0.1
        lit = np.isin(comp.led_px, sel)                              # every light, including strings that share data

        def box(which):
            q = comp.led_pos[which]
            return q.min(0), q.max(0)
        self.seen = lambda view: comp.seen(view)[sel]
        self.boxes = lambda each: ([(np.nonzero(self.shape == i)[0],) + box(lit & (comp.led_shape == i)) for i in np.unique(self.shape)] if each
                                   else [(np.arange(len(sel)),) + box(lit)] if len(sel) else [])

    @staticmethod
    def regular(C, N):
        col, pix = np.repeat(np.arange(C), N), np.tile(np.arange(N), C)
        return Space(col / C, pix / max(N - 1, 1), col, pix, np.full(C * N, N - 1), col, pix, np.full(C * N, N))


class Compiled:
    """LED positions, wiring and effect coordinates for one layout on one controller setup."""

    def __init__(self, layout, tree):
        dev = devices.DEVICES.get(tree.get('device')) or devices.DEVICES['k16']
        self.dev, self.lights = dev, int(tree.get('lights', 512))
        self.cap = self.lights * 3                                     # data bytes per port
        self.warnings, self.segments, self.shapes = [], [], []
        shapes = layout.get('shapes') or []
        if len(shapes) > 500:
            raise ValueError('too many shapes')
        used = []                                                      # bytes on each port
        entries = []                                                   # one per data pixel
        pre = []                                                       # strings of each shape, before they get ports
        col_base = 0
        total = 0

        def place(port, px, ch):
            """Append px pixels to the port (0-based). Returns the byte offset."""
            while len(used) <= port:
                used.append(0)
            b = used[port]
            used[port] += px * ch
            return b

        for si, sh in enumerate(shapes):
            if sh.get('type') not in SHAPES:
                raise ValueError('unknown shape type')
            name = str(sh.get('name') or SHAPES[sh['type']]['label'])
            led = leds.spec(sh.get('led'), layout.get('leds'))
            order = str(sh.get('order') or led['order']).upper()
            if sorted(order) not in (sorted('RGB'), sorted('RGBW')) or len(order) != len(led['order']) and not sh.get('order'):
                raise ValueError('bad colour order')
            ch = len(order)
            R, pos = rotation(sh.get('rot')), np.array([num(v, -500, 500, 0.0) for v in (list(sh.get('pos') or []) + [0, 0, 0])[:3]])
            fit = 'count' if sh.get('fit') == 'count' else 'spacing'
            count = int(num(sh.get('count'), 1, 20000, 50))
            strs, length = [], 0.0
            prm = _params(sh)
            raw = paths(sh)
            for k, (pts, closed) in enumerate(raw):
                q, ln = _sample(pts, closed, fit, count, led['spacing'] / 1000)
                total += len(q)
                if total > MAX_PIXELS:
                    raise ValueError('too many LEDs (the limit is %d pixels)' % MAX_PIXELS)
                length += ln
                if sh.get('reverse'):
                    q = q[::-1]
                strs.append(q)
            S = len(strs)
            multi = SHAPES[sh['type']]['multi']
            m = int(num(sh.get('perPort'), 0, 512, 1)) if multi else 1
            same = multi and sh.get('share') == 'same data' and m > 1
            longest = max(len(q) for q in strs)
            if m == 0:
                m = max(1, self.cap // (longest * ch))
            groups = -(-S // m) if same else S
            # effect coordinates of each string, in wire order
            coords = [self._native(sh, prm, strs, raw, k, groups if same else S, led['spacing'] / 1000) for k in range(groups)]
            if same:
                runs = [[(k, False)] for k in range(groups)]
            else:
                runs = [[(k, bool(sh.get('zigzag')) and j % 2 == 1) for j, k in enumerate(range(a, min(a + m, S)))] for a in range(0, S, m)]
            nled = sum(len(q) for q in strs)
            self.shapes.append(dict(id=str(sh.get('id', si)), name=name, type=sh['type'], strings=S, per_string=longest, leds=nled, length=length, led=led,
                                    order=order, feeds=0, feed_px=0, actual=(length / max(nled - (0 if raw[0][1] else S), 1)) if fit == 'count' else led['spacing'] / 1000))
            for q in strs:
                q[:] = q @ R.T + pos
            for c in coords:
                c['col'] = c['col'] + col_base
            col_base += max((int(c['col'].max()) - col_base + 1 for c in coords), default=0)
            pre.append(dict(sh=sh, name=name, led=led, order=order, strs=strs, coords=coords, same=same, groups=groups, runs=runs,
                            want=int(num(sh.get('port'), 0, MAX_PORTS, 0)), tap=int(num(sh.get('tap'), 0, 5000, 0)) or led['inject'], tap_at=sh.get('tapAt'), fit=fit))

        self.taps, self.own_tap, starts = [], set(), set()                                  # power feed points; strings where a port begins
        runs_of, made = self._join(pre, layout.get('joins'))
        for si, d in enumerate(pre):
            chain = d['sh'].get('chain')
            nxt = d['want'] - 1 if d['want'] else (max(len(used) - 1, 0) if chain and used else len(used))
            for run in runs_of[si]:
                port, a = nxt, 0
                first = 0                                              # pixels before this part of the run
                while a < len(run):                                    # one part for each shape the run passes through
                    z = a
                    while z < len(run) and run[z][0] == run[a][0]:
                        z += 1
                    e, part_run = pre[run[a][0]], run[a:z]
                    strs, ch, name, same, S = e['strs'], len(e['order']), e['name'], e['same'], len(e['strs'])
                    idx = [(k, i) for _, k, rev in part_run for i in (range(len(strs[k]) - 1, -1, -1) if rev else range(len(strs[k])))]
                    way = {k: rev for _, k, rev in part_run}
                    self._power(run[a][0], e, part_run)
                    start, split = 0, False
                    while start < len(idx):
                        have = used[port] if port < len(used) else 0
                        room = (self.cap - have) // ch
                        if room < 1 or (have and room < len(idx) - start):  # does not fit behind what is there: next free port
                            if have and (d['want'] or chain or a):
                                self.warnings.append('%s does not fit on port %d, so it moved to the next free port.' % (name, port + 1))
                            port = len(used)
                            room = self.cap // ch
                        n = min(room, len(idx) - start)
                        if port >= MAX_PORTS:
                            raise ValueError('this design needs more than %d ports' % MAX_PORTS)
                        b = place(port, n, ch)
                        part = idx[start:start + n]
                        if not b:
                            starts.add((run[a][0],) + part[0])
                        ks = list(dict.fromkeys(k for k, _ in part))
                        self.segments.append(dict(shape=run[a][0], port=port, byte=b, count=n, order=e['order'], first=first + start, strings=[k + 1 for k in ks],
                                                  flipped=[k + 1 for k in ks if way[k]], copies=len(range(ks[0], S, e['groups'])) if same else 1, volts=e['led']['volts']))
                        entries.append((port, b, run[a][0], part, e['coords'], strs, e['groups'] if same else None))
                        start += n
                        if start < len(idx):
                            split = True
                            port = len(used)
                    if split:
                        self.warnings.append('%s is longer than one port can drive, so it is split. Run a new data wire to each split point in the wiring list.' % name)
                    first += len(idx)
                    a = z
                nxt = port + 1
        for q, e in zip(self.shapes, pre):
            spacing = e['led']['spacing']
            if e['fit'] == 'count' and q['actual'] > spacing / 1000 * 1.02 and q['leds'] > q['strings']:
                self.warnings.append('%s: the LEDs are %.0f mm apart but %s are made with %.0f mm. Add LEDs, or pick a wider spacing.'
                                     % (q['name'], q['actual'] * 1000, 'these LEDs', spacing))
        self.warnings = list(dict.fromkeys(self.warnings))
        self.wires = self._drawing(pre, runs_of, made, starts)

        # flat pixel order: port, then position on the port
        order_ = sorted(range(len(entries)), key=lambda i: entries[i][:2])
        f = dict(c=[], h=[], col=[], pix=[], span=[], along=[], str=[], idx=[], fold=[], port=[], at=[], shape=[], pos=[])
        lp, li, ls = [], [], []
        flat = 0
        by_port = {}
        for i in order_:
            port, b, si, part, coords, strs, groups = entries[i]
            seg = self.segments[i]
            seg['flat'] = flat
            ks, ii = np.array([k for k, _ in part]), np.array([x for _, x in part])
            for k in sorted(set(ks.tolist()), key=ks.tolist().index):
                w = ii[ks == k]
                c = coords[k]
                for key in ('c', 'h', 'col', 'pix', 'span', 'along'):
                    f[key].append(c[key][w])
                f['pos'].append(strs[k][w])
                f['str'].append(np.full(len(w), k))
                f['idx'].append(w)
                f['fold'].append(np.full(len(w), groups or 0))            # string k also feeds strings k + fold, k + 2 fold...
                base = flat + int(np.nonzero(ks == k)[0][0])
                for kk in (range(k, len(strs), groups) if groups else [k]):      # strings that share this data
                    ok = w < len(strs[kk])
                    lp.append(strs[kk][w[ok]])
                    li.append(base + np.nonzero(ok)[0])
                    ls.append(np.full(int(ok.sum()), si))
            n0 = by_port.get(port, 0)
            f['port'].append(np.full(len(part), port))
            f['at'].append(n0 + np.arange(len(part)))
            f['shape'].append(np.full(len(part), si))
            by_port[port] = n0 + len(part)
            flat += len(part)
        self.segments = [self.segments[i] for i in order_]
        cat = lambda v, w=1: np.concatenate(v) if v else np.zeros((0, 3) if w == 3 else 0)      # noqa: E731
        self.M = flat
        self.f = {k: cat(v, 3 if k == 'pos' else 1) for k, v in f.items()}
        for k in ('port', 'at', 'shape', 'col', 'pix', 'str', 'idx', 'fold'):
            self.f[k] = self.f[k].astype(np.int64)
        self.f['plen'] = np.array([by_port[p] for p in self.f['port'].tolist()], np.int64)
        self.led_pos, self.led_px, self.led_shape = cat(lp, 3), cat(li).astype(np.int64), cat(ls).astype(np.int64)
        self.used = used
        self.ports = len(used)
        self.controllers = max(1, -(-self.ports // dev['ports']))
        for s in self.shapes:
            s.pop('_', None)
        mixed = {}
        for s in self.segments:
            mixed.setdefault(s['port'], set()).add(s['volts'])
        for p, v in sorted(mixed.items()):
            if len(v) > 1:
                self.warnings.append('Port %d has LEDs with different voltages on it. Join only the data and ground wires between them.' % (p + 1))
        self._spaces, self._seen = {}, {}

    def _join(self, pre, joins):
        """Port runs [[(shape, string, runs backwards)]] for each shape, after the joins made by hand. A join links the end of one string to another."""
        nxt, prev, rev, rank = {}, {}, {}, {}
        for si, d in enumerate(pre):
            for run in d['runs']:
                last = None
                for k, back in run:
                    n = (si, k)
                    rev[n], prev[n], rank[n] = back, last, len(rank)
                    if last:
                        nxt[last] = n
                    last = n
        ids, made = {s['id']: i for i, s in enumerate(self.shapes)}, set()

        def find(text):
            sid, _, k = str(text or '').rpartition(':')
            n = (ids.get(sid), int(k) if k.isdigit() else -1)
            return n if n in rev else None
        for j in [j for j in (joins or [])[:5000] if isinstance(j, dict)]:
            b, a = find(j.get('to')), find(j.get('from'))
            if b is None or j.get('from') and a is None:              # a string that is no longer there
                continue
            if any(n and pre[n[0]]['same'] for n in (a, b)):
                self.warnings.append('Strings split from one wire can\'t be joined by hand. Change how their strings are joined in Wiring first.')
                continue
            at = a
            while at and at != b:
                at = prev[at]
            if at:                                                     # b already leads to a
                self.warnings.append('A join was left out because it would make a loop.')
                continue
            if prev[b]:
                nxt.pop(prev[b])
            if a and a in nxt:
                prev[nxt[a]] = None
                made.discard(nxt.pop(a))
            prev[b], rev[b] = a, bool(j.get('rev'))
            made.discard(b)
            if a:
                nxt[a] = b
                made.add(b)
        out = [[] for _ in pre]
        for n in sorted((n for n in rank if not prev[n]), key=rank.get):
            run, m = [], n
            while m:
                run.append(m + (rev[m],))
                m = nxt.get(m)
            out[n[0]].append(run)
        return out, made

    def _power(self, si, e, run):
        """Where power goes in: at the next string when the ones before it use up a feed, and along strings that are too long.
        Taps go on the end of the string nearest to where the port's data wire arrives, so flipped strings don't need power at the far end."""
        limit, strs, shape = e['tap'], e['strs'], self.shapes[si]
        for copy in (range(len(range(run[0][1], len(strs), e['groups']))) if e['same'] else [0]):
            tap, origin = None, None
            for _, k, back in run:
                k += copy * e['groups']
                n = len(strs[k])
                first, last = (strs[k][-1], strs[k][0]) if back else (strs[k][0], strs[k][-1])
                if origin is None:
                    origin = first
                turn = e['tap_at'] != 'data' and np.linalg.norm(last - origin) < np.linalg.norm(first - origin) - 0.1 * np.linalg.norm(last - first)
                far = bool(back) != bool(turn)                         # count from the last pixel of the string
                parts = -(-n // limit)
                if parts == 1 and tap and tap['px'] + n <= limit:
                    tap['px'] += n
                    continue
                self.own_tap.add((si, k))
                for j in range(parts):
                    a, b = j * n // parts, (j + 1) * n // parts
                    tap = dict(shape=si, string=k + 1, pixel=n - a if far else a + 1, px=b - a, at=strs[k][n - 1 - a if far else a])
                    self.taps.append(tap)
                if parts > 1:
                    tap = None
        mine = [t['px'] for t in self.taps if t['shape'] == si]
        shape['feeds'], shape['feed_px'] = len(mine), max(mine)

    def _drawing(self, pre, runs_of, made, starts):
        """Every string from where data enters to where it leaves, and the wires between them, for the 3D view."""
        dot = lambda p: [round(float(v), 4) for v in p]                # noqa: E731
        strings, links, tail, head = [], [], {}, {}
        fine = max(8, min(160, 4000 // max(sum(len(e['strs']) for e in pre), 1)))       # points to draw along each string
        for g in self.segments:
            for k in g['strings']:
                head.setdefault((g['shape'], k - 1), g)
        for run in (r for rs in runs_of for r in rs):
            last = was = None
            for si, k, back in run:
                e, port = pre[si], head[si, k]['port']
                onto = last is None and head[si, k]['byte'] and tail.get(port)           # carries on from another shape on the same port
                for kk in (range(k, len(e['strs']), e['groups']) if e['same'] else [k]):
                    q = e['strs'][kk][::-1] if back else e['strs'][kk]
                    m = max(0, (len(q) - 1) // 2)
                    strings.append(dict(shape=si, str=kk, rev=back, a=dot(q[0]), b=dot(q[-1]), mid=[dot(q[m]), dot(q[min(m + 1, len(q) - 1)])], fed=last is not None, same=e['same'],
                                        port=port + 1, label=port != was and not onto, copy=(kk - k) // e['groups'] if e['same'] else 0, tap=(si, kk) in self.own_tap,
                                        path=[dot(q[i]) for i in sorted({round(v) for v in np.linspace(0, len(q) - 1, min(len(q), fine))})]))
                    if kk != k:
                        links.append(dict(a=dot(e['strs'][k][0]), b=dot(q[0]), kind='split', port=port + 1, power=False))
                q = e['strs'][k][::-1] if back else e['strs'][k]
                if onto:
                    links.append(dict(a=dot(onto[0]), b=dot(q[0]), kind='run', port=port + 1, power=False))
                if last is not None and (si, k, len(q) - 1 if back else 0) not in starts:
                    links.append(dict(a=dot(last), b=dot(q[0]), kind='hand' if (si, k) in made else 'run', port=port + 1, power=(si, k) not in self.own_tap))
                last, was = q[-1], max((g['port'] for g in self.segments if g['shape'] == si and k + 1 in g['strings']), default=port)
                tail[was] = [last]
        return dict(strings=strings, links=links)

    @staticmethod
    def _native(sh, prm, strs, raw, k, groups, pitch):
        """Coordinates of string k within its own shape. c goes around or across and wraps, h goes from 0 to 1."""
        q, n, t = strs[k], len(strs[k]), sh['type']
        i = np.arange(n)
        u = i / max(n - 1, 1)
        if sh.get('reverse'):
            u = u[::-1]
        span = np.full(n, max(n - 1, 1) if n > 1 else 0)
        out = dict(c=np.full(n, k / groups), h=u, col=np.full(n, k), pix=i, span=span, along=i / max(n - 1, 1))
        if t == 'tree':
            out['h'] = u if prm['feed'] == 'bottom' else 1 - u
        elif t == 'curtain':
            ln = np.linalg.norm(raw[k][0][1] - raw[k][0][0])
            out['h'] = 1 - u * ln / prm['drop']
            out['span'] = np.full(n, prm['drop'] / pitch)
        elif t == 'matrix' and prm['run'] == 'side to side':
            out.update(c=u * 0.999999, h=np.full(n, k / max(len(strs) - 1, 1)), col=i, pix=np.full(n, k), span=np.full(n, max(len(strs) - 1, 1)))
        elif t in ('spiral', 'box'):
            ext = prm['height']
            h = np.clip(q[:, 1] / ext + 0.5, 0, 1)
            if t == 'spiral':
                c = np.mod(np.arctan2(q[:, 0], q[:, 2]) / (2 * np.pi), 1.0)
            else:
                c = np.clip(q[:, 0] / prm['width'] + 0.5, 0, 1) * 0.999999
            out.update(c=c, h=h, col=np.floor(c * 24).astype(np.int64), pix=i + k * 100000, span=np.full(n, ext / pitch))
        elif not SHAPES[t]['multi']:
            out['c'] = u * (n - 1) / n if n > 1 else u
        return out

    def _inside(self, part):
        """Pixels on strings a to b, between pixel p and pixel q of each string (all counted from 1)."""
        a, b, p, q = part
        f = self.f
        k, fold = f['str'] + 1, np.maximum(f['fold'], 1)
        n = np.array([s['strings'] for s in self.shapes], np.int64)[f['shape']] if self.M else k
        k = np.where(f['fold'] > 0, k + np.maximum(0, -(-(a - k) // fold)) * fold, k)
        return (k >= a) & (k <= np.minimum(b, n)) & (f['idx'] + 1 >= p) & (f['idx'] + 1 <= q)

    def seen(self, view):
        """One position for each pixel. When strings share data, it is the copy nearest to someone looking from that side."""
        axis = {'side': 0, 'top': 1}.get(view, 2)
        if axis not in self._seen:
            o = np.lexsort((np.round(self.led_pos[:, axis], 4), self.led_px))
            last = np.searchsorted(self.led_px[o], np.arange(self.M), side='right') - 1
            self._seen[axis] = self.led_pos[o[last]]
        return self._seen[axis]

    def space(self, mapping='each', targets=None, part=None):
        """(Space, flat pixel numbers) for an effect. targets: shape ids, or None for everything."""
        key = (mapping, tuple(targets) if targets else None, part)
        if key in self._spaces:
            return self._spaces[key]
        f = self.f
        if targets:
            ids = [i for i, s in enumerate(self.shapes) if s['id'] in targets]
            sel = np.nonzero(np.isin(f['shape'], ids))[0]
        else:
            sel = np.arange(self.M)
        if part:
            sel = sel[self._inside(part)[sel]]
        g = {k: v[sel] for k, v in f.items()}
        c, h, col, span = g['c'], g['h'], g['col'], g['span']
        if part and mapping in ('each', 'strings'):                   # the effect fills the chosen part, not the whole string
            h, c, span, along = h.astype(float), c.astype(float), span.astype(float), g['along'].astype(float)
            for i in np.unique(g['shape']):
                m = g['shape'] == i
                for v in (h, along):
                    lo, size = v[m].min(), v[m].max() - v[m].min()
                    if size > 1e-9:
                        v[m] = (v[m] - lo) / size
                        if v is h:
                            span[m] *= size
                cols = np.unique(c[m])
                if len(cols) > 1:
                    c[m] = (c[m] - cols[0]) / (cols[-1] - cols[0]) * (1 - 1 / len(cols))
            g['along'] = along
        if mapping in ('across', 'around') and len(sel):
            p = self.seen('front')[sel] if mapping == 'across' else g['pos']
            lo, hi = p.min(0), p.max(0)
            size = np.maximum(hi - lo, 1e-6)
            h = (p[:, 1] - lo[1]) / size[1] if hi[1] - lo[1] > 1e-3 else np.zeros(len(p))
            if mapping == 'across':
                c = (p[:, 0] - lo[0]) / size[0] * 0.999999 if hi[0] - lo[0] > 1e-3 else np.zeros(len(p))
            else:
                mid = (lo + hi) / 2
                c = np.mod(np.arctan2(p[:, 0] - mid[0], p[:, 2] - mid[2]) / (2 * np.pi), 1.0)
            col = np.floor(c * 32).astype(np.int64)
            pitch = np.array([s['led']['spacing'] / 1000 for s in self.shapes])[g['shape']]
            span = np.full(len(p), max(1.0, (hi[1] - lo[1]) / float(np.median(pitch))))
            g['pix'] = sel
        elif mapping == 'strings' and len(sel):
            h = g['along']
            c = col / (col.max() + 1)
        space = Space(c, h, col, g['pix'], span, g['port'], g['at'], g['plen'])
        space.locate(self, sel)
        if len(self._spaces) > 60:
            self._spaces.clear()
        self._spaces[key] = (space, sel)
        return self._spaces[key]


def part_of(clip):
    """(first string, last string, first pixel, last pixel) a clip is limited to, or None."""
    p = clip.get('part')
    if not p:
        return None
    v = tuple(int(num(p.get(k), 1, 100000, d)) for k, d in (('s0', 1), ('s1', 100000), ('p0', 1), ('p1', 100000)))
    v = (min(v[:2]), max(v[:2]), min(v[2:]), max(v[2:]))
    return None if v == (1, 100000, 1, 100000) else v


_cache = OrderedDict()


def compiled(layout, tree):
    key = json.dumps([layout, tree.get('device'), tree.get('lights')], sort_keys=True)
    r = _cache.get(key)
    if r is None:
        r = Compiled(layout, tree)
        _cache[key] = r
        while len(_cache) > 6:
            _cache.popitem(last=False)
    return r


def of_show(show, tree):
    return compiled(show.get('layout') or from_tree(tree), tree)
