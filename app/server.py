"""LED Show Maker: web server. Shows are JSON files in /data/shows, exports go to /data/exports."""
import json
import os
import re
import threading
import time
import uuid

import numpy as np
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

import artnet
import devices
import effects
import layout
import ledimport
import leds
import media
import plan
import render
import starter
import studio

DATA = os.environ.get('DATA', '/data')
SHOWS = os.path.join(DATA, 'shows')
EXPORTS = os.path.join(DATA, 'exports')
os.makedirs(SHOWS, exist_ok=True)
SNAPS = os.path.join(EXPORTS, 'snapshots')     # show settings saved at export time, named by the file's tag
IMPORTS = render.IMPORTS                         # uploaded .led files that are used as recordings
MAX_UPLOAD = 4 << 30
CLIPS = os.path.join(DATA, 'clips')              # clips saved by name, for use in any show
for d in (EXPORTS, SNAPS, IMPORTS, CLIPS, media.FOLDER):
    os.makedirs(d, exist_ok=True)
HERE = os.path.dirname(os.path.abspath(__file__))
MAX_PREVIEW_FRAMES = 1200

app = FastAPI(title='LED Show Maker', docs_url=None, redoc_url=None)
jobs = {}
_lock = threading.Lock()


def safe(name):
    n = re.sub(r'[^A-Za-z0-9 _\-]', '', name or '').strip()[:60]
    if not n:
        raise HTTPException(400, 'bad name')
    return n


def show_path(name):
    return os.path.join(SHOWS, safe(name) + '.json')


if not os.listdir(SHOWS):
    with open(show_path('My tree show'), 'w') as f:
        json.dump(starter.SHOW, f, indent=1)


def with_layout(show):
    """Shows saved before the shape designer get a design that matches their old tree settings."""
    if not show.get('layout'):
        show['layout'] = layout.from_tree(render.tree_of(show))
    return show


def setup_of(body):
    """Checked controller settings and compiled layout from a request body."""
    try:
        tree = render.tree_of(body)
        devices.check_tree(tree)
        return tree, layout.of_show(body, tree)
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError) as e:
        raise HTTPException(400, str(e))


@app.post('/api/layout')
async def compile_layout(request: Request):
    """Body: {tree, layout}. LED positions for the 3D view, plus the build plan."""
    body = await request.json()
    tree, comp = await run_in_threadpool(setup_of, body)
    return dict(pos=np.round(comp.led_pos, 4).ravel().tolist(), px=comp.led_px.tolist(), shape=comp.led_shape.tolist(), pixels=comp.M, ports=comp.ports,
                port=(comp.f['port'][comp.led_px] + 1).tolist() if comp.M else [],
                str=comp.f['str'][comp.led_px].tolist() if comp.M else [], idx=comp.f['idx'][comp.led_px].tolist() if comp.M else [],
                wires=comp.wires, warnings=comp.warnings, plan=plan.make(comp, tree, (body.get('layout') or {}).get('plan')))


@app.post('/api/area')
async def clip_area(request: Request):
    """Body: {tree, layout, clip}. The pixels a clip lights, and the flat area its pictures and pieces are placed on."""
    body = await request.json()
    _, comp = await run_in_threadpool(setup_of, body)
    clip = body.get('clip') or {}
    p = clip.get('params') or {}
    S, sel = comp.space('each', clip.get('targets') or None, layout.part_of(clip))
    boxes = S.boxes(bool(p.get('each')))
    view = p.get('view') if p.get('view') in studio.VIEWS else 'front'
    return dict(px=sel.tolist(), area=studio.area(boxes[0][1], boxes[0][2], view) if boxes else None)


@app.get('/api/clips')
def list_clips():
    out = []
    for fn in sorted(os.listdir(CLIPS)):
        if fn.endswith('.json'):
            with open(os.path.join(CLIPS, fn)) as f:
                out.append(dict(name=fn[:-5], clip=json.load(f)))
    return out


@app.put('/api/clips/{name}')
async def put_clip(name: str, request: Request):
    clip = await request.json()
    if not isinstance(clip, dict) or clip.get('effect') not in effects.EFFECTS:
        raise HTTPException(400, 'bad clip')
    p = os.path.join(CLIPS, safe(name) + '.json')
    with open(p + '.tmp', 'w') as f:
        json.dump(clip, f)
    os.replace(p + '.tmp', p)
    return dict(ok=True, name=safe(name))


