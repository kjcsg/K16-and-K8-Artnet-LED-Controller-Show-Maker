"""Export with every controller option, read the files back, and compare every byte on the wire.

Run:  docker build -t tree-show-maker -f app/Dockerfile . && docker run --rm -v ./tests:/tests:ro tree-show-maker python /tests/test_roundtrip.py
"""
import os
import sys
import tempfile
import zipfile

for root in ('/opt/k16', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')):
    sys.path[:0] = [os.path.join(root, 'app'), os.path.join(root, 'k16tool')]
import numpy as np      # noqa: E402
import devices          # noqa: E402
import effects          # noqa: E402
import ledimport        # noqa: E402
import render           # noqa: E402


def clip(effect, duration, **params):
    return dict(effect=effect, duration=duration, fade=0, seed=1, params=params)


def check_export(dev, order, lights, tmp):
    d = devices.DEVICES[dev]
    tree = render.tree_of(dict(tree=dict(device=dev, ports=d['ports'], pixels=lights * 3 // len(order), mirror=1,
                                         order=order, fps=25, lights=lights)))
    show = dict(tree=tree, programs=[dict(name='one', clips=[clip('spiral', 1, rainbow=True), clip('solid', 0.4)]),
                                     dict(name='two', clips=[clip('tester', 1.6, seconds=0.2)])])
    out = os.path.join(tmp, 'out')
    render.export_show(show, out, tag=ledimport.make_tag('ab' * 16, 'Test'))
    if d['files'] == 'programs':
        with zipfile.ZipFile(out) as z:
            z.extractall(tmp)
            files = [(ledimport.LedReader(os.path.join(tmp, n)), 0) for n in z.namelist()]
    else:
        r = ledimport.LedReader(out)
        files = [(r, 0), (r, 1)]
    for (r, i), p in zip(files, show['programs']):
        n = render.program_frames(p, tree['fps'])
        want = render.to_wire(render.render_program(p, tree, 0, n), tree)
        got = r.wire(i, np.arange(n))
        assert r.tag['name'] == 'Test' and r.progs[i]['nframes'] == n
        assert np.array_equal(got[:, :, :want.shape[2]], want)
        again = render.to_wire(render.from_wire(got, tree, tree['ports'], tree['pixels']), tree)
        assert np.array_equal(again, want)                     # importing and exporting again changes nothing


def check_tester():
    for pattern in ('solid', 'red, green, blue, white', 'fill up', 'single dot'):
        f = effects.render_clip(clip('tester', 60, pattern=pattern), np.arange(0, 60, 0.5), 12, 50)
        lit = f.any(axis=(2, 3))
        assert (lit.sum(1) == 1).all() and lit.any(0).all()


if __name__ == '__main__':
    for dev in devices.DEVICES:
        for order in ('RGBW', 'GRBW', 'WRGB', 'GRB'):
            for lights in (512, 1024):
                with tempfile.TemporaryDirectory() as tmp:
                    check_export(dev, order, lights, tmp)
                print('ok', dev, order, lights)
    check_tester()
    print('ok string tester')
