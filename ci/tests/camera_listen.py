"""WO-0675: behavior test of the camera modes (away, listen, private) on a real Home Assistant.
Usage: <python with homeassistant> ci/tests/camera_listen.py <empty work dir>    Exit 0 = pass.
The cameras are template entities: unavailable in privacy, like the Reolink integration. Long waits are cut."""
import asyncio, json, pathlib, shutil, subprocess, sys
import aiohttp

REPO = pathlib.Path(__file__).resolve().parents[2]
W = pathlib.Path(sys.argv[1]).resolve()
B = 'http://127.0.0.1:8197'
CAMS = ['bedroom', 'living_room', 'kitchen']
QUIET = ['guard_return', 'auto_tracking', 'record', 'infrared_lights_in_night_mode']
bad = 0


def ck(label, ok, info=''):
    global bad
    bad += not ok
    print('PASS' if ok else 'FAIL', label, '' if ok else info, flush=True)


def build():
    c = W / 'config'
    shutil.rmtree(c, ignore_errors=True)
    (c / 'autos').mkdir(parents=True)
    for a in ('security_someone_home', 'security_everyone_left'):
        t = (REPO / f'automations/{a}.yaml').read_text()
        (c / f'autos/{a}.yaml').write_text(t.replace('"00:00:30"', '"00:00:01"').replace('"00:05:00"', '"00:00:02"'))
    t = (REPO / 'scripts/manage_camera_privacy.yaml').read_text()
    (c / 'scripts.yaml').write_text(t.replace('delay: "00:00:25"', 'delay: "00:00:01"').replace('"00:00:30"', '"00:00:03"').replace('"00:00:15"', '"00:00:02"'))
    t = (REPO / 'packages/cameras.yaml').read_text()
    (c / 'cameras.yaml').write_text(t.replace('minutes: "/1"', 'seconds: "/5"').replace('minutes: 5', 'seconds: 3').replace('now().minute % 5 == 0', 'true'))
    ib = {k: {'initial': False} for k in ('sim_member', 'sim_guest', 'master_automation_pause')}
    sw, li, bu, se = [], [], [], []
    flip = lambda k, v: [{'action': f'input_boolean.turn_{v}', 'target': {'entity_id': f'input_boolean.{k}'}}]
    for cam in CAMS:
        ib[f'sim_{cam}_offline'] = {'initial': False}
        ib[f'sim_{cam}_stuck'] = {'initial': False}
        ib[f'sim_{cam}_privacy'] = {'initial': False}
        online = "is_state('input_boolean.sim_%s_offline','off')" % cam
        live = online + " and is_state('input_boolean.sim_%s_privacy','off')" % cam
        sw.append({'default_entity_id': f'switch.{cam}_privacy_mode', 'unique_id': f'{cam}p', 'name': f'{cam} p', 'availability': '{{ %s }}' % online,
                   'state': "{{ is_state('input_boolean.sim_%s_privacy','on') }}" % cam, 'turn_on': flip(f'sim_{cam}_privacy', 'on'), 'turn_off': flip(f'sim_{cam}_privacy', 'off')})
        for q in QUIET + ['record_audio', 'led']:
            k = f'sim_{cam}_{q}'
            ib[k] = {'initial': True}
            off = flip(k, 'off')
            if q == 'auto_tracking':
                off = [{'condition': 'state', 'entity_id': f'input_boolean.sim_{cam}_stuck', 'state': 'off'}] + off
            e = {'unique_id': k, 'name': k, 'availability': '{{ %s }}' % live, 'state': "{{ is_state('input_boolean.%s','on') }}" % k, 'turn_on': flip(k, 'on'), 'turn_off': off}
            if q == 'led':
                li.append({**e, 'default_entity_id': f'light.{cam}_status_led'})
            else:
                sw.append({**e, 'default_entity_id': f'switch.{cam}_{q}'})
        pos = f'input_text.sim_{cam}_pos'
        bu.append({'default_entity_id': f'button.{cam}_guard_go_to', 'unique_id': f'{cam}g', 'name': f'{cam} g', 'availability': '{{ %s }}' % live,
                   'press': [{'action': 'input_text.set_value', 'target': {'entity_id': pos}, 'data': {'value': 'room'}}]})
        se.append({'default_entity_id': 'select.living_room_living_room_ptz_preset' if cam == 'living_room' else f'select.{cam}_ptz_preset', 'unique_id': f'{cam}s', 'name': f'{cam} s',
                   'availability': '{{ %s }}' % live, 'state': "{{ 'off' if is_state('%s','off') else 'other' }}" % pos, 'options': "{{ ['off','other'] }}",
                   'select_option': [{'action': 'input_text.set_value', 'target': {'entity_id': pos}, 'data': {'value': '{{ option }}'}}]})
    bs = [{'default_entity_id': f'binary_sensor.{n}', 'unique_id': n, 'name': n, 'state': s} for n, s in (
        ('anyone_home', "{{ is_state('input_boolean.sim_member','on') }}"), ('trusted_guest_home', "{{ is_state('input_boolean.sim_guest','on') }}"),
        ('home_occupied', "{{ is_state('input_boolean.sim_member','on') or is_state('input_boolean.sim_guest','on') }}"))]
    (c / 'sim.yaml').write_text(json.dumps({'input_boolean': ib, 'input_text': {f'sim_{x}_pos': {'initial': 'room'} for x in CAMS},
                                            'template': [{'switch': sw}, {'light': li}, {'button': bu}, {'select': se}, {'binary_sensor': bs}]}))
    (c / 'configuration.yaml').write_text('''
homeassistant:
  packages:
    cameras: !include cameras.yaml
    sim: !include sim.yaml
http: {server_host: 127.0.0.1, server_port: 8197}
api:
config:
script: !include scripts.yaml
automation manual: !include_dir_list autos
''')


