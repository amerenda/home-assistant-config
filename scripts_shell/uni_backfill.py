#!/usr/bin/env python3
"""WO-0673: fill the statistics of Uni with the old visits from the Petivity cloud, one time.

The Petivity integration gives only new visits. This script reads the visits of the last 90 days (or as many
as Petivity has) and imports hourly statistics for the weight (sensor.uni_weight, lb) and the counters of
today (visits, pee, poop). It writes only hours before the first hour that Home Assistant has: it never changes
live data, and a second run adds nothing.
- Login: the ID token of the Petivity config entry, read only. It never renews the token: the refresh token
  rotates, so a renewal here would end the login of the integration.
- HA token: env WEATHER_PLACES_HA_TOKEN (admin, packages/weather_places.yaml).
- Load on Petivity: about 10 requests, one at a time, 1 s apart. At "too many requests" (HTTP 429) or after
  45 s it stops and imports nothing.
- After a success it writes UNI_BACKFILL_MARK and does nothing at the next start.
The last line of the output is the result. Tokens are never in the output.
"""
import asyncio
import datetime as dt
import json
import os
import pathlib
import zoneinfo

import aiohttp

HA = os.environ.get('WEATHER_PLACES_HA_URL', 'http://127.0.0.1:8123')
TOKEN = os.environ.get('WEATHER_PLACES_HA_TOKEN', '')
STORAGE = pathlib.Path(os.environ.get('UNI_BACKFILL_STORAGE', '/config/.storage'))
MARK = pathlib.Path(os.environ.get('UNI_BACKFILL_MARK', '/config/.uni_backfill_done'))
API = os.environ.get('UNI_BACKFILL_API', 'https://api.petivity.com/graphql')
DAYS, WINDOW, PER_PAGE, MAX_PAGES = 90, 30, 100, 10
PAUSE = 1  # seconds between two requests
READ_LIMIT = 45  # seconds for all requests: HA kills a shell_command after 60 s
CAT = 'Uni'
UTC = dt.timezone.utc
HOUR = dt.timedelta(hours=1)
LB = 2.2046226
WEIGHT = 'sensor.uni_weight'
COUNTERS = {'sensor.home_uni_visits_today': ('urination', 'defecation', 'combo', 'none'),
            'sensor.home_uni_urinations_today': ('urination', 'combo'),
            'sensor.home_uni_defecations_today': ('defecation', 'combo')}
CATS = 'query Cats($jwt: String!) { authenticate(jwt: $jwt) { myHousehold { cats { id name } } } }'
EVENTS = '''query PetivityEvents($jwt: String!, $page: Int!, $perPage: Int!, $from: DateTime!, $to: DateTime!) {
  authenticate(jwt: $jwt) { myHousehold { events(from: $from, to: $to, page: $page, perPage: $perPage,
    sort: START_TIME_DESC, filters: { excludeFalseTriggerClassifications: true }) {
      pageInfo { totalPages currentPage }
      edges { node { id startTime normalisedClassification { isCat isElimination elimType catWeight isWeightOutlier
        isMaintenance isScooping cat { id } } } } } } } }'''


class Stop(Exception):
    """A reason to stop, for the output."""


def id_token():
    entries = json.loads((STORAGE / 'core.config_entries').read_text())['data']['entries']
    for e in entries:
        if e['domain'] == 'petivity' and e['data'].get('id_token'):
            return e['data']['id_token']
    raise Stop('no Petivity login in Home Assistant')


async def petivity(session, query, **variables):
    """One GraphQL query; the household object. Akamai refuses the default user agent of aiohttp."""
    body = {'query': query, 'variables': {'jwt': id_token(), **variables}}
    await asyncio.sleep(PAUSE)
    for last in (False, True):
        async with session.post(API, json=body, headers={'User-Agent': 'petivity-homeassistant/0.4.0', 'Accept': 'application/json'},
                                timeout=aiohttp.ClientTimeout(total=60)) as r:
            if r.status in (502, 503, 504) and not last:
                await asyncio.sleep(5)
                continue
            if r.status == 429:
                raise Stop('Petivity says too many requests; the next HA start tries again')
            if r.status != 200:
                raise Stop(f'Petivity answered HTTP {r.status}')
            answer = await r.json(content_type=None)
            break
    auth = (answer.get('data') or {}).get('authenticate')
    if not auth or not auth.get('myHousehold'):
        raise Stop('Petivity does not accept the login now; the next HA start tries again')
    return auth['myHousehold']


async def visits(session, now):
    """The visits of Uni, oldest first: [(start, type, weight in lb or None)]."""
    cat = next((c['id'] for c in (await petivity(session, CATS)).get('cats') or [] if c.get('name') == CAT), None)
    if cat is None:
        raise Stop(f'no cat {CAT} in the Petivity account')
    seen = {}
    for n in range(0, DAYS, WINDOW):
        span = {'from': now - dt.timedelta(days=min(n + WINDOW, DAYS)), 'to': now - dt.timedelta(days=n)}
        span = {k: v.strftime('%Y-%m-%dT%H:%M:%S.000Z') for k, v in span.items()}
        for page in range(1, MAX_PAGES + 1):
            block = (await petivity(session, EVENTS, page=page, perPage=PER_PAGE, **span)).get('events') or {}
            for edge in block.get('edges') or []:
                seen[edge['node']['id']] = edge['node']
            if page >= ((block.get('pageInfo') or {}).get('totalPages') or 1):
                break
    out = []
    for e in seen.values():
        c = e.get('normalisedClassification') or {}
        if not c.get('isCat') or c.get('isMaintenance') or c.get('isScooping') or (c.get('cat') or {}).get('id') != cat:
            continue
        start = dt.datetime.fromisoformat(e['startTime'].replace('Z', '+00:00'))
        start = start if start.tzinfo else start.replace(tzinfo=UTC)
        kind = (c.get('elimType') or '').lower() if c.get('isElimination') else 'none'
        grams = None if c.get('isWeightOutlier') else c.get('catWeight')
        out.append((start.astimezone(UTC), kind, round(grams / 1000 * LB, 2) if grams else None))
    return sorted(out, key=lambda v: v[0])


