#!/usr/bin/env python3
"""WO-0607: the watched weather places of the Dean Weather tab (Pirate Weather config entries).

Usage: weather_places.py add | rename | remove | list
- add: input_text.weather_place_city ("City" or "City, State/Country") is looked up with the free
  Open-Meteo geocoding API. A new Pirate Weather entry gets the settings of the home entry (the
  entry at the HA home location, or at 0/0) and the name input_text.weather_place_name (empty =
  the found city name).
- rename: select.weather_place gets the name input_text.weather_place_name.
- remove: select.weather_place is deleted. The home entry is never renamed or removed.
- list (and the end of each operation): sensor.weather_places gets the places (attribute
  places: title, entry_id, latitude, longitude, home) and the calls per day.
The result is in input_text.weather_place_status. HA runs it through shell_command
(packages/weather_places.yaml) with the token in env WEATHER_PLACES_HA_TOKEN
(BWS prod-home-assistant-weather-places-token, dean-tofu). HA runs the generator after it.
"""
import asyncio
import json
import os
import sys
import time
import urllib.parse

import aiohttp

HA = os.environ.get('WEATHER_PLACES_HA_URL', 'http://127.0.0.1:8123')
TOKEN = os.environ.get('WEATHER_PLACES_HA_TOKEN', '')
STORAGE = os.environ.get('WEATHER_PLACES_STORAGE', '/config/.storage')
DOMAIN = 'pirateweather'
# Pirate Weather free plan: 20,000 calls a month (header x-ratelimit-limit-month, 2026-12-23).
# A new place is refused above 90 % of it.
MONTH_LIMIT = 20000
GEOCODE = 'https://geocoding-api.open-meteo.com/v1/search'
US_STATES = {
    'AL': 'Alabama', 'AK': 'Alaska', 'AZ': 'Arizona', 'AR': 'Arkansas', 'CA': 'California', 'CO': 'Colorado',
    'CT': 'Connecticut', 'DE': 'Delaware', 'DC': 'District of Columbia', 'FL': 'Florida', 'GA': 'Georgia',
    'HI': 'Hawaii', 'ID': 'Idaho', 'IL': 'Illinois', 'IN': 'Indiana', 'IA': 'Iowa', 'KS': 'Kansas',
    'KY': 'Kentucky', 'LA': 'Louisiana', 'ME': 'Maine', 'MD': 'Maryland', 'MA': 'Massachusetts',
    'MI': 'Michigan', 'MN': 'Minnesota', 'MS': 'Mississippi', 'MO': 'Missouri', 'MT': 'Montana',
    'NE': 'Nebraska', 'NV': 'Nevada', 'NH': 'New Hampshire', 'NJ': 'New Jersey', 'NM': 'New Mexico',
    'NY': 'New York', 'NC': 'North Carolina', 'ND': 'North Dakota', 'OH': 'Ohio', 'OK': 'Oklahoma',
    'OR': 'Oregon', 'PA': 'Pennsylvania', 'RI': 'Rhode Island', 'SC': 'South Carolina', 'SD': 'South Dakota',
    'TN': 'Tennessee', 'TX': 'Texas', 'UT': 'Utah', 'VT': 'Vermont', 'VA': 'Virginia', 'WA': 'Washington',
    'WV': 'West Virginia', 'WI': 'Wisconsin', 'WY': 'Wyoming'}


class Stop(Exception):
    """A result for the user: written to the status, not a crash."""


class HAClient:
    def __init__(self, session):
        self.s = session
        self.h = {'Authorization': 'Bearer ' + TOKEN}
        self.ws = None
        self.n = 0

    async def get(self, path):
        async with self.s.get(HA + path, headers=self.h) as r:
            r.raise_for_status()
            return await r.json()

    async def post(self, path, data):
        async with self.s.post(HA + path, headers=self.h, json=data) as r:
            if r.status >= 400:
                raise Stop(f'HA answered {r.status} for {path}')
            return await r.json()

    async def delete(self, path):
        async with self.s.delete(HA + path, headers=self.h) as r:
            r.raise_for_status()
            return await r.json()

    async def wscall(self, msg):
        if self.ws is None:
            self.ws = await self.s.ws_connect(HA.replace('http', 'ws', 1) + '/api/websocket', max_msg_size=0)
            await self.ws.receive_json()
            await self.ws.send_json({'type': 'auth', 'access_token': TOKEN})
            if (await self.ws.receive_json()).get('type') != 'auth_ok':
                raise Stop('the HA token is not valid')
        self.n += 1
        await self.ws.send_json({'id': self.n, **msg})
        while True:
            r = await self.ws.receive_json()
            if r.get('id') == self.n:
                if not r.get('success'):
                    raise Stop(f"HA refused {msg['type']}: {(r.get('error') or {}).get('message', '')}")
                return r.get('result')

    async def state(self, entity_id):
        try:
            return (await self.get(f'/api/states/{entity_id}')).get('state', '')
        except aiohttp.ClientResponseError:
            return ''

    async def set_text(self, entity_id, value):
        await self.post('/api/services/input_text/set_value', {'entity_id': entity_id, 'value': value[:255]})


