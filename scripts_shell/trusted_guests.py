#!/usr/bin/env python3
"""WO-0617: the UniFi side of the trusted guests list (packages/trusted_guests.yaml).

Usage: trusted_guests.py list | check <user_id> | enable <user_id> <unique_id>
- list: each UniFi client tracker of the entity registry, also the disabled ones, the newest
  first: {"ok": true, "devices": [{"id", "name", "mac", "entity_id"}]}.
- check: {"ok": true} if the user is an active admin.
- enable: the same check, then the tracker is enabled. The UniFi integration disables each new
  client tracker. HA loads the integration again about 30 s after that, and the tracker has a state.
A refused call gives {"ok": false, "error": "..."}. The exit code is 0 in each case: HA logs an
error for any other code, and the HA script reads the output.
HA runs it through shell_command. The token is an admin token: env WEATHER_PLACES_HA_TOKEN
(WO-0607, dean-tofu). The entity registry has only a WebSocket API.
"""
import asyncio
import json
import os
import sys

import aiohttp

HA = os.environ.get('WEATHER_PLACES_HA_URL', 'http://127.0.0.1:8123')
TOKEN = os.environ.get('WEATHER_PLACES_HA_TOKEN', '')


class Stop(Exception):
    """A result for the user, not a crash."""


class Client:
    def __init__(self, ws):
        self.ws = ws
        self.n = 0

    async def login(self):
        await self.ws.receive_json()
        await self.ws.send_json({'type': 'auth', 'access_token': TOKEN})
        if (await self.ws.receive_json()).get('type') != 'auth_ok':
            raise Stop('the HA token is not valid')

    async def call(self, kind, **data):
        self.n += 1
        await self.ws.send_json({'id': self.n, 'type': kind, **data})
        while True:
            r = await self.ws.receive_json()
            if r.get('id') == self.n:
                if not r.get('success'):
                    raise Stop(f"HA refused {kind}: {(r.get('error') or {}).get('message', '')}")
                return r.get('result')


async def trackers(ha):
    """The registry entries of the UniFi clients. Their unique_id is <site>-<mac>; an access point has only <mac>."""
    entries = await ha.call('config/entity_registry/list')
    return [e for e in entries if e['platform'] == 'unifi' and e['entity_id'].startswith('device_tracker.')
            and '-' in e['unique_id']]


async def devices(ha):
    names = {d['id']: d.get('name_by_user') or d.get('name') for d in await ha.call('config/device_registry/list')}
    out = []
    for e in sorted(await trackers(ha), key=lambda e: e.get('created_at') or 0, reverse=True):
        mac = e['unique_id'].rsplit('-', 1)[1]
        name = (e.get('name') or names.get(e.get('device_id')) or e.get('original_name') or '').strip()
        # A client with no name has its MAC address as the device name
        out.append({'id': e['unique_id'], 'mac': mac, 'entity_id': e['entity_id'],
                    'name': name if name and name.lower() != mac else 'Unnamed device'})
    return out


async def require_admin(ha, user_id):
    for u in await ha.call('config/auth/list'):
        if u['id'] == user_id and u.get('is_active') and (u.get('is_owner') or 'system-admin' in u.get('group_ids', [])):
            return
    raise Stop('only an admin can change the trusted guests')


async def enable(ha, unique_id):
    e = next((e for e in await trackers(ha) if e['unique_id'] == unique_id), None)
    if not e:
        raise Stop('UniFi does not have this device')
    if e.get('disabled_by'):
        await ha.call('config/entity_registry/update', entity_id=e['entity_id'], disabled_by=None)


async def run(args):
    op = args[0] if args else ''
    if (op, len(args)) not in (('list', 1), ('check', 2), ('enable', 3)):
        raise Stop('wrong arguments')
    if not TOKEN:
        raise Stop('no HA token: env WEATHER_PLACES_HA_TOKEN is missing (dean-tofu)')
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as session:
        async with session.ws_connect(HA.replace('http', 'ws', 1) + '/api/websocket', max_msg_size=0) as ws:
            ha = Client(ws)
            await ha.login()
            if op == 'list':
                return {'ok': True, 'devices': await devices(ha)}
            await require_admin(ha, args[1])
            if op == 'enable':
                await enable(ha, args[2])
            return {'ok': True}


def main():
    try:
        out = asyncio.run(asyncio.wait_for(run(sys.argv[1:]), 45))
    except Stop as e:
        out = {'ok': False, 'error': str(e)}
    except Exception as e:  # HA down, time-out: the dashboard shows it
        out = {'ok': False, 'error': f'{type(e).__name__}: {e}'}
    print(json.dumps(out, ensure_ascii=False))


if __name__ == '__main__':
    main()
