"""Starter show created on first run. Colours are [red, green, blue, white] 0-255, lengths are metres."""
R, G, B, W = [255, 0, 0, 0], [0, 255, 0, 0], [0, 0, 255, 0], [255, 255, 255, 0]
WARM = [255, 140, 40, 0]


def clip(effect, duration, fade=0.0, seed=1, **params):
    return dict(effect=effect, duration=duration, fade=fade, seed=seed, params=params)


def layer(effect, duration, targets, seed=1, **params):
    return dict(clip(effect, duration, 0, seed, **params), over=True, targets=targets)


def shape(id, name, type, led, pos, **params):
    return dict(id=id, name=name, type=type, led=led, pos=pos, rot=[0, 0, 0], params=params, order=None, fit='spacing', count=50,
                perPort=0 if type == 'tree' else 1, share='one after another', zigzag=False, chain=False, port=0, reverse=False)


SHOW = dict(
    tree=dict(device='k16', fps=40, brightness=80, gamma=2.2, lights=512),
    layout=dict(unit='ft', leds=[], shapes=[
        shape('tree', 'Tree', 'tree', 'bullet-12v-100', [0, 1.25, 0], strings=16, height=2.5, bottom=1.5, top=0.12),
        shape('star', 'Star', 'star', 'ws2815-60', [0, 2.75, 0], diameter=0.5)]),
    programs=[
        dict(name='Candy cane', clips=[clip('spiral', 20, colors=[R, W], count=1, turns=1.5, speed=0.15, blend='hard'),
                                       layer('twinkle', 20, ['star'], colors=[W, WARM], background=WARM, speed=1)]),
        dict(name='Warm twinkle', clips=[clip('twinkle', 30, colors=[W, WARM, [255, 90, 0, 0]], background=[30, 12, 0, 0], density=0.6, speed=0.4)]),
        dict(name='Snowfall', clips=[clip('snow', 40, background=[0, 0, 60, 0], color=W, count=4, speed=0.1, size=1.5),
                                     layer('pulse', 40, ['star'], colors=[W], low=0.3)]),
        dict(name='Christmas medley', clips=[
            clip('wipe', 6, fade=1, colors=[R, G, W], seconds=2, direction='up'),
            clip('chase', 8, fade=1, colors=[R, G], spacing=10, length=4, speed=25),
            clip('spin', 8, fade=1, colors=[R, G], count=2, speed=0.2, blend='hard'),
            clip('sparkle', 8, fade=1, background=[0, 60, 0, 0], color=W, rate=0.4, decay=0.25)]),
        dict(name='Fire', clips=[clip('fire', 30, scheme='classic', height=0.6, speed=1.0)]),
        dict(name='Meteor shower', clips=[clip('meteors', 30, color=[60, 160, 255, 0], background=[0, 0, 8, 0], count=2, speed=0.4, trail=0.3)]),
    ])
