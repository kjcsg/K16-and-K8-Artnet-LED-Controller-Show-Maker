"""Shopping and wiring plan for a design: LED counts, power supplies, feed wires and controllers. Estimates only."""
import math

import devices
from leds import num

SUPPLIES = {5: [60, 100, 150, 200, 300, 350], 12: [60, 100, 150, 200, 350, 600], 24: [100, 150, 200, 350, 600]}
WIRE = [(22, 52.96), (20, 33.31), (18, 20.95), (16, 13.17), (14, 8.286), (12, 5.211), (10, 3.277)]      # AWG, ohms per km
AMPS = {22: 3, 20: 5, 18: 7, 16: 10, 14: 15, 12: 20, 10: 30}                                      # cautious limits
FUSES = [1, 2, 3, 5, 7.5, 10, 15, 20, 25, 30]


def supply(volts, need, pick=None):
    """Fewest supplies of one size that carry need watts."""
    sizes = SUPPLIES.get(int(round(volts)), [100, 200, 350, 600])
    if pick and num(pick, 0, 5000, 0) > 0:
        size = num(pick, 1, 5000, 350)
        return size, max(1, math.ceil(need / size - 1e-9))
    n = max(1, math.ceil(need / sizes[-1] - 1e-9))
    return next(s for s in sizes if s * n >= need - 1e-9), n


def wire(amps, volts, metres, loss):
    """Thinnest feed wire that keeps the voltage drop within loss (a fraction). Returns (gauge, drop fraction, good enough)."""
    for awg, ohm in WIRE:
        drop = 2 * metres * ohm / 1000 * amps / volts
        if amps <= AMPS[awg] and drop <= loss:
            return awg, drop, True
    return awg, drop, False


def make(comp, tree, opts=None):
    opts = opts or {}
    level = num(opts.get('level'), 1, 100, 100) / 100               # brightest the LEDs will run
    reserve = num(opts.get('reserve'), 0, 60, 20) / 100
    feed = num(opts.get('feed'), 0.1, 200, 3.0)
    loss = 0.05
    items, power, shop = [], {}, {}
    for s in comp.shapes:
        led = s['led']
        watts = s['leds'] * led['watts'] * level
        per_feed = s['feed_px'] * led['watts'] * level / led['volts']
        awg, drop, ok = wire(per_feed, led['volts'], feed, loss)
        fuse = next((f for f in FUSES if f >= per_feed * 1.25), FUSES[-1])
        items.append(dict(id=s['id'], name=s['name'], type=s['type'], led=led['label'], strings=s['strings'], per_string=s['per_string'], leds=s['leds'],
                          chips=s['leds'] * led['leds'], length=s['length'], volts=led['volts'], watts=watts, amps=watts / led['volts'],
                          feeds=s['feeds'], feed_amps=per_feed, awg=awg, drop=drop * 100, wire_ok=ok, fuse=fuse, spacing=s['actual']))
        p = power.setdefault(led['volts'], dict(volts=led['volts'], watts=0.0, feeds=0))
        p['watts'] += watts
        p['feeds'] += s['feeds']
        b = shop.setdefault(led['id'], dict(label=led['label'], leds=0, length=0.0, led=led, packs=0))
        b['leds'] += s['leds']
        b['length'] += s['length']
        if led['count']:
            b['packs'] += s['leds'] / led['count']
        elif led['reel']:
            b['packs'] += s['leds'] * led['spacing'] / 1000 / led['reel']
    out_shop = []
    for b in shop.values():
        led = b.pop('led')
        packs = math.ceil(b.pop('packs') - 1e-6)
        b['buy'] = ('%d string%s of %d' % (packs, '' if packs == 1 else 's', led['count']) if led['count'] else
                    '%d reel%s of %g m' % (packs, '' if packs == 1 else 's', led['reel']) if led['reel'] else '')
        out_shop.append(b)
    picks = opts.get('supply') or {}
    supplies = []
    for v, p in sorted(power.items()):
        need = p['watts'] / (1 - reserve)
        size, n = supply(v, need, picks.get('%g' % v))
        supplies.append(dict(p, amps=p['watts'] / v, size=size, count=n, load=100 * p['watts'] / (size * n), sizes=SUPPLIES.get(int(round(v)), [100, 200, 350, 600])))
    total = sum(p['watts'] for p in power.values())
    most = max(comp.used, default=0)
    D = comp.dev['ports']
    wiring = [dict(controller=s['port'] // D + 1, port=s['port'] % D + 1, shape=comp.shapes[s['shape']]['name'], shape_id=comp.shapes[s['shape']]['id'], strings=s['strings'], flipped=s['flipped'], first=s['first'] + 1,
                   last=s['first'] + s['count'], pixels=s['count'], copies=s['copies'], order=s['order'], after=s['byte'] > 0) for s in comp.segments]
    taps = [dict(shape_index=t['shape'], shape=comp.shapes[t['shape']]['name'], string=t['string'], pixel=t['pixel'], px=t['px'], volts=comp.shapes[t['shape']]['led']['volts'],
                 amps=t['px'] * comp.shapes[t['shape']]['led']['watts'] * level / comp.shapes[t['shape']]['led']['volts'], at=[round(float(v), 4) for v in t['at']]) for t in comp.taps]
    return dict(taps=taps, items=items, supplies=supplies, shop=out_shop, watts=total, mains=dict(v120=total / 0.85 / 120, v230=total / 0.85 / 230),
                leds=len(comp.led_px), pixels=comp.M, ports=comp.ports, wiring=wiring, level=level * 100, reserve=reserve * 100, feed=feed,
                controllers=[dict(id=k, label=d['short'], ports=d['ports'], count=max(1, -(-comp.ports // d['ports'])))
                             for k, d in devices.DEVICES.items() if k != 'k8card'],
                controller=dict(label=comp.dev['short'], count=comp.controllers, spare=comp.controllers * D - comp.ports),
                port=dict(bytes=most, size=comp.lights, smaller=comp.lights == 1024 and most <= 1536, fps=26 if comp.lights == 1024 else 47))
