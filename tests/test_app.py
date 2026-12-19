"""Checks the file writer, the layout engine, the build plan and the Art-Net output without any hardware.

Run:  docker build -t led-show-maker -f app/Dockerfile . && docker run --rm -v ./tests:/tests:ro led-show-maker python /tests/test_app.py
"""
import os
import socket
import struct
import sys
import tempfile
import time
import zipfile

for root in ('/opt/k16', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')):
    sys.path[:0] = [os.path.join(root, 'app'), os.path.join(root, 'k16tool')]
import numpy as np      # noqa: E402
import artnet           # noqa: E402
import devices          # noqa: E402
import effects          # noqa: E402
import layout           # noqa: E402
import ledimport        # noqa: E402
import media            # noqa: E402
import plan             # noqa: E402
import render           # noqa: E402
import starter          # noqa: E402
import studio           # noqa: E402


def clip(effect, duration, **params):
    return dict(effect=effect, duration=duration, fade=0, seed=1, params=params)


def shape(type, led='ws2815-60', **kw):
    d = {s['type']: s for s in layout.catalog()}[type]
    s = dict(id=type, name=type, type=type, led=led, pos=[0, 1, 0], rot=[0, 0, 0], order=None, fit='spacing', count=50, perPort=0,
             share='one after another', zigzag=False, chain=False, port=0, reverse=False, params={p['name']: p['default'] for p in d['params']})
    s.update(kw)
    return s


def compare_files(show, tmp):
    """Export, read every file back and compare every byte with what the renderer made."""
    tree = render.tree_of(show)
    comp = layout.of_show(show, tree)
    dev = comp.dev
    out = os.path.join(tmp, 'out')
    render.export_show(show, out, tag=ledimport.make_tag('ab' * 16, 'Test'))
    names = ['out']
    if render.is_zip(dev, comp):
        with zipfile.ZipFile(out) as z:
            z.extractall(tmp)
            names = sorted(n for n in z.namelist() if n.lower().endswith('.led'))
    P = len(show['programs'])
    assert len(names) == comp.controllers * (P if dev['files'] == 'programs' else 1), names
    wants = [render.to_wire(render.render_program(p, tree, 0, render.program_frames(p, tree['fps']), comp), tree, comp) for p in show['programs']]
    for k, fn in enumerate(names):
        r = ledimport.LedReader(os.path.join(tmp, fn))
        assert r.tag['name'] == 'Test'
        c, progs = (k // P, [k % P]) if dev['files'] == 'programs' else (k, range(P))
        for i, p in enumerate(progs):
            want = wants[p]
            got = r.wire(i, np.arange(len(want)))
            assert r.progs[i]['nframes'] == len(want)
            part = want[:, c * dev['ports']:(c + 1) * dev['ports']]
            n = min(got.shape[2], part.shape[2])
            assert np.array_equal(got[:, :part.shape[1], :n], part[:, :, :n]) and not part[:, :, n:].any() and wants[p].any()
    for w in wants:                                                      # importing and exporting again changes nothing
        assert np.array_equal(render.to_wire(render.from_wire(w, tree, comp), tree, comp), w)
    return comp


PROGRAMS = [dict(name='one', clips=[clip('spiral', 1, rainbow=True), clip('solid', 0.4)]), dict(name='two', clips=[clip('tester', 1.6, seconds=0.2)])]


def check_old_shows():
    """Shows from before the shape designer have no layout."""
    for dev, d in devices.DEVICES.items():
        for order in ('RGBW', 'GRBW', 'WRGB', 'GRB'):
            for lights in (512, 1024):
                with tempfile.TemporaryDirectory() as tmp:
                    compare_files(dict(tree=dict(device=dev, ports=d['ports'], pixels=lights * 3 // len(order), mirror=1, order=order, fps=25, lights=lights), programs=PROGRAMS), tmp)
        print('ok old show', dev)


def check_designs():
    led = {'ws2815-60': 3}
    shapes = [shape('tree', 'bullet-12v-100'), shape('star'), shape('matrix', zigzag=True), shape('cane', 'sk6812-60', chain=False, reverse=True),
              shape('path', points=[[0, 0, 0], [2, 1, 0], [4, 0, 0]], params=dict(closed='open'))]
    ids = {x['id'] for x in layout.leds.LEDS}
    for s in shapes:
        if s['led'] not in ids:
            s['led'] = next(x['id'] for x in layout.leds.LEDS if len(x['order']) == 4)
    del led
    progs = PROGRAMS + [dict(name='layers', clips=[clip('spiral', 1, rainbow=True), dict(clip('sparkle', 1), over=True, targets=['star', 'matrix'], blend='add', map='across')])]
    for dev in devices.DEVICES:
        for count in (1, 3):
            design = [dict(s, id='%s%d' % (s['id'], i), pos=[i * 3, 1, 0]) for i in range(count) for s in shapes]
            for s in design:
                s['name'] = s['id']
            p2 = [dict(p, clips=[dict(c, targets=[t + '0' for t in c['targets']]) if c.get('targets') else c for c in p['clips']]) for p in progs]
            with tempfile.TemporaryDirectory() as tmp:
                comp = compare_files(dict(tree=dict(device=dev, fps=25, lights=1024), layout=dict(unit='ft', leds=[], shapes=design), programs=p2), tmp)
            print('ok design', dev, comp.M, 'pixels', comp.ports, 'ports', comp.controllers, 'controllers')
    for t in (s['type'] for s in layout.catalog()):
        pts = dict(points=[[0, 0, 0], [1, 1, 0]]) if t == 'path' else {}
        comp = layout.of_show(dict(layout=dict(shapes=[shape(t, **pts)])), render.tree_of(dict(tree=dict(device='k16'))))
        assert comp.M > 0 and np.isfinite(comp.led_pos).all(), t
    print('ok every shape')


def check_plan():
    """100 ft of 60 per metre, 12 V strip."""
    s = shape('line', params=dict(length=30.48))
    tree = render.tree_of(dict(tree=dict(device='k16')))
    comp = layout.of_show(dict(layout=dict(shapes=[s])), tree)
    led = layout.leds.BY_ID['ws2815-60']
    p = plan.make(comp, tree, dict(level=100, reserve=20))
    assert abs(p['leds'] - 30.48 * 60) <= 1, p['leds']
    assert abs(p['watts'] - p['leds'] * led['watts']) < 1e-6
    sup = p['supplies'][0]
    assert sup['volts'] == 12 and sup['size'] * sup['count'] * 0.8 >= p['watts'] and sup['size'] * (sup['count'] - 1) * 0.8 < p['watts']
    assert sum(w['pixels'] for w in p['wiring']) == p['pixels']
    print('ok plan', p['leds'], 'LEDs', round(p['watts']), 'W', sup['count'], 'x', sup['size'], 'W')


def check_artnet():
    """Listens on this machine as if it were the controller."""
    rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    rx.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 22)
    rx.bind(('127.0.0.1', artnet.PORT))
    rx.settimeout(2)
    show = dict(starter.SHOW, live=dict(ips=['127.0.0.1'], first=5, rate=20, sync=True))
    tree = render.tree_of(show)
    comp = layout.of_show(show, tree)
    prog = show['programs'][0]
    want = render.to_wire(render.render_program(prog, tree, 40, 41, comp), tree, comp)[0]
    artnet.player.start(show, prog, 1.0, True)                             # paused at 1 s = frame 40
    patch = artnet.player.run.patch
    got, syncs, t0, n = {}, 0, time.time(), 0
    while time.time() - t0 < 2:
        d = rx.recv(2000)
        assert d[:8] == b'Art-Net\0'
        op, = struct.unpack('<H', d[8:10])
        if op == 0x5200:
            syncs += 1
            continue
        u, size = struct.unpack('<H', d[14:16])[0], struct.unpack('>H', d[16:18])[0]
        assert op == 0x5000 and d[11] == 14 and size == len(d) - 18 == 510 and d[12]
        got[u] = d[18:]
        n += 1
    assert sorted(got) == list(range(5, 5 + patch.universes)) and patch.universes == comp.ports * patch.per
    for port in range(comp.ports):
        data = b''.join(got[5 + port * patch.per + i] for i in range(patch.per))
        assert data[:want.shape[1]] == want[port].tobytes()[:len(data)] and any(want[port])
    rate = syncs / 2
    assert 17 < rate < 23, rate
    artnet.player.stop()
    time.sleep(0.2)
    rx.setblocking(False)
    last = {}
    try:
        while True:
            d = rx.recv(2000)
            if d[9] == 0x50:
                last[d[14]] = d[18:]
    except BlockingIOError:
        pass
    assert len(last) == patch.universes and not any(any(x) for x in last.values())         # lights go off at the end
    for bad in ('8.8.8.8', 'lights', ''):
        try:
            artnet.player.start(dict(show, live=dict(ips=[bad])), prog)
            raise SystemExit('accepted ' + bad)
        except ValueError:
            pass
    print('ok Art-Net', patch.universes, 'universes', rate, 'frames per second')


def check_tester():
    tree = render.tree_of(dict(tree=dict(device='k16', ports=12, pixels=50, mirror=1)))
    comp = layout.of_show({}, tree)
    for pattern in ('solid', 'red, green, blue, white', 'fill up', 'single dot'):
        f = render.render_program(dict(clips=[clip('tester', 60, pattern=pattern)]), tree, 0, 60 * int(tree['fps']), comp)[::20]
        lit = render.to_wire(f, tree, comp).any(axis=2)
        assert (lit.sum(1) == 1).all() and lit.any(0).sum() == 12
    print('ok string tester')


def check_parts():
    """A clip on strings 2-3 and pixels 5-10 lights those and nothing else."""
    tree = render.tree_of(dict(tree=dict(device='k16', lights=1024)))
    for share, per in (('one after another', 2), ('same data', 2)):
        show = dict(layout=dict(shapes=[shape('matrix', share=share, perPort=per, fit='count', count=20, params=dict(strings=8, width=2, height=1, run='up and down'))]))
        comp = layout.of_show(show, tree)
        c = dict(clip('solid', 1, color=[255, 0, 0, 0]), part=dict(s0=2, s1=3, p0=5, p1=10))
        on = render.render_program(dict(clips=[c]), tree, 0, 1, comp)[0].any(-1)
        k, i = comp.f['str'] + 1, comp.f['idx'] + 1
        assert np.array_equal(on, np.isin(k, (2, 3)) & (i >= 5) & (i <= 10)) and on.sum() == 12
        if share == 'same data':                                           # string 6 shares its wire with string 2
            c['part'] = dict(s0=6, s1=6)
            on = render.render_program(dict(clips=[c]), tree, 0, 1, comp)[0].any(-1)
            assert np.array_equal(on, k == 2)
    print('ok strings and pixels')


def check_studio():
    """Motion builder, painting and pictures land on the right lights."""
    from PIL import Image
    tree = render.tree_of(dict(tree=dict(device='k16', fps=20)))
    show = dict(layout=dict(shapes=[shape('matrix', fit='count', count=20, params=dict(strings=20, width=2, height=2, run='up and down'))]))
    comp = layout.of_show(show, tree)
    pos = comp.f['pos'] - comp.led_pos.min(0)
    X, Y = pos[:, 0] / pos[:, 0].max(), pos[:, 1] / pos[:, 1].max()

    def draw(c, frame=0):
        return render.render_program(dict(clips=[c]), tree, frame, frame + 1, comp)[0]
    red = [255, 0, 0, 0]
    ball = dict(type='ball', soft=0, loop='once', ease='steady', keys=[dict(t=0, x=0, y=0, size=0.2, color=red), dict(t=2, x=1, y=1, size=0.2, color=red)])
    for f, at in ((0, 0), (20, 0.5), (40, 1), (60, 1)):
        on = draw(clip('motion', 5, pieces=[ball]), f)[:, 0] > 0.5
        assert on.any() and np.hypot(X[on] - at, Y[on] - at).max() < 0.21, f
    assert np.array_equal(draw(clip('motion', 9, pieces=[dict(ball, loop='bounce')]), 60), draw(clip('motion', 9, pieces=[dict(ball, loop='bounce')]), 20))
    for kind in studio.KINDS:
        for view in studio.VIEWS:
            for each in (False, True):
                v = render.render_program(dict(clips=[clip('motion', 2, view=view, each=each, pieces=[dict(ball, type=kind, trail=0.3)])]), tree, 0, 40, comp)
                assert np.isfinite(v).all() and v.max() <= 1
    # a tree whose opposite strings share a wire: a ball crosses the whole front, not just one half
    two = dict(tree=dict(device='k16', ports=12, pixels=50, mirror=2, fps=20))
    t2 = render.tree_of(two)
    c2 = layout.of_show({}, t2)
    wide = [dict(t=0, x=0, y=0.1, size=0.1, color=red), dict(t=2, x=1, y=0.1, size=0.1, color=red)]
    hits = render.render_program(dict(clips=[clip('motion', 2, pieces=[dict(ball, keys=wide)])]), t2, 0, 40, c2)[..., 0] > 0.5
    front = c2.seen('front')
    assert (front[:, 2] > -1e-3).all() and front[:, 0].min() < -1 and front[:, 0].max() > 1
    assert hits[3:8].any() and hits[33:38].any() and front[hits[3:8].any(0), 0].max() < 0 < front[hits[33:38].any(0), 0].min()
    # painting: string 3, lights 2 to 4 green, then everything off
    green = dict(s=0.5, px={'matrix': ['', '', '1:,3:00ff0000']})
    got = draw(clip('paint', 2, frames=[green, dict(s=0.5, px={})]))
    assert np.array_equal(got[:, 1] > 0.5, (comp.f['str'] == 2) & (comp.f['idx'] >= 1) & (comp.f['idx'] <= 3))
    assert not draw(clip('paint', 2, frames=[green, dict(s=0.5, px={})]), 10).any()
    assert abs(draw(clip('paint', 2, change='fade', frames=[green, dict(s=0.5, px={})]), 5)[:, 1].max() - 0.5) < 0.02
    under = [clip('solid', 2, color=[0, 0, 255, 0]), dict(clip('paint', 2, frames=[green]), over=True)]     # unpainted lights show the layer below
    v = render.render_program(dict(clips=under), tree, 0, 1, comp)[0]
    assert (v[:, 1] > 0.5).sum() == 3 and (v[:, 2] > 0.5).sum() == comp.M - 3
    # a picture with a red left half and a blue right half
    with tempfile.TemporaryDirectory() as tmp:
        media.FOLDER = tmp
        im = np.zeros((40, 40, 3), np.uint8)
        im[:, :20, 0] = im[:, 20:, 2] = 255
        im[:8] = 0
        Image.fromarray(im).save(tmp + '/a.png')
        m = media.add(tmp + '/a.png', 'a.png')
        v = draw(clip('picture', 1, media=m['id']))
        low = Y < 0.7
        assert (v[(X < 0.4) & low, 0] > 0.9).all() and (v[(X > 0.6) & low, 2] > 0.9).all() and v[Y > 0.95].max() < 0.1
        v = draw(clip('picture', 1, media=m['id'], turn=180))                # upside down
        assert (v[(X > 0.6) & (Y > 0.3), 0] > 0.9).all() and v[Y < 0.05].max() < 0.1
        v = draw(clip('picture', 1, media=m['id'], w=0.5))
        assert not v[(X < 0.2) | (X > 0.8)].any() and v[(abs(X - 0.4) < 0.08) & (abs(Y - 0.45) < 0.1), 0].min() > 0.9
        gif = [Image.new('RGB', (30, 20), c) for c in ('red', 'lime')]
        gif[0].save(tmp + '/b.gif', save_all=True, append_images=gif[1:], duration=[500, 1000], loop=0)
        g = media.add(tmp + '/b.gif', 'b.gif')
        assert g['frames'] == 30 and draw(clip('picture', 3, media=g['id']), 9)[:, 0].max() > 0.9 and draw(clip('picture', 3, media=g['id']), 11)[:, 1].max() > 0.9
        import av
        with av.open(tmp + '/c.mp4', 'w') as box:
            st = box.add_stream('mpeg4', rate=10)
            st.width, st.height, st.pix_fmt = 64, 48, 'yuv420p'
            for i in range(20):
                box.mux(st.encode(av.VideoFrame.from_ndarray(np.full((48, 64, 3), [255 * (i < 10), 0, 255 * (i >= 10)], np.uint8), format='rgb24')))
            box.mux(st.encode(None))
        c = media.add(tmp + '/c.mp4', 'c.mp4')
        assert 36 <= c['frames'] <= 42 and draw(clip('picture', 3, media=c['id']), 5)[:, 0].max() > 0.8 and draw(clip('picture', 3, media=c['id']), 30)[:, 2].max() > 0.8, c
        with open(tmp + '/x.txt', 'w') as fh:
            fh.write('not a picture')
        try:
            media.add(tmp + '/x.txt', 'x.txt')
            raise SystemExit('accepted a text file')
        except ValueError:
            pass
    print('ok clip designer')


def check_joins():
    """Strings joined by hand: which port, order and direction, and where power goes in."""
    tree = render.tree_of(dict(tree=dict(device='k16', lights=1024)))
    a = shape('matrix', perPort=1, fit='count', count=20, tap=40, params=dict(strings=6, width=2, height=1, run='up and down'))
    b = shape('line', id='line', name='line', fit='count', count=30)

    def make(*joins, **kw):
        c = layout.of_show(dict(layout=dict(shapes=[dict(a, **kw), b], joins=[dict(to=t, rev=r, **{'from': f}) for f, t, r in joins])), tree)
        runs = {}
        for port, sh, k, i in zip(*(c.f[x].tolist() for x in ('port', 'shape', 'str', 'idx'))):
            run = runs.setdefault(port, [])
            if not run or run[-1][:2] != [sh, k]:
                run.append([sh, k, i])
        return c, list(runs.values())
    _, r = make()
    assert len(r) == 7 and all(len(x) == 1 for x in r)
    c, r = make(('matrix:0', 'matrix:1', True), ('matrix:1', 'matrix:2', False), ('matrix:2', 'line:0', True))      # up, down, up, then on to the line
    assert r[0] == [[0, 0, 0], [0, 1, 19], [0, 2, 0], [1, 0, 29]] and len(r) == 4
    assert c.segments[0]['flipped'] == [2] and c.segments[1]['byte'] == 180 and len(c.led_px) == c.M == 150
    links = [x for x in c.wires['links'] if x['kind'] == 'hand']
    assert len(links) == 3 and links[0]['a'][1] == links[0]['b'][1] and links[1]['a'][1] == links[1]['b'][1]               # top to top, bottom to bottom
    taps = [(t['shape'], t['string'], t['pixel'], t['px']) for t in c.taps]
    assert taps[:3] == [(0, 1, 1, 40), (0, 3, 1, 20), (1, 1, 30, 30)], taps
    assert sum(t['px'] for t in c.taps) == 150 and c.shapes[0]['feeds'] == 5
    _, r = make(('matrix:0', 'matrix:1', True), ('matrix:0', 'matrix:3', True))                     # the second join replaces the first
    assert r[0] == [[0, 0, 0], [0, 3, 19]] and [[0, 1, 19]] in r
    c, r = make(('matrix:0', 'matrix:1', True), ('matrix:1', 'matrix:0', True))
    assert r[0] == [[0, 0, 0], [0, 1, 19]] and any('loop' in w for w in c.warnings)
    _, r = make(('', 'matrix:2', True), perPort=0, zigzag=True)                                      # cut in the middle of a run, and flip
    assert r[0] == [[0, 0, 0], [0, 1, 19]] and r[1][0] == [0, 2, 19] and len(r[1]) == 4
    c, _ = make(('matrix:0', 'matrix:1', True), perPort=2, share='same data')
    assert any('split from one wire' in w for w in c.warnings)
    long = layout.of_show(dict(layout=dict(shapes=[dict(b, count=250, tap=100)])), tree)
    assert [t['pixel'] for t in long.taps] == [1, 84, 167] and max(t['px'] for t in long.taps) == 84
    c, _ = make(perPort=2, zigzag=True, tap=0, led='seed-12v-rgbw-100', count=90)                        # up and down, one tap for each string
    assert all(t['pixel'] == 1 for t in c.taps) and len(c.taps) == 7, c.taps                         # all at the bottom, by the ports
    assert [x['power'] for x in c.wires['links']] == [False] * 3 and [w['label'] for w in c.wires['strings']] == [True, False] * 3 + [True]
    c, _ = make(perPort=2, zigzag=True, tap=0, led='seed-12v-rgbw-100', count=90, tapAt='data')
    assert [t['pixel'] for t in c.taps[:6]] == [1, 90] * 3
    c, _ = make(perPort=2, zigzag=True, tap=100)
    assert [x['power'] for x in c.wires['links']] == [True] * 3                                      # 40 pixels on one tap: power goes through the join
    c, _ = make(perPort=2, share='same data')
    assert [w['port'] for w in c.wires['strings'][:6]] == [1, 1, 2, 2, 3, 3] and all(w['label'] for w in c.wires['strings'])
    print('ok joins and power taps')


if __name__ == '__main__':
    check_joins()
    check_parts()
    check_studio()
    check_tester()
    check_plan()
    check_artnet()
    check_designs()
    check_old_shows()