def form_values(schema, pre=''):
    """The current values of a config or options form: {name or section.name: value}."""
    out = {}
    for x in schema or []:
        if x.get('type') == 'expandable':
            out.update(form_values(x.get('schema'), x['name'] + '.'))
        else:
            out[pre + x['name']] = (x.get('description') or {}).get('suggested_value', x.get('default'))
    return out


def nest(values):
    """{'advanced.units': 'us'} -> {'advanced': {'units': 'us'}} (sections of the config form)."""
    out = {}
    for k, v in values.items():
        if '.' in k:
            sec, key = k.split('.', 1)
            out.setdefault(sec, {})[key] = v
        else:
            out[k] = v
    return out


async def entry_settings(ha, entry_id):
    """Open the options form of an entry, read its values and close it without a save."""
    f = await ha.post('/api/config/config_entries/options/flow', {'handler': entry_id, 'show_advanced_options': True})
    try:
        return form_values(f.get('data_schema'))
    finally:
        await ha.delete(f"/api/config/config_entries/options/flow/{f['flow_id']}")


async def places(ha):
    """Each Pirate Weather entry with its location and settings; home = at the HA home location or at 0/0."""
    cfg = await ha.get('/api/config')
    entries = await ha.wscall({'type': 'config_entries/get', 'domain': DOMAIN})
    out = []
    for e in entries:
        s = await entry_settings(ha, e['entry_id'])
        lat, lon = float(s.get('latitude') or 0), float(s.get('longitude') or 0)
        home = (lat == 0 and lon == 0) or (abs(lat - cfg['latitude']) < 0.01 and abs(lon - cfg['longitude']) < 0.01)
        out.append({'entry_id': e['entry_id'], 'title': e['title'], 'latitude': lat, 'longitude': lon, 'home': home,
                    'scan_interval': int(s.get('scan_interval') or 1200), 'settings': s})
    return out