def floor(t):
    return t.replace(minute=0, second=0, microsecond=0)


def weight_rows(events, end):
    """One row for each hour from the first weight to end: the mean of the hour, or the last weight before it."""
    weighed = [(t, w) for t, _, w in events if w is not None and floor(t) < end]
    rows, last, i = [], None, 0
    hour = floor(weighed[0][0]) if weighed else end
    while hour < end:
        here = []
        while i < len(weighed) and weighed[i][0] < hour + HOUR:
            here.append(weighed[i][1])
            i += 1
        mean = round(sum(here) / len(here), 3) if here else last
        last = here[-1] if here else last
        rows.append({'start': hour.isoformat(), 'mean': mean, 'min': min(here or [mean]), 'max': max(here or [mean])})
        hour += HOUR
    return rows


def counter_rows(events, kinds, end, first_sum, zone):
    """One row for each hour: state = the count since local midnight, sum = the running total.

    first_sum is the sum of the first live hour (end). The last old sum connects to it, so that the change
    from the old hours to the live hours is right."""
    times = [t for t, kind, _ in events if kind in kinds]
    old = [t for t in times if t < end]
    if not events or floor(events[0][0]) >= end:
        return []
    total = first_sum - len([t for t in times if end <= t < end + HOUR]) - len(old)
    rows, hour, state, day, i = [], floor(events[0][0]), 0, None, 0
    while hour < end:
        if hour.astimezone(zone).date() != day:
            day, state = hour.astimezone(zone).date(), 0
        while i < len(old) and old[i] < hour + HOUR:
            state, total, i = state + 1, total + 1, i + 1
        rows.append({'start': hour.isoformat(), 'state': state, 'sum': total})
        hour += HOUR
    return rows


class WS:
    def __init__(self, ws):
        self.ws, self.n = ws, 0

    async def call(self, kind, **data):
        self.n += 1
        await self.ws.send_json({'id': self.n, 'type': kind, **data})
        while (r := await self.ws.receive_json()).get('id') != self.n:
            pass
        if not r.get('success'):
            raise Stop(f"Home Assistant refused {kind}: {(r.get('error') or {}).get('message')}")
        return r['result']


async def run():
    if MARK.exists():
        return 'Already done: ' + MARK.read_text().strip()
    now = dt.datetime.now(UTC)
    async with aiohttp.ClientSession() as session:
        try:
            async with asyncio.timeout(READ_LIMIT):
                events = await visits(session, now)
        except TimeoutError:
            raise Stop('Petivity is too slow; the next HA start tries again') from None
        if not events:
            raise Stop('Petivity has no old visits')
        async with session.ws_connect(HA.replace('http', 'ws', 1) + '/api/websocket', max_msg_size=0) as raw:
            await raw.receive_json()
            await raw.send_json({'type': 'auth', 'access_token': TOKEN})
            if (await raw.receive_json()).get('type') != 'auth_ok':
                raise Stop('the HA token is not valid')
            ws = WS(raw)
            zone = zoneinfo.ZoneInfo((await ws.call('get_config'))['time_zone'])
            ids = [WEIGHT, *COUNTERS]
            live = await ws.call('recorder/statistics_during_period', start_time=(now - dt.timedelta(days=DAYS + 10)).isoformat(),
                                 statistic_ids=ids, period='hour', types=['state', 'sum', 'mean'])
            done = []
            for sid in ids:
                first = min(live.get(sid) or [], key=lambda r: r['start'], default=None)
                end = dt.datetime.fromtimestamp(first['start'] / 1000, UTC) if first else floor(now)
                if sid == WEIGHT:
                    rows = weight_rows(events, end)
                    meta = {'has_mean': True, 'mean_type': 1, 'has_sum': False, 'unit_of_measurement': 'lb', 'unit_class': 'mass'}
                else:
                    rows = counter_rows(events, COUNTERS[sid], end, (first or {}).get('sum') or 0, zone)
                    meta = {'has_mean': False, 'mean_type': 0, 'has_sum': True, 'unit_of_measurement': None, 'unit_class': None}
                if rows:
                    await ws.call('recorder/import_statistics', stats=rows, metadata={'source': 'recorder', 'statistic_id': sid, 'name': None, **meta})
                done.append(f'{sid.split(".")[1]} {len(rows)} h')
    text = f'{len(events)} visits since {events[0][0]:%Y-%m-%d}; ' + ', '.join(done)
    MARK.write_text(text + '\n')
    return 'Done: ' + text


if __name__ == '__main__':
    try:
        print(asyncio.run(run()))
    except Stop as e:
        print('Not done:', e)
    except Exception as e:  # noqa: BLE001 - the output is the only report; no message that can hold a token
        print('Error:', type(e).__name__)