@app.delete('/api/clips/{name}')
def delete_clip(name: str):
    p = os.path.join(CLIPS, safe(name) + '.json')
    if os.path.exists(p):
        os.remove(p)
    return dict(ok=True)


@app.get('/api/media')
def list_media():
    return media.catalog()


@app.get('/api/media/{id}/thumb')
def media_thumb(id: str):
    try:
        return Response(media.thumb(id), media_type='image/png')
    except ValueError as e:
        raise HTTPException(404, str(e))


@app.post('/api/media')
async def add_media(request: Request, filename: str = 'picture'):
    """Body: the raw picture, GIF or video file."""
    tmp, size = os.path.join(media.FOLDER, uuid.uuid4().hex + '.part'), 0
    try:
        with open(tmp, 'wb') as f:
            async for chunk in request.stream():
                size += len(chunk)
                if size > media.MAX_UPLOAD:
                    raise HTTPException(413, 'the file is larger than 300 MB')
                f.write(chunk)
        return await run_in_threadpool(media.add, tmp, filename)
    except ValueError as e:
        raise HTTPException(400, str(e))
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


@app.get('/api/effects')
def get_effects():
    return dict(effects=effects.catalog(), tree=render.DEFAULT_TREE, devices=devices.catalog(),
                leds=leds.LEDS, shapes=layout.catalog())


@app.get('/api/shows')
def list_shows():
    out = []
    for fn in sorted(os.listdir(SHOWS)):
        if fn.endswith('.json'):
            out.append(dict(name=fn[:-5], modified=os.path.getmtime(os.path.join(SHOWS, fn))))
    return out


@app.get('/api/shows/{name}')
def get_show(name: str):
    p = show_path(name)
    if not os.path.exists(p):
        raise HTTPException(404, 'no such show')
    with open(p) as f:
        return with_layout(json.load(f))


@app.put('/api/shows/{name}')
async def put_show(name: str, request: Request):
    show = await request.json()
    if not isinstance(show, dict) or not isinstance(show.get('programs', []), list):
        raise HTTPException(400, 'bad show')
    p = show_path(name)
    tmp = p + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(show, f, indent=1)
    os.replace(tmp, p)
    return dict(ok=True)


@app.post('/api/shows/{name}/rename')
async def rename_show(name: str, request: Request):
    body = await request.json()
    src, dst = show_path(name), show_path(body.get('to', ''))
    if not os.path.exists(src):
        raise HTTPException(404, 'no such show')
    if src == dst:
        return dict(ok=True, name=safe(name))
    if os.path.exists(dst):
        raise HTTPException(409, 'a show with that name already exists')
    os.rename(src, dst)
    return dict(ok=True, name=safe(body['to']))


@app.delete('/api/shows/{name}')
def delete_show(name: str):
    p = show_path(name)
    if os.path.exists(p):
        os.remove(p)
    return dict(ok=True)


