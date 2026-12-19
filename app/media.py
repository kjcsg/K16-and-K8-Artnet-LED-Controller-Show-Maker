"""Pictures, GIFs and videos for clips. Each upload is shrunk and kept as raw frames, so any moment can be read at once."""
import io
import json
import os
import re
import uuid
from collections import OrderedDict

import numpy as np

FOLDER = os.path.join(os.environ.get('DATA', '/data'), 'media')
MAX_UPLOAD = 300 << 20
SIDE = 160               # longest side kept, in pixels. Displays have far fewer lights than this
MAX_FPS = 20
MAX_SECONDS = 120
_cache = OrderedDict()


def _path(id, ext):
    if not re.fullmatch(r'[0-9a-f]{32}', str(id)):
        raise ValueError('bad picture')
    return os.path.join(FOLDER, id + ext)


def load(id):
    """(frames, height, width, RGBA) bytes, and its details."""
    if id not in _cache:
        if not os.path.exists(_path(id, '.json')):
            raise ValueError('the picture is no longer on the server, so import it again')
        with open(_path(id, '.json')) as f:
            info = json.load(f)
        _cache[id] = (np.load(_path(id, '.npy'), mmap_mode='r'), info)
        while len(_cache) > 12:
            _cache.popitem(last=False)
    return _cache[id]


def catalog():
    out = []
    for fn in os.listdir(FOLDER):
        if fn.endswith('.json'):
            with open(os.path.join(FOLDER, fn)) as f:
                out.append(json.load(f))
    return sorted(out, key=lambda d: d['name'].lower())


def _fit(w, h):
    k = min(1.0, SIDE / max(w, h))
    return max(1, round(w * k)), max(1, round(h * k))


def _from_image(path):
    from PIL import Image, ImageOps, ImageSequence
    with Image.open(path) as im:
        frames, times, total = [], [], 0.0
        size = None
        for fr in ImageSequence.Iterator(im):
            d = (fr.info.get('duration') or 100) / 1000.0
            fr = ImageOps.exif_transpose(fr).convert('RGBA')
            size = size or _fit(*fr.size)
            frames.append(np.asarray(fr.resize(size, Image.Resampling.LANCZOS)))
            times.append(total)
            total += max(d, 0.02)
            if total > MAX_SECONDS:
                break
    if len(frames) == 1:
        return np.stack(frames), 1.0, False
    n = max(1, int(round(total * MAX_FPS)))                            # GIF frames can have different lengths
    at = np.searchsorted(np.array(times), (np.arange(n) + 0.5) / MAX_FPS, side='right') - 1
    return np.stack(frames)[at], float(MAX_FPS), total > MAX_SECONDS


def _from_video(path):
    import av
    frames, cut = [], False
    with av.open(path) as box:
        if not box.streams.video:
            raise ValueError('no picture in this file')
        st = box.streams.video[0]
        size, base = None, None
        for fr in box.decode(st):
            at = float(fr.time) if fr.time is not None else len(frames) / MAX_FPS
            base = at if base is None else base
            at -= base
            if at > MAX_SECONDS:
                cut = True
                break
            if frames and at * MAX_FPS < len(frames) - 0.01:
                continue
            size = size or _fit(fr.width, fr.height)
            rgb = fr.reformat(width=size[0], height=size[1], format='rgb24').to_ndarray()
            rgba = np.concatenate([rgb, np.full(rgb.shape[:2] + (1,), 255, np.uint8)], -1)
            while len(frames) <= at * MAX_FPS + 0.01:                    # slow videos repeat frames
                frames.append(rgba)
    if not frames:
        raise ValueError('no picture in this file')
    return np.stack(frames), float(MAX_FPS), cut


def add(path, name):
    """Read an uploaded file and keep it. Returns its details."""
    from PIL import UnidentifiedImageError
    try:
        arr, fps, cut = _from_image(path)
    except UnidentifiedImageError:
        try:
            arr, fps, cut = _from_video(path)
        except ValueError:
            raise
        except Exception:
            raise ValueError('this file is not a picture, GIF or video the app can read')
    except Exception as e:
        raise ValueError('could not read the picture: %s' % e)
    id = uuid.uuid4().hex
    info = dict(id=id, name=re.sub(r'[\x00-\x1f<>]', '', os.path.basename(name or 'picture'))[:80], frames=len(arr), w=arr.shape[2], h=arr.shape[1],
                fps=fps, seconds=len(arr) / fps if len(arr) > 1 else 0, cut=cut)
    np.save(_path(id, '.npy'), arr)
    with open(_path(id, '.json'), 'w') as f:
        json.dump(info, f)
    return info


def thumb(id):
    from PIL import Image
    arr, _ = load(id)
    b = io.BytesIO()
    Image.fromarray(np.array(arr[0])).save(b, 'PNG')
    return b.getvalue()
