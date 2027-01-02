#!/usr/bin/env python3
"""WO-0673: correct the old statistics of Uni, one time.

1. Weight (sensor.uni_weight): the litter changes in October and November 2026 confused the scale (7.9 to 13.7 lb).
   Alex asked to replace these hours with made-up values (2027-01-01): a straight line between the good hours
   before and after. So the weight between 2026-10-25 and 2026-11-25 is in part NOT measured.
2. Counters: the backfill started each running total below zero, so the first hour had a change of -220. This
   moves each total up, so that it starts at the count of its first hour.
It changes no hour after UNTIL (weight). HA token: env WEATHER_PLACES_HA_TOKEN. Last line = result.
"""
import asyncio
import datetime as dt
import os
import pathlib

import aiohttp

HA = os.environ.get('WEATHER_PLACES_HA_URL', 'http://127.0.0.1:8123')
TOKEN = os.environ.get('WEATHER_PLACES_HA_TOKEN', '')
MARK = pathlib.Path(os.environ.get('UNI_FIX_MARK', '/config/.uni_history_fixed'))
WEIGHT = 'sensor.uni_weight'
COUNTERS = ['sensor.home_uni_visits_today', 'sensor.home_uni_urinations_today', 'sensor.home_uni_defecations_today']
UTC = dt.timezone.utc
FROM, UNTIL = dt.datetime(2026, 10, 25, tzinfo=UTC), dt.datetime(2026, 11, 25, tzinfo=UTC)
LOW, HIGH = 9.6, 10.4   # lb: the good hours in this time
JOIN = 36               # good hours between two bad ones: this many or less are bad too


class Stop(Exception):
    """A reason to stop, for the output."""


def bad_spans(rows):
    """[(first, last)] of the rows with a value that is not possible, with the short good gaps between them."""
    bad = [i for i, r in enumerate(rows) if not (LOW <= r['min'] and r['max'] <= HIGH)]
    spans = []
    for i in bad:
        if spans and i - spans[-1][1] <= JOIN + 1:
            spans[-1][1] = i
        else:
            spans.append([i, i])
    return [s for s in spans if s[0] > 0 and s[1] < len(rows) - 1]


def line(rows):
    """The new rows: a straight line from the last good hour to the next good hour."""
    out = []
    for a, b in bad_spans(rows):
        v0, v1 = rows[a - 1]['mean'], rows[b + 1]['mean']
        for i in range(a, b + 1):
            v = round(v0 + (v1 - v0) * (i - a + 1) / (b - a + 2), 3)
            out.append({'start': dt.datetime.fromtimestamp(rows[i]['start'] / 1000, UTC).isoformat(), 'mean': v, 'min': v, 'max': v})
    return out


async def run():
    if MARK.exists():
        return 'Already done: ' + MARK.read_text().strip()
    async with aiohttp.ClientSession() as session, session.ws_connect(HA.replace('http', 'ws', 1) + '/api/websocket', max_msg_size=0) as ws:
        await ws.receive_json()
        await ws.send_json({'type': 'auth', 'access_token': TOKEN})
        if (await ws.receive_json()).get('type') != 'auth_ok':
            raise Stop('the HA token is not valid')
        n = 0

        async def call(kind, **data):
            nonlocal n
            n += 1
            await ws.send_json({'id': n, 'type': kind, **data})
            while (r := await ws.receive_json()).get('id') != n:
                pass
            if not r.get('success'):
                raise Stop(f"Home Assistant refused {kind}: {(r.get('error') or {}).get('message')}")
            return r['result']

        get = 'recorder/statistics_during_period'
        rows = (await call(get, start_time=FROM.isoformat(), end_time=UNTIL.isoformat(), statistic_ids=[WEIGHT], period='hour',
                           types=['mean', 'min', 'max'])).get(WEIGHT) or []
        new = line(rows)
        if new:
            await call('recorder/import_statistics', stats=new, metadata={
                'source': 'recorder', 'statistic_id': WEIGHT, 'name': None, 'has_mean': True, 'mean_type': 1, 'has_sum': False,
                'unit_of_measurement': 'lb', 'unit_class': 'mass'})
        old = await call(get, start_time='2026-09-01T00:00:00+00:00', statistic_ids=COUNTERS, period='hour', types=['state', 'sum'])
        moved = []
        for sid in COUNTERS:
            if not old.get(sid):
                continue
            first = old[sid][0]
            up = (first['state'] or 0) - (first['sum'] or 0)
            if up > 0:
                await call('recorder/adjust_sum_statistics', statistic_id=sid, adjustment=up, adjustment_unit_of_measurement=None,
                           start_time=dt.datetime.fromtimestamp(first['start'] / 1000, UTC).isoformat())
            moved.append(f'{sid.split(".")[1]} +{up:g}')
    text = f'weight {len(new)} of {len(rows)} hours replaced; ' + ', '.join(moved)
    MARK.write_text(text + '\n')
    return 'Done: ' + text


if __name__ == '__main__':
    try:
        print(asyncio.run(run()))
    except Stop as e:
        print('Not done:', e)
    except Exception as e:  # noqa: BLE001 - the output is the only report; no message that can hold a token
        print('Error:', type(e).__name__)
