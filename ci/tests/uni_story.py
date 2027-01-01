"""WO-0673: behavior test of packages/uni_health.yaml and packages/dean_story.yaml on a real Home Assistant.
Usage: <venv with homeassistant + ical>/bin/python ci/tests/uni_story.py <empty work dir>    Exit 0 = pass.
It starts a throwaway HA on port 8198 and writes the input states through the REST API."""
import asyncio, datetime as dt, json, os, pathlib, shutil, subprocess, sys
import aiohttp

REPO = pathlib.Path(__file__).resolve().parents[2]
W = pathlib.Path(sys.argv[1]).resolve()
B = 'http://127.0.0.1:8198'
U, L, BL = 'sensor.home_uni_', 'sensor.living_room_living_room_', 'binary_sensor.living_room_living_room_'
VISIT, CAL = 'event.living_room_living_room_visit', 'calendar.amerenda89_gmail_com'
bad = 0


def ck(label, ok, info=''):
    global bad
    bad += not ok
    print('PASS' if ok else 'FAIL', label, '' if ok else info, flush=True)


def ago(**kw):
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(**kw)).isoformat(timespec='seconds')


class HA:
    def __init__(self, s):
        self.s, self.h, self.n, self.ws = s, {}, 0, None

    async def req(self, m, path, data=None):
        async with self.s.request(m, B + path, headers=self.h, json=data) as r:
            return (await r.json(content_type=None)) if r.status < 300 else {'http': r.status, 'text': await r.text()}

    async def set(self, e, state, **a):
        await self.req('POST', '/api/states/' + e, {'state': str(state), 'attributes': a})

    async def get(self, e):
        r = await self.req('GET', '/api/states/' + e)
        return r if 'state' in r else {'state': None, 'attributes': {}}

    async def call(self, kind, **d):
        if self.ws is None:
            self.ws = await self.s.ws_connect(B + '/api/websocket', max_msg_size=0)
            await self.ws.receive_json()
            await self.ws.send_json({'type': 'auth', 'access_token': self.h['Authorization'][7:]})
            await self.ws.receive_json()
        self.n += 1
        await self.ws.send_json({'id': self.n, 'type': kind, **d})
        while (r := await self.ws.receive_json()).get('id') != self.n:
            pass
        return r


async def main():
    shutil.rmtree(W / 'config', ignore_errors=True)
    (W / 'config').mkdir(parents=True)
    (W / 'config/configuration.yaml').write_text(f'''
homeassistant:
  time_zone: America/New_York
  unit_system: metric
  packages:
    uni: !include {REPO}/packages/uni_health.yaml
    story: !include {REPO}/packages/dean_story.yaml
http: {{server_host: 127.0.0.1, server_port: 8198}}
api:
config:
recorder:
''')
    log = open(W / 'ha.log', 'w')
    p = subprocess.Popen([sys.executable, '-m', 'homeassistant', '--config', str(W / 'config'), '--skip-pip'], stdout=log, stderr=log)
    try:
        async with aiohttp.ClientSession() as s:
            await run(HA(s))
    finally:
        p.terminate()
        p.wait(60)
    errors = [x for x in (W / 'ha.log').read_text().splitlines() if 'ERROR' in x and ('template' in x.lower() or 'dean_story' in x or 'uni_' in x)]
    ck('no template error in the HA log', not errors, '\n'.join(errors[:5]))
    print('FAILED' if bad else 'OK', bad)
    return 1 if bad else 0