@app.post('/api/render')
async def render_preview(request: Request):
    """Body: {tree, layout, program, start (frame), count}. Returns raw bytes: count x pixels x RGBW."""
    body = await request.json()
    tree, comp = setup_of(body)
    try:
        prog = body['program']
        total = render.program_frames(prog, float(tree['fps']))
        start = max(0, int(body.get('start', 0)))
        count = max(1, min(int(body.get('count', MAX_PREVIEW_FRAMES)), MAX_PREVIEW_FRAMES, max(1, 4000000 // max(comp.M, 1))))
        data = await run_in_threadpool(lambda: render.to_display(render.render_program(prog, tree, start, start + count, comp), tree).tobytes())
    except Exception as e:  # bad parameter values from the editor
        raise HTTPException(400, 'render failed: %s' % e)
    return Response(data, media_type='application/octet-stream',
                    headers={'X-Total-Frames': str(total), 'X-Start': str(start), 'X-Count': str(count)})


def _export(job_id, show, fname, name):
    job = jobs[job_id]
    try:
        snap = uuid.uuid4().hex
        with open(os.path.join(SNAPS, snap + '.json'), 'w') as f:
            json.dump(dict(name=name, file=fname, exported=time.time(), show=show), f)
        size, n = render.export_show(show, os.path.join(EXPORTS, fname), lambda f: job.update(progress=f),
                                     tag=ledimport.make_tag(snap, name))
        job.update(state='done', progress=1.0, size=size, programs=n, file=fname)
    except Exception as e:
        job.update(state='error', error=str(e))


@app.post('/api/export')
async def start_export(request: Request):
    body = await request.json()
    show = body['show']
    fname = re.sub(r'[^A-Za-z0-9_\-]', '_', body.get('filename') or 'TREE_SHOW')[:40]
    tree, comp = setup_of(show)
    fname += '.zip' if render.is_zip(devices.DEVICES[tree['device']], comp) else '.led'
    with _lock:
        if any(j['state'] == 'running' for j in jobs.values()):
            raise HTTPException(409, 'an export is already running')
        job_id = uuid.uuid4().hex[:12]
        jobs[job_id] = dict(state='running', progress=0.0, started=time.time())
    name = re.sub(r'[^A-Za-z0-9 _\-]', '', body.get('name') or '').strip()[:60] or fname[:-4]
    threading.Thread(target=_export, args=(job_id, show, fname, name), daemon=True).start()
    return dict(job=job_id)


@app.get('/api/export/{job_id}')
def export_status(job_id: str):
    if job_id not in jobs:
        raise HTTPException(404, 'no such job')
    return jobs[job_id]


@app.get('/api/download/{fname}')
def download(fname: str):
    if not re.fullmatch(r'[A-Za-z0-9_\-]+\.(led|zip)', fname):
        raise HTTPException(400, 'bad file')
    p = os.path.join(EXPORTS, fname)
    if not os.path.exists(p):
        raise HTTPException(404, 'not found')
    return FileResponse(p, media_type='application/octet-stream', filename=fname)


def _unique_show_name(base):
    base = re.sub(r'[^A-Za-z0-9 _\-]', '', base or '').strip()[:50] or 'Imported show'
    name, i = base, 2
    while os.path.exists(show_path(name)):
        name, i = '%s %d' % (base, i), i + 1
    return name


@app.post('/api/import')
async def import_led(request: Request, filename: str = 'upload.led'):
    """Body: the raw .led file. Returns the saved show (tagged exports) or the file's programs as recordings."""
    src = uuid.uuid4().hex
    path = os.path.join(IMPORTS, src + '.led')
    tmp = path + '.part'
    size = 0
    try:
        with open(tmp, 'wb') as f:
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_UPLOAD:
                    raise HTTPException(413, 'file too large')
                f.write(chunk)
        try:
            r = ledimport.LedReader(tmp)
        except ValueError as e:
            raise HTTPException(400, str(e))
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
    base = os.path.basename(filename or 'upload.led')
    out = dict(file=base, size=size, programs=r.info(), ports=16 if r.block2 is not None else 8)
    if r.tag:
        out['tag'] = r.tag
        sp = os.path.join(SNAPS, r.tag['id'] + '.json')
        if os.path.exists(sp):
            with open(sp) as f:
                snap = json.load(f)
            os.remove(tmp)
            out.update(kind='show', name=snap.get('name'), exported=snap.get('exported'), show=with_layout(snap['show']),
                       suggested=_unique_show_name(snap.get('name')))
            return out
    os.replace(tmp, path)
    ledimport._cache.pop(tmp, None)
    out.update(kind='recording', source=src, suggested=_unique_show_name(os.path.splitext(base)[0]))
    return out


@app.get('/api/live')
def live_status():
    return artnet.player.status(touch=True)


@app.post('/api/live')
def live_start(body: dict):
    """Body: {show, program, pos}. Start sending a program over Art-Net, or replace what is being sent."""
    try:
        return artnet.player.start(body['show'], body['program'], body.get('pos', 0), body.get('freeze', False))
    except Exception as e:
        raise HTTPException(400, str(e))


@app.delete('/api/live')
def live_stop():
    artnet.player.stop()
    return dict(running=False)


@app.middleware('http')
async def revalidate(request: Request, call_next):
    """Browsers check for a newer page after an update instead of using their stored copy."""
    r = await call_next(request)
    r.headers.setdefault('Cache-Control', 'no-cache')
    return r


app.mount('/', StaticFiles(directory=os.path.join(HERE, 'static'), html=True), name='static')
