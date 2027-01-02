#!/usr/bin/env python3
"""WO-0618: the files and the streams of the camera clips (packages/camera_clips.yaml).

Usage: camera_clips.py setup | stream <camera> on|off | clean | save <source> <name> | unsave <name>
- setup: turn on the full resolution entity of each Reolink camera (camera.<room>_clear) and start its stream if
  the camera is on.
- stream on: preload_stream on, then open the stream. HA keeps it open, so that a clip has the time before the
  detection. stream off: preload_stream off, and HA closes the stream after 30 s.
- clean: keep the newest sets (photo and clip) of each kind, and 1 GiB free on the clip volume.
- save: copy a set to the favorites. unsave: delete it there.
The last line of the output is the result for the user. The exit code is always 0 (HA logs an error for others).
HA token: env WEATHER_PLACES_HA_TOKEN (admin). This script never changes the privacy mode of a camera.
"""
import asyncio
import os
import pathlib
import re
import shutil
import sys

import aiohttp

HA = os.environ.get('WEATHER_PLACES_HA_URL', 'http://127.0.0.1:8123')
TOKEN = os.environ.get('WEATHER_PLACES_HA_TOKEN', '')
CLIPS = pathlib.Path(os.environ.get('CAMERA_CLIPS_DIR', '/camera_clips'))
CONFIG = pathlib.Path(os.environ.get('CAMERA_CONFIG_DIR', '/config'))
FAVORITES = CONFIG / 'favorites'
SOURCES = {'human': CLIPS / 'human', 'pet': CLIPS / 'pet', 'pets': CONFIG / 'camera_photos/pets', 'intruders': CONFIG / 'camera_photos/intruders'}
KEEP = {'human': 20, 'pet': 260}
FREE = 1 << 30
NAME = re.compile(r'[a-z0-9_]+_\d{8}_\d{6}')
ROOMS = ('living_room', 'bedroom', 'kitchen')
CAMERA = re.compile(r'camera\.[a-z0-9_]+')


class Stop(Exception):
    """A result for the user, not a crash."""


def when(name):
    return name[-15:]


def sets(folder):
    """The names in a folder, the newest first."""
    names = {p.stem for p in folder.glob('*') if p.suffix in ('.jpg', '.mp4') and NAME.fullmatch(p.stem)} if folder.is_dir() else set()
    return sorted(names, key=when, reverse=True)


def delete(folder, name):
    for ext in ('.jpg', '.mp4'):
        (folder / (name + ext)).unlink(missing_ok=True)


def clean():
    gone = 0
    # Photos that only a notification uses: 20 are enough
    for name in sets(CLIPS / 'notification')[20:]:
        delete(CLIPS / 'notification', name)
    for kind, keep in KEEP.items():
        for name in sets(SOURCES[kind])[keep:]:
            delete(SOURCES[kind], name)
            gone += 1
    # Not enough space: the oldest pet sets go first, then the oldest human sets. The newest set of a kind stays.
    for kind in ('pet', 'human'):
        names = sets(SOURCES[kind])
        while len(names) > 1 and shutil.disk_usage(CLIPS).free < FREE:
            delete(SOURCES[kind], names.pop())
            gone += 1
    return f'{gone} old sets deleted'


def save(source, name):
    if source not in SOURCES or not NAME.fullmatch(name):
        raise Stop('This is not a clip.')
    files = [p for ext in ('.jpg', '.mp4') if (p := SOURCES[source] / (name + ext)).is_file()]
    if not files:
        raise Stop('This clip does not exist any more.')
    FAVORITES.mkdir(exist_ok=True)
    if shutil.disk_usage(FAVORITES).free - sum(p.stat().st_size for p in files) < FREE:
        raise Stop('Not saved: the Home Assistant disk is almost full.')
    for p in files:
        part = FAVORITES / (p.name + '.part')
        shutil.copyfile(p, part)
        part.rename(FAVORITES / p.name)
    return 'Saved in Favorites.'


def unsave(name):
    if not NAME.fullmatch(name):
        raise Stop('This is not a clip.')
    delete(FAVORITES, name)
    return 'Removed from Favorites.'


class Client:
    def __init__(self, ws, session):
        self.ws, self.session, self.n = ws, session, 0

    async def call(self, kind, **data):
        self.n += 1
        await self.ws.send_json({'id': self.n, 'type': kind, **data})
        while (r := await self.ws.receive_json()).get('id') != self.n:
            pass
        if not r.get('success'):
            raise Stop(f"HA refused {kind}: {(r.get('error') or {}).get('message', '')}")
        return r.get('result')


async def with_ha(work):
    async with aiohttp.ClientSession() as s, s.ws_connect(HA.replace('http', 'ws', 1) + '/api/websocket', max_msg_size=0) as ws:
        await ws.receive_json()
        await ws.send_json({'type': 'auth', 'access_token': TOKEN})
        if (await ws.receive_json()).get('type') != 'auth_ok':
            raise Stop('the HA token is not valid')
        return await work(Client(ws, s))


async def stream(ha, camera, on):
    await ha.call('camera/update_prefs', entity_id=camera, preload_stream=on)
    url = (await ha.call('camera/stream', entity_id=camera, format='hls'))['url']
    if not on:
        # HA closes a stream 30 s after the last read, but a stream that was kept open has no such timer any more.
        # One read of the playlist starts the timer again. So HA never holds video from a camera in privacy mode.
        async with ha.session.get(HA + url.replace('master_playlist', 'playlist'), timeout=aiohttp.ClientTimeout(total=10)):
            pass
    return f"{camera}: stream {'on' if on else 'off'}"


async def setup(ha):
    """A Reolink camera has the unique id <device>_<channel>_main for the full resolution."""
    out = []
    entries = [e for e in await ha.call('config/entity_registry/list') if e['platform'] == 'reolink' and e['entity_id'].startswith('camera.')]
    for room in ROOMS:
        want = f'camera.{room}_clear'
        sub = next((e for e in entries if e['entity_id'] == f'camera.{room}_fluent'), None)
        main = next((e for e in entries if sub and e['device_id'] == sub['device_id'] and e['unique_id'] == re.sub('_sub$', '_main', sub['unique_id'])), None)
        if main is None:
            out.append(f'{room}: no full resolution camera')
            continue
        change = {}
        if main['disabled_by'] == 'integration':
            change['disabled_by'] = None
        if main['entity_id'] != want:
            change['new_entity_id'] = want
        if change:
            # HA loads the integration again about 30 s later; the stream automation then starts the stream
            await ha.call('config/entity_registry/update', entity_id=main['entity_id'], **change)
            out.append(f'{room}: turned on')
            continue
        state = next((s['state'] for s in await ha.call('get_states') if s['entity_id'] == want), 'unavailable')
        out.append(await stream(ha, want, state not in ('unavailable', 'unknown')))
    return '; '.join(out)


def main(args):
    match args:
        case ['clean']:
            return clean()
        case ['save', source, name]:
            return save(source, name)
        case ['unsave', name]:
            return unsave(name)
        case ['setup']:
            return asyncio.run(with_ha(setup))
        case ['stream', camera, ('on' | 'off') as state] if CAMERA.fullmatch(camera):
            return asyncio.run(with_ha(lambda ha: stream(ha, camera, state == 'on')))
    raise Stop('wrong arguments')


if __name__ == '__main__':
    try:
        print(main(sys.argv[1:]))
    except Stop as e:
        print(e)
    except TimeoutError:
        print('the stream has ended')  # stream off: the camera stopped first
    except Exception as e:  # noqa: BLE001 - the output is the only report
        print('Error:', type(e).__name__, e)
