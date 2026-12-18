"""Starter show created on first run. Colours are [red, green, blue, white] 0-255."""
R, G, B, W = [255, 0, 0, 0], [0, 255, 0, 0], [0, 0, 255, 0], [0, 0, 0, 255]
WARM = [255, 60, 0, 180]


def clip(effect, duration, fade=0.0, seed=1, **params):
    return dict(effect=effect, duration=duration, fade=fade, seed=seed, params=params)


SHOW = dict(
    tree=dict(device='k16', ports=12, pixels=155, mirror=2, order='RGBW', fps=40, brightness=80, gamma=2.2, lights=512),
    programs=[
        dict(name='Warm white twinkle', clips=[
            clip('twinkle', 30, colors=[W, WARM, [255, 120, 0, 120]], background=[20, 5, 0, 10], density=0.6, speed=0.4)]),
        dict(name='Candy cane', clips=[
            clip('spiral', 20, colors=[R, W], count=2, turns=1.5, speed=0.15, blend='hard')]),
        dict(name='Rainbow spiral', clips=[
            clip('spiral', 20, rainbow=True, count=1, turns=1, speed=0.25, blend='smooth')]),
        dict(name='Fire', clips=[clip('fire', 30, scheme='classic', height=0.6, speed=1.0)]),
        dict(name='Snowfall', clips=[clip('snow', 40, background=[0, 0, 50, 0], color=W, count=4, speed=0.1, size=1.5)]),
        dict(name='Christmas medley', clips=[
            clip('wipe', 6, fade=1, colors=[R, G, W], seconds=2, direction='up'),
            clip('chase', 8, fade=1, colors=[R, G], spacing=10, length=4, speed=25),
            clip('spin', 8, fade=1, colors=[R, G], count=2, speed=0.2, blend='hard'),
            clip('sparkle', 8, fade=1, background=[0, 60, 0, 0], color=W, rate=0.4, decay=0.25),
            clip('bands', 8, fade=1, rainbow=True, count=1, speed=0.3)]),
        dict(name='Meteor shower', clips=[
            clip('meteors', 30, color=[0, 120, 255, 120], background=[0, 0, 8, 0], count=2, speed=0.4, trail=0.3)]),
        dict(name='Plasma', clips=[clip('plasma', 30, rainbow=True, scale=1.5, speed=0.5)]),
    ])