async def main():
    build()
    log = open(W / 'ha.log', 'w')
    p = subprocess.Popen([sys.executable, '-m', 'homeassistant', '--config', str(W / 'config')], stdout=log, stderr=log)
    try:
        async with aiohttp.ClientSession() as s:
            await run(s)
    finally:
        p.terminate()
        p.wait(60)
    err = [x for x in (W / 'ha.log').read_text().splitlines() if ' ERROR ' in x
           and any(f'[homeassistant.{k}' in x for k in ('components.script', 'components.automation', 'components.template', 'helpers.template', 'helpers.script'))]
    ck('no script or template error in the HA log', not err, '\n'.join(err[:5]))
    print('FAILED' if bad else 'OK', bad)
    return 1 if bad else 0


async def run(s):
    for _ in range(300):
        try:
            async with s.get(B + '/api/onboarding') as r:
                if r.status == 200:
                    break
        except aiohttp.ClientError:
            pass
        await asyncio.sleep(1)
    async with s.post(B + '/api/onboarding/users', json=dict(client_id=B + '/', name='t', username='t', password='throwaway-test', language='en')) as r:
        code = (await r.json())['auth_code']
    async with s.post(B + '/auth/token', data=dict(grant_type='authorization_code', code=code, client_id=B + '/')) as r:
        h = {'Authorization': 'Bearer ' + (await r.json())['access_token']}

    async def states():
        async with s.get(B + '/api/states', headers=h) as r:
            return {x['entity_id']: x['state'] for x in await r.json()}

    async def flip(name, on):
        async with s.post(B + f"/api/services/input_boolean/turn_{'on' if on else 'off'}", headers=h, json={'entity_id': 'input_boolean.' + name}) as r:
            assert r.status == 200, await r.text()

    async def rooms(option):
        async with s.post(B + '/api/services/input_select/select_option', headers=h, json={'entity_id': 'input_select.cat_listening_rooms', 'option': option}) as r:
            assert r.status == 200, await r.text()

    async def script(name):
        async with s.post(B + '/api/services/script/turn_on', headers=h, json={'entity_id': 'script.' + name}) as r:
            assert r.status == 200, await r.text()

    def mode(st, c):
        g = lambda k: st[f'input_boolean.sim_{c}_{k}']
        pos = st[f'input_text.sim_{c}_pos']
        if g('privacy') == 'on':
            return 'private' if pos == 'off' else f'private at {pos}'
        v = {k: g(k) for k in QUIET + ['led', 'record_audio']}
        if pos == 'off' and v['record_audio'] == 'on' and all(v[k] == 'off' for k in QUIET + ['led']):
            return 'listen'
        if pos == 'room' and all(x == 'on' for x in v.values()):
            return 'away'
        return f'mixed {pos} {v}'

    async def expect(label, want, t=25, hold=7):
        want = want if isinstance(want, dict) else dict.fromkeys(CAMS, want)
        for _ in range(t * 2):
            st = await states()
            got = {c: mode(st, c) for c in want}
            if got == want:
                break
            await asyncio.sleep(.5)
        # The monitor must not change a correct mode
        await asyncio.sleep(hold if got == want else 0)
        st = await states()
        got = {c: mode(st, c) for c in want}
        ck(label, got == want, got)

    await asyncio.sleep(3)
    await expect('start: nobody home, cameras watch', 'away')
    await flip('sim_member', True)
    await expect('member home, switch off: private as before', 'private')
    await flip('cat_listening', True)
    await expect('first start: only the kitchen listens', {'kitchen': 'listen', 'bedroom': 'private', 'living_room': 'private'})
    await rooms('All')
    await expect('all cameras: listen', 'listen')
    await rooms('Kitchen')
    await expect('back to the kitchen: the others are private', {'kitchen': 'listen', 'bedroom': 'private', 'living_room': 'private'})
    await rooms('All')
    await expect('switch on: listen', 'listen')
    await flip('sim_guest', True)
    await expect('trusted guest arrives: private', 'private')
    await flip('sim_guest', False)
    await expect('guest leaves: listen', 'listen')
    await flip('cat_listening', False)
    await expect('stop button: private', 'private')
    await flip('cat_listening', True)
    await expect('listen again', 'listen')
    await flip('sim_member', False)
    await expect('everyone left: all away settings back', 'away')
    await flip('sim_member', True)
    await expect('arrival from away: listen', 'listen')
    await script('cameras_manual_off')
    await expect('dashboard cameras off: private', 'private')
    await flip('sim_member', False)
    await expect('left after the override: away', 'away')
    await flip('sim_guest', True)
    await expect('only a guest is home: private', 'private')
    await flip('sim_guest', False)
    await expect('guest left: away', 'away')
    await flip('sim_living_room_offline', True)
    await flip('sim_member', True)
    await expect('one camera offline: the others listen', {'bedroom': 'listen', 'kitchen': 'listen'})
    await flip('sim_living_room_offline', False)
    await expect('the camera comes back: listen', 'listen')
    await flip('cat_listening', False)
    await expect('private before the fault test', 'private')
    await flip('sim_kitchen_auto_tracking', True)
    await flip('sim_kitchen_stuck', True)
    await flip('cat_listening', True)
    await asyncio.sleep(6)
    seen = set()
    for _ in range(20):
        st = await states()
        seen.add(mode(st, 'kitchen'))
        await asyncio.sleep(.5)
    ck('a camera that refuses a setting goes back to private', 'private' in seen and 'listen' not in seen, seen)
    ck('the other cameras listen', mode(st, 'bedroom') == 'listen' or 'listen' in {mode(await states(), 'bedroom')}, mode(st, 'bedroom'))
    await flip('master_automation_pause', True)
    await flip('cat_listening', False)
    await expect('stop works during the security pause', {'bedroom': 'private', 'living_room': 'private'})


sys.exit(asyncio.run(main()))
