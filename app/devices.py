"""Controllers the app can export for.

Only the K16 output has been played on real hardware. The 8-port formats follow the same exporter: the one-file-per-
program layout matches LedMagic's own 8-port sample exports, and the single-file layout is the K16's with one port group.
"""

DEVICES = {
    'k16': dict(label='K16 (16 ports)', short='K16', ports=16, groups=2, files='card', tested=True,
                note='Tested on a CANRIA K16 ARTNET+DMX (LedMagic model K-16000-ALL).'),
    'k8': dict(label='K8 (8 ports), one file per program', short='K8', ports=8, groups=1, files='programs', tested=False,
               note='Not yet tested on a real K8. Same layout as LedMagic\'s own 8-port exports (model K-8000-ALL is the '
                    'likely match). Try this one first.'),
    'k8card': dict(label='K8 (8 ports), single card file', short='K8', ports=8, groups=1, files='card', tested=False,
                   note='Not yet tested on a real K8. Uses the K16\'s single-file layout with 8 ports. Try it if the '
                        'one-file-per-program export does not play.'),
}


def catalog():
    return [dict(id=k, **v) for k, v in DEVICES.items()]


def check_tree(t):
    """Raise ValueError when the settings do not fit the controller."""
    d = DEVICES.get(t.get('device'))
    if d is None:
        raise ValueError('unknown controller')
    order = t.get('order', '')
    if sorted(order) not in (sorted('RGB'), sorted('RGBW')):
        raise ValueError('bad colour order')
    if int(t['lights']) not in (512, 1024):
        raise ValueError('port size must be 512 or 1024')
    if not 1 <= int(t['ports']) <= d['ports']:
        raise ValueError('the %s has %d ports' % (d['short'], d['ports']))
    most = int(t['lights']) * 3 // len(order)
    if not 1 <= int(t['pixels']) <= most:
        raise ValueError('at most %d %s pixels per port in %d mode' % (most, order, int(t['lights'])))
    if not 1 <= float(t['fps']) <= 60:
        raise ValueError('bad frame rate')
    return d