def calls_per_day(ps):
    return sum(86400 // max(p['scan_interval'], 60) for p in ps)


async def publish(ha, ps):
    """sensor.weather_places: the number of watched places; attributes places and calls_per_day."""
    watched = [{k: p[k] for k in ('title', 'entry_id', 'latitude', 'longitude', 'home')} for p in ps]
    await ha.post('/api/states/sensor.weather_places', {
        'state': str(sum(1 for p in ps if not p['home'])),
        'attributes': {'friendly_name': 'Weather places', 'icon': 'mdi:map-marker-multiple', 'places': watched,
                       'calls_per_day': calls_per_day(ps), 'calls_per_month_limit': MONTH_LIMIT}})


async def geocode(session, text):
    """'Frisco, CO' -> the first Open-Meteo result whose state or country matches CO; 'Paris' -> the first result."""
    parts = [p.strip() for p in text.split(',') if p.strip()]
    if not parts:
        raise Stop('enter a city, for example "Frisco, CO"')
    city, quals = parts[0], [q.lower() for q in parts[1:]]
    url = GEOCODE + '?' + urllib.parse.urlencode({'name': city, 'count': 20, 'language': 'en', 'format': 'json'})
    async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as r:
        r.raise_for_status()
        results = (await r.json()).get('results') or []
    def matches(res, q):
        names = {str(res.get(k, '')).lower() for k in ('admin1', 'admin2', 'country', 'country_code')}
        full = US_STATES.get(q.upper(), '').lower()
        return q in names or (full and full in names)
    for res in results:
        if all(matches(res, q) for q in quals):
            label = ', '.join(x for x in (res.get('name'), res.get('admin1'), res.get('country_code')) if x)
            return res['name'], round(res['latitude'], 4), round(res['longitude'], 4), label
    raise Stop(f'no place found for "{text}"' + (' (check the state or country)' if quals else ''))


async def wait_for_storage(entry_id, title, timeout=30):
    """HA writes its registries some seconds later; the generator reads them from .storage."""
    end = time.time() + timeout
    while time.time() < end:
        try:
            ents = json.load(open(f'{STORAGE}/core.entity_registry'))['data']['entities']
            entries = json.load(open(f'{STORAGE}/core.config_entries'))['data']['entries']
            has_weather = any(e.get('config_entry_id') == entry_id and e['entity_id'].startswith('weather.') for e in ents)
            titled = any(e['entry_id'] == entry_id and e.get('title') == title for e in entries)
            if has_weather and titled:
                return True
        except (OSError, ValueError, KeyError):
            pass
        await asyncio.sleep(2)
    return False


async def wait_for_removal(entry_id, timeout=40):
    """The entry and its entities must be gone from .storage, or the generator still shows the place."""
    end = time.time() + timeout
    while time.time() < end:
        try:
            entries = json.load(open(f'{STORAGE}/core.config_entries'))['data']['entries']
            ents = json.load(open(f'{STORAGE}/core.entity_registry'))['data']['entities']
            if not any(e['entry_id'] == entry_id for e in entries) and not any(e.get('config_entry_id') == entry_id for e in ents):
                return True
        except (OSError, ValueError, KeyError):
            pass
        await asyncio.sleep(2)
    return False


async def add(ha, session, ps):
    city = (await ha.state('input_text.weather_place_city')).strip()
    name = (await ha.state('input_text.weather_place_name')).strip()
    home = next((p for p in ps if p['home']), None)
    if not home:
        raise Stop('no Pirate Weather entry at the home location to copy the settings from')
    found, lat, lon, label = await geocode(session, city)
    name = name or found
    if any(p['title'].lower() == name.lower() for p in ps):
        raise Stop(f'a place named "{name}" exists: enter another name')
    per_day = calls_per_day(ps) + 86400 // max(home['scan_interval'], 60)
    if per_day * 31 > MONTH_LIMIT * 0.9:
        raise Stop(f'not added: {len(ps) + 1} places use about {per_day * 31:,} calls a month (limit {MONTH_LIMIT:,})')
    s = dict(home['settings'], latitude=lat, longitude=lon)
    f = await ha.post('/api/config/config_entries/flow', {'handler': DOMAIN, 'show_advanced_options': True})
    names = list(form_values(f.get('data_schema')).keys())
    r = await ha.post(f"/api/config/config_entries/flow/{f['flow_id']}", nest({k: s[k] for k in names if k in s}))
    for _ in range(3):
        if r.get('type') != 'form' or r.get('errors'):
            break
        r = await ha.post(f"/api/config/config_entries/flow/{r['flow_id']}", {})
    if r.get('type') != 'create_entry':
        if r.get('flow_id') and r.get('type') == 'form':
            await ha.delete(f"/api/config/config_entries/flow/{r['flow_id']}")
        raise Stop(f"Pirate Weather did not add the place ({r.get('reason') or r.get('errors') or r.get('type')})")
    entry_id = (r.get('result') or {}).get('entry_id') if isinstance(r.get('result'), dict) else r.get('result')
    await ha.wscall({'type': 'config_entries/update', 'entry_id': entry_id, 'title': name})
    await wait_for_storage(entry_id, name)
    await ha.set_text('input_text.weather_place_city', '')
    await ha.set_text('input_text.weather_place_name', '')
    return f'Added {name} ({label}, {lat}, {lon})'


def selected(ps, title):
    p = next((p for p in ps if p['title'] == title), None)
    if not p:
        raise Stop('select a place first')
    if p['home']:
        raise Stop(f'{title} is the home place: it is not renamed or removed here')
    return p


async def rename(ha, ps):
    p = selected(ps, await ha.state('select.weather_place'))
    name = (await ha.state('input_text.weather_place_name')).strip()
    if not name:
        raise Stop('enter the new name in Name')
    if any(q['title'].lower() == name.lower() and q is not p for q in ps):
        raise Stop(f'a place named "{name}" exists')
    await ha.wscall({'type': 'config_entries/update', 'entry_id': p['entry_id'], 'title': name})
    await wait_for_storage(p['entry_id'], name)
    await ha.set_text('input_text.weather_place_name', '')
    return f"Renamed {p['title']} to {name}"


async def remove(ha, ps):
    p = selected(ps, await ha.state('select.weather_place'))
    await ha.delete(f"/api/config/config_entries/entry/{p['entry_id']}")
    await wait_for_removal(p['entry_id'])
    return f"Removed {p['title']}"


async def main(op):
    async with aiohttp.ClientSession() as session:
        ha = HAClient(session)
        status = None
        try:
            if not TOKEN:
                raise Stop('no HA token: env WEATHER_PLACES_HA_TOKEN is missing (dean-tofu)')
            ps = await places(ha)
            if op == 'add':
                status = await add(ha, session, ps)
            elif op == 'rename':
                status = await rename(ha, ps)
            elif op == 'remove':
                status = await remove(ha, ps)
            elif op != 'list':
                raise Stop(f'unknown operation {op}')
            ps = await places(ha) if op != 'list' else ps
            await publish(ha, ps)
            if status:
                status += f' · about {calls_per_day(ps)} calls a day'
        except Stop as e:
            status = f'Not done: {e}'
        except Exception as e:  # a crash still leaves a status for the dashboard
            status = f'Error: {type(e).__name__}: {e}'[:255]
        finally:
            if status and TOKEN:
                try:
                    await ha.set_text('input_text.weather_place_status', status)
                except Exception:
                    pass
            if ha.ws is not None:
                await ha.ws.close()
        # Exit code 0 also for a refused input (HA logs an error for any other code); the HA script reads the output
        print(status or 'ok')
        return 0


if __name__ == '__main__':
    sys.exit(asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else 'list')))