async def run(a):
    for _ in range(120):
        try:
            await a.s.get(B + '/api/onboarding')
            break
        except aiohttp.ClientError:
            await asyncio.sleep(1)
    r = await a.req('POST', '/api/onboarding/users', dict(client_id=B + '/', name='t', username='t', password='throwaway-test', language='en'))
    async with a.s.post(B + '/auth/token', data=dict(grant_type='authorization_code', code=r['auth_code'], client_id=B + '/')) as x:
        a.h = {'Authorization': 'Bearer ' + (await x.json())['access_token']}
    await a.call('http/config/promote')
    f = await a.req('POST', '/api/config/config_entries/flow', {'handler': 'local_calendar'})
    f = await a.req('POST', '/api/config/config_entries/flow/' + f['flow_id'], {'calendar_name': 'amerenda89 gmail com', 'import': 'create_empty'})
    ck('test calendar', f.get('type') == 'create_entry', f)

    async def petivity(pee=2, poop=1, last=ago(hours=3), kind='urination', scooped=ago(hours=2), upload=ago(hours=1), kg=4.5):
        for k, v in (('urinations_today', pee), ('defecations_today', poop), ('visits_today', pee + poop)):
            await a.set(U + k, v, state_class='total_increasing')
        await a.set(U + 'last_visit', last, device_class='timestamp')
        await a.set(U + 'last_visit_type', kind)
        await a.set(U + 'weight', kg, unit_of_measurement='kg', device_class='weight')
        await a.set(L + 'last_scooped', scooped, device_class='timestamp')
        await a.set(L + 'last_upload', upload, device_class='timestamp')
        for k in ('upload_warning', 'battery_warning'):
            await a.set(BL + k, 'off')

    async def log(**kw):
        now = ago(seconds=1)
        d = dict(day=dt.date.today().isoformat(), pee=now, poop=now, pee_count=9, poop_count=9, empty=[], normal_weight=10)
        import zoneinfo
        d['day'] = dt.datetime.now(zoneinfo.ZoneInfo('America/New_York')).date().isoformat()
        d.update(kw)
        await a.set('sensor.uni_litter_log', len(d['empty']), log=d)
        await asyncio.sleep(.6)

    async def visit(kind, started, cat='Uni'):
        await a.set(VISIT, ago(seconds=0) + str(started), event_type='visit', cat=cat, visit_type=kind, started=started)

    async def read():
        return (await a.get('sensor.uni_litter_log'))['attributes'].get('log') or {}

    async def on(k):
        return (await a.get('binary_sensor.uni_' + k))['state']

    async def story():
        await a.req('POST', '/api/events/event_template_reloaded', {})
        await asyncio.sleep(1.2)
        x = (await a.get('sensor.dean_story'))['attributes']
        return x.get('story'), [i['key'] for i in x.get('items') or []]

    for e, n, st in (('person.alex_merenda', 'Alex Merenda', 'not_home'), ('person.eirill', 'Eirill', 'home')):
        await a.set(e, st, friendly_name=n)
    await a.set('weather.home_pirate_weather', 'cloudy')
    await a.set('sensor.home_pirate_weather_alerts', 0)
    await a.set('sensor.home_pirate_weather_air_quality_index', 57)
    await a.set('todo.kitchen_mealie_grocery', 3)
    await petivity()
    await asyncio.sleep(2)

    # --- Litter log
    await log(pee=ago(hours=30), poop=ago(hours=30), pee_count=2, poop_count=1)
    await visit('none', ago(hours=2)); await visit('none', ago(hours=1)); await asyncio.sleep(1)
    ck('two empty visits in one poll', len((await read()).get('empty', [])) == 2, await read())
    await visit('none', ago(hours=1)[:-6] + '+00:00', cat='Beatrice'); await asyncio.sleep(.5)
    ck('a visit of another cat does not count', len((await read())['empty']) == 2, await read())
    ck('enters, does not pee: on', await on('enters_no_pee') == 'on')
    t = ago(minutes=20); await visit('combo', t); await asyncio.sleep(1)
    x = await read(); ck('combo = pee and poop', x['pee'] == t and x['poop'] == t, x)
    ck('enters, does not pee: off after a pee', await on('enters_no_pee') == 'off')
    await visit('urination', ago(hours=9)); await asyncio.sleep(.5)
    ck('an old visit does not move the time back', (await read())['pee'] == t, await read())
    await log(pee=ago(hours=30), pee_count=2); last = ago(minutes=7)
    await a.set(U + 'last_visit', last); await a.set(U + 'last_visit_type', 'urination'); await a.set(U + 'urinations_today', 3, state_class='total_increasing'); await asyncio.sleep(1)
    ck('visit with no event (HA restart): from the counter', (await read())['pee'] == last, await read())

    # --- Checks
    await petivity()
    await log(); await asyncio.sleep(.5)
    for k in ('no_pee', 'enters_no_pee', 'no_poop', 'weight_drop', 'weight_drop_large', 'pees_more', 'poops_more', 'litter_monitor_offline'):
        ck(f'{k}: off', await on(k) == 'off', await on(k))
    await log(pee=ago(hours=23, minutes=55)); ck('no pee 23:55: off', await on('no_pee') == 'off')
    await log(pee=ago(hours=24, minutes=5)); ck('no pee 24:05: on', await on('no_pee') == 'on')
    await log(poop=ago(hours=47)); ck('no poop 47 h: off', await on('no_poop') == 'off')
    await log(poop=ago(hours=49)); ck('no poop 49 h: on', await on('no_poop') == 'on')
    await log(empty=[ago(hours=14), ago(hours=1)], pee=ago(hours=20)); ck('1 empty visit in 12 h: off', await on('enters_no_pee') == 'off')
    await petivity(poop=5); await asyncio.sleep(.6); ck('5 poops: on', await on('poops_more') == 'on')
    await petivity(poop=4); await asyncio.sleep(.6); ck('4 poops: off', await on('poops_more') == 'off')
    await petivity(upload=ago(hours=13)); await log(pee=ago(hours=30)); await asyncio.sleep(.5)
    ck('no upload 13 h: offline', await on('litter_monitor_offline') == 'on')
    ck('offline: no pee stays off', await on('no_pee') == 'off')
    await petivity(upload=ago(hours=11)); await asyncio.sleep(.5); ck('no upload 11 h: not offline', await on('litter_monitor_offline') == 'off')
    await a.set(BL + 'upload_warning', 'on'); await asyncio.sleep(.5); ck('Petivity upload warning: offline', await on('litter_monitor_offline') == 'on')
    await petivity(); await a.set(L + 'last_upload', 'unavailable'); await asyncio.sleep(.5)
    ck('unavailable for a moment: not offline', await on('litter_monitor_offline') == 'off')
    await a.req('DELETE', '/api/states/' + L + 'last_upload'); await asyncio.sleep(.5)
    ck('integration removed: offline', await on('litter_monitor_offline') == 'on')
    await petivity(); await log()

    # --- Weight (lb) and averages
    w = await a.get('sensor.uni_weight')
    ck('weight in lb', w['state'] == '9.92' and w['attributes'].get('unit_of_measurement') == 'lb', w)
    day0 = dt.datetime.now().astimezone().replace(hour=12, minute=0, second=0, microsecond=0)
    import zoneinfo
    day0 = dt.datetime.now(zoneinfo.ZoneInfo('America/New_York')).replace(hour=3, minute=0, second=0, microsecond=0)

    async def stats(lb, days, pee=None):
        await a.call('recorder/clear_statistics', statistic_ids=['sensor.uni_weight', U + 'urinations_today'])
        rows = [dict(start=(day0 - dt.timedelta(days=d)).isoformat(), mean=lb, min=lb, max=lb) for d in range(days, 0, -1)]
        r = [await a.call('recorder/import_statistics', stats=rows, metadata=dict(source='recorder', statistic_id='sensor.uni_weight', name=None, unit_of_measurement='lb', unit_class='mass', has_mean=True, mean_type=1, has_sum=False))]
        if pee:
            tot, rows = 0, []
            for d in range(37, 0, -1):
                tot += pee[0] if d > 7 else pee[1]
                rows.append(dict(start=(day0 - dt.timedelta(days=d)).isoformat(), state=tot, sum=tot))
            r.append(await a.call('recorder/import_statistics', stats=rows, metadata=dict(source='recorder', statistic_id=U + 'urinations_today', name=None, unit_of_measurement=None, unit_class=None, has_mean=False, mean_type=0, has_sum=True)))
        await asyncio.sleep(3)
        await a.req('POST', '/api/events/event_template_reloaded', {})
        await asyncio.sleep(2)
        return [x.get('success') for x in r]

    for lb, days, want in ((9.6, 10, ('off', 'off')), (9.5, 10, ('on', 'off')), (9.1, 10, ('on', 'off')), (9.0, 10, ('off', 'on')), (8.0, 2, ('off', 'off'))):
        ok = await stats(lb, days)
        got = (await on('weight_drop'), await on('weight_drop_large'))
        ck(f'weight {lb} lb, {days} days: {want}', got == want, (got, ok, await a.get('sensor.uni_weight_average')))
    await a.req('POST', '/api/services/number/set_value', {'entity_id': 'number.uni_normal_weight', 'value': 12}); await asyncio.sleep(1)
    ck('normal weight can change', (await a.get('number.uni_normal_weight'))['state'] in ('12', '12.0') and (await read())['normal_weight'] == 12, await read())
    await log()
    for pee, want in (((2, 3), 'on'), ((2, 2), 'off')):
        ok = await stats(10, 10, pee)
        ck(f'pees {pee}: {want}', await on('pees_more') == want, (ok, await a.get('sensor.uni_pee_trend')))

    # --- Story
    await petivity(); await log()
    t, k = await story(); ck('nothing to do', t == '**Eirill** is home. Nothing needs you right now.', t)
    await petivity(scooped=ago(hours=13), last=ago(hours=3)); t, k = await story()
    ck('litter', "**Eirill** is home. [Uni's litter needs to be scooped](/uni-dashboard/uni), last used 3 hours ago." == t, t)
    await petivity(scooped=ago(hours=11), last=ago(hours=3)); ck('litter: scooped 11 h ago', (await story())[1] == [])
    await petivity(scooped=ago(hours=13), last=ago(hours=14)); ck('litter: not used after the scoop', (await story())[1] == [])
    await petivity()
    M = 'sensor.home_current_location_pirate_weather_minutely_summary'
    await a.set(M, 'Light rain starting in 20 min.'); ck('umbrella: Alex is not home', (await story())[1] == [])
    await a.set('person.alex_merenda', 'home', friendly_name='Alex Merenda'); t, k = await story()
    ck('umbrella: rain in 20 min', t == '**Alex** and **Eirill** are home. [Bring an umbrella](/dean-demo/weather): rain starts in 20 minutes.', t)
    for text, want in (('Rain starting in 45 min.', 0), ('Possible light rain starting in 8 min., stopping 20 min. later.', 1), ('Rain stopping in 10 min.', 1), ('Light rain for the hour.', 1), ('Clear for the hour.', 0), ('No precipitation for the hour.', 0), ('Snow for the hour.', 0), ('unavailable', 0)):
        await a.set(M, text); ck(f'umbrella: {text}', (await story())[1] == ['umbrella'] * want, await story())
    await a.req('DELETE', '/api/states/' + M); await a.set('weather.home_pirate_weather', 'rainy')
    ck('umbrella: rain now, no minute data', (await story())[1] == ['umbrella'], await story())
    await a.set('weather.home_pirate_weather', 'cloudy')
    await a.set('todo.kitchen_mealie_grocery', 4); t, k = await story(); ck('grocery 4', k == ['grocery'] and ': 4 items on the list.' in t, t)
    await a.set('todo.kitchen_mealie_grocery', 3); await a.set('sensor.home_pirate_weather_air_quality_index', 101); ck('bad air', (await story())[1] == ['air'])
    await a.set('sensor.home_pirate_weather_air_quality_index', 100)
    await a.set('sensor.home_pirate_weather_alerts', 1, title='Winter Storm Warning', expires=ago(hours=-72)); t, k = await story()
    ck('weather alert', k == ['weather_alert'] and '[Winter Storm Warning](/dean-demo/weather) until ' in t, t)
    await a.set('sensor.home_pirate_weather_alerts', 0)
    await log(empty=[ago(seconds=60), ago(seconds=30)]); t, k = await story()
    ck('entered and not used, peed after', k == ['empty_visits'] and 'not used it 2 times today' in t, t) if dt.datetime.now(zoneinfo.ZoneInfo('America/New_York')).hour else None
    await log()

    async def event(name, **kw):
        await a.req('POST', '/api/services/calendar/create_event', {'entity_id': CAL, 'summary': name, **kw})
    loc = dt.datetime.now(zoneinfo.ZoneInfo('America/New_York')); today = loc.date()
    await event('Time Off', start_date=(today - dt.timedelta(days=2)).isoformat(), end_date=(today + dt.timedelta(days=1)).isoformat())
    t, k = await story(); ck('all-day event, not its first day', k == [], t)
    await event('Birthday', start_date=today.isoformat(), end_date=(today + dt.timedelta(days=3)).isoformat())
    t, k = await story(); ck('all-day event is not a task', '[Birthday](/dean-demo/calendar) is on your calendar today. Nothing needs you right now.' in t, t)
    end = dt.datetime.combine(today + dt.timedelta(days=1), dt.time(0), loc.tzinfo)
    if (end - loc).total_seconds() > 7200:
        s2, s1 = loc + dt.timedelta(minutes=90), loc + dt.timedelta(minutes=45)
        for n, q in (('Dinner', s2), ('Dentist', s1)):
            await event(n, start_date_time=q.strftime('%Y-%m-%d %H:%M:00'), end_date_time=(q + dt.timedelta(minutes=10)).strftime('%Y-%m-%d %H:%M:00'))
        t, k = await story(); ck('first timed event before the all-day event', f"Your first event is [Dentist at {s1:%H:%M}](/dean-demo/calendar)." in t and 'Dinner' not in t, t)
    await log(pee=ago(hours=26), poop=ago(hours=50)); await petivity(scooped=ago(hours=13)); await log(pee=ago(hours=26), poop=ago(hours=50), pee_count=9, poop_count=9)
    await a.set('todo.kitchen_mealie_grocery', 9); await a.set('weather.home_pirate_weather', 'rainy'); t, k = await story()
    ck('maximum 4, most urgent first', k == ['no_pee', 'no_poop', 'litter', 'umbrella'], (k, t)); print(t)


sys.exit(asyncio.run(main()))
