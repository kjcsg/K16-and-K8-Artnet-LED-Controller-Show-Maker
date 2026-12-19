"""Common addressable LED products. Power and injection figures are typical values for planning, not datasheet limits.

volts   supply voltage              watts   per pixel, every colour fully on
order   usual colour order          spacing millimetres between pixels (data addresses)
leds    LED chips per pixel         inject  pixels one power feed can usually carry before the far end dims
pack    how it is sold: pixels per string, or metres per reel
"""


def _led(id, label, group, order, volts, watts, spacing, inject, chip, leds=1, count=0, reel=0):
    return dict(id=id, label=label, group=group, order=order, volts=volts, watts=watts, spacing=spacing, inject=inject,
                chip=chip, leds=leds, count=count, reel=reel)


N, S, O = 'Pixel strings', 'Strips', 'Other'
LEDS = [
    _led('bullet-12v-100', 'Bullet pixels, 12 V, 100 mm (4 in) apart', N, 'RGB', 12, 0.63, 100, 100, 'WS2811', count=50),
    _led('bullet-12v-75', 'Bullet pixels, 12 V, 75 mm (3 in) apart', N, 'RGB', 12, 0.63, 75, 100, 'WS2811', count=50),
    _led('bullet-5v-100', 'Bullet pixels, 5 V, 100 mm (4 in) apart', N, 'RGB', 5, 0.3, 100, 50, 'WS2811', count=50),
    _led('bullet-5v-75', 'Bullet pixels, 5 V, 75 mm (3 in) apart', N, 'RGB', 5, 0.3, 75, 50, 'WS2811', count=50),
    _led('seed-5v-rgb', 'Seed / fairy pixels, 5 V RGB, 100 mm (4 in) apart', N, 'RGB', 5, 0.2, 100, 100, 'WS2812B type', count=100),
    _led('seed-5v-rgbw', 'Seed pixels, 5 V RGBW, 50 mm (2 in) apart', N, 'RGBW', 5, 0.3, 50, 80, 'SK6812 RGBW', count=100),
    # sellers list 0.14 W, similar 12 V RGBW strips take 0.2 to 0.4 W with every colour on, so plan for 0.3
    _led('seed-12v-rgbw-50', 'Seed / pebble pixels, 12 V RGBW, 50 mm (2 in) apart', N, 'RGBW', 12, 0.3, 50, 160, 'SK6812 RGBW', count=1000),
    _led('seed-12v-rgbw-100', 'Seed / pebble pixels, 12 V RGBW, 100 mm (4 in) apart', N, 'RGBW', 12, 0.3, 100, 100, 'SK6812 RGBW', count=1000),
    _led('c9-12v', 'C9 bulb pixels, 12 V, 300 mm (12 in) apart', N, 'RGB', 12, 0.72, 300, 100, 'WS2811', count=50),
    _led('ws2812b-30', 'WS2812B strip, 5 V, 30 LEDs/m', S, 'GRB', 5, 0.3, 1000 / 30, 100, 'WS2812B', reel=5),
    _led('ws2812b-60', 'WS2812B strip, 5 V, 60 LEDs/m', S, 'GRB', 5, 0.3, 1000 / 60, 100, 'WS2812B', reel=5),
    _led('ws2812b-144', 'WS2812B strip, 5 V, 144 LEDs/m', S, 'GRB', 5, 0.3, 1000 / 144, 100, 'WS2812B', reel=1),
    _led('sk6812-rgbw-30', 'SK6812 RGBW strip, 5 V, 30 LEDs/m', S, 'GRBW', 5, 0.4, 1000 / 30, 75, 'SK6812 RGBW', reel=5),
    _led('sk6812-rgbw-60', 'SK6812 RGBW strip, 5 V, 60 LEDs/m', S, 'GRBW', 5, 0.4, 1000 / 60, 75, 'SK6812 RGBW', reel=5),
    _led('ws2815-30', 'WS2815 strip, 12 V, 30 LEDs/m', S, 'GRB', 12, 0.3, 1000 / 30, 200, 'WS2815', reel=5),
    _led('ws2815-60', 'WS2815 strip, 12 V, 60 LEDs/m', S, 'GRB', 12, 0.3, 1000 / 60, 200, 'WS2815', reel=5),
    _led('ws2811-12v-30', 'WS2811 strip, 12 V, 30 LEDs/m (3 LEDs per pixel)', S, 'BRG', 12, 0.72, 100, 50, 'WS2811', leds=3, reel=5),
    _led('ws2811-12v-60', 'WS2811 strip, 12 V, 60 LEDs/m (3 LEDs per pixel)', S, 'BRG', 12, 0.72, 50, 100, 'WS2811', leds=3, reel=5),
    _led('ws2814-24v-60', 'WS2814 RGBW strip, 24 V, 60 LEDs/m (6 LEDs per pixel)', S, 'RGBW', 24, 1.8, 100, 50, 'WS2814', leds=6, reel=5),
    _led('module-12v', 'WS2811 modules, 12 V, 3 LEDs each, 80 mm apart', O, 'RGB', 12, 0.72, 80, 50, 'WS2811', leds=3, count=20),
]
BY_ID = {x['id']: x for x in LEDS}
DEFAULT = 'bullet-12v-100'


def num(v, lo, hi, default):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return default
    return min(max(v, lo), hi) if v == v else default


def spec(led_id, custom=()):
    """LED details by id: the show's own LEDs first, then the built-in list."""
    for c in custom or ():
        if isinstance(c, dict) and c.get('id') == led_id:
            base = BY_ID[DEFAULT]
            order = str(c.get('order', 'RGB')).upper()
            return dict(id=led_id, label=str(c.get('label') or 'Custom LED')[:80], group='Your LEDs',
                        order=order if sorted(order) in (sorted('RGB'), sorted('RGBW')) else 'RGB',
                        volts=num(c.get('volts'), 1, 60, 12), watts=num(c.get('watts'), 0.001, 100, 0.3),
                        spacing=num(c.get('spacing'), 1, 10000, 100), inject=int(num(c.get('inject'), 1, 5000, 50)),
                        chip=str(c.get('chip') or '')[:40], leds=int(num(c.get('leds'), 1, 100, 1)),
                        count=int(num(c.get('count'), 0, 10000, base['count'])), reel=num(c.get('reel'), 0, 1000, 0))
    return BY_ID.get(led_id) or BY_ID[DEFAULT]
