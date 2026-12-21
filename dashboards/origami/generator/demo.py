"""WO-0605: the Dean Demo dashboard (origami/dean_demo.yaml).

Home: sketch 36 (Morning paper) without the subway; the Brooklyn weather card opens a weather pop-up.
Weather: Brooklyn and every other Tomorrow.io location (family), each with the same pop-up.
Air: air quality (Tomorrow.io), sun and moon. Zigbee: the Zigbee2MQTT mesh.
Tomorrow.io locations and Zigbee2MQTT devices come from the HA entity and device registries, so a
new location or device shows at the next run of the generator (HA start, git-sync, Rebuild key).
Light on/off only through the SL scripts (skill home-assistant).
"""
import json, os, pathlib, re, yaml
from common import *  # noqa: F401,F403
import dashboards as D
import sketches as S

hdr = S.hdr

HOME_NAME = 'Brooklyn'
MET = 'weather.forecast_home'  # Met.no, until Tomorrow.io is set up
TIO_KEYS = ['feels_like', 'us_epa_air_quality_index', 'us_epa_health_concern', 'us_epa_primary_pollutant',
            'particulate_matter_2_5_mm', 'particulate_matter_10_mm', 'ozone', 'uv_index', 'tree_pollen_index',
            'grass_pollen_index', 'weed_pollen_index']
DARK = '#232427'
AMBER = '#E6C68A'
SKY = '#9FD3E6'
GREY = 'rgba(229, 227, 221, 0.62)'
WHITE = '#E5E3DD'


# --- Registry ----------------------------------------------------------------------------------
def _load(name):
    base = pathlib.Path(os.environ.get('DEMO_STORAGE') or (pathlib.Path(D.WWW).parent / '.storage' if D.WWW else '/config/.storage'))
    try:
        return json.loads((base / name).read_text())['data']
    except (OSError, ValueError, KeyError):
        return {}


def registry():
    ents = _load('core.entity_registry').get('entities', [])
    devs = {d['id']: d for d in _load('core.device_registry').get('devices', [])}
    return ents, devs


def slug(s):
    return re.sub(r'[^a-z0-9]+', '_', s.lower()).strip('_')


def locations(ents, devs):
    """Tomorrow.io locations: one device for each location, with its weather entity and sensors."""
    locs = {}
    for e in ents:
        if e.get('platform') != 'tomorrowio':
            continue
        dev = devs.get(e.get('device_id')) or {}
        name = dev.get('name_by_user') or dev.get('name') or 'Tomorrow.io'
        L = locs.setdefault(e.get('device_id') or name, {'name': name, 'weather': None, 'sensors': {}, 'off': []})
        eid = e['entity_id']
        if eid.startswith('weather.'):
            if not e.get('disabled_by') and (L['weather'] is None or 'daily' in eid):
                L['weather'] = eid
            continue
        uid = e.get('unique_id') or ''
        for k in TIO_KEYS:
            if uid.endswith('_' + k) or eid.endswith('_' + k):
                L['sensors'][k] = eid
                if e.get('disabled_by'):
                    L['off'].append(k)
    out = [L for L in locs.values() if L['weather']]
    home = next((L for L in out if L['name'].lower() in (HOME_NAME.lower(), 'home')), None)
    if home:
        home['name'] = HOME_NAME
        out.remove(home)
    else:
        home = {'name': HOME_NAME, 'weather': MET, 'sensors': {}, 'off': []}
    for L in [home] + out:
        L['slug'] = slug(L['name'])
    return home, sorted(out, key=lambda L: L['name'])


def has_key(e, key):
    """Zigbee2MQTT unique IDs look like 0x00158d..._linkquality_zigbee2mqtt; entity IDs end with the key."""
    uid = e.get('unique_id') or ''
    return e['entity_id'].endswith('_' + key) or uid.endswith('_' + key) or f'_{key}_' in uid


def zigbee(ents, devs):
    """Zigbee2MQTT devices from the device registry, and the bridge entities."""
    by_dev = {}
    for e in ents:
        by_dev.setdefault(e.get('device_id'), []).append(e)
    bridge, nodes = None, []
    for did, d in devs.items():
        ids = [i[1] for i in d.get('identifiers', []) if len(i) == 2 and str(i[1]).startswith('zigbee2mqtt_')]
        if not ids:
            continue
        es = by_dev.get(did, [])
        if any(i.startswith('zigbee2mqtt_bridge') for i in ids):
            bridge = {'version': d.get('sw_version') or '', 'ents': es}
            continue
        on = [e['entity_id'] for e in es if not e.get('disabled_by')]
        if not on:
            continue
        find = lambda key: next((e for e in es if has_key(e, key)), None)
        lqi, bat = find('linkquality'), find('battery')
        prim = next((x for x in on if x.split('.')[0] in ('light', 'switch', 'cover', 'climate', 'lock', 'fan')), None) \
            or next((x for x in on if x.split('.')[0] == 'sensor' and x != (lqi or {}).get('entity_id') and x != (bat or {}).get('entity_id')), on[0])
        nodes.append({'name': d.get('name_by_user') or d.get('name') or did, 'ents': on, 'primary': prim,
                      'lqi': lqi['entity_id'] if lqi and not lqi.get('disabled_by') else None, 'lqi_off': bool(lqi and lqi.get('disabled_by')),
                      'battery': bat['entity_id'] if bat and not bat.get('disabled_by') else None})
    def bent(key):
        if not bridge:
            return None
        e = next((e for e in bridge['ents'] if has_key(e, key) and not e.get('disabled_by')), None)
        return e['entity_id'] if e else None
    b = {'version': bridge['version'] if bridge else '', 'permit': bent('permit_join'), 'restart': bent('restart'),
         'link': bent('connection_state') or 'binary_sensor.zigbee2mqtt_bridge_connection_state'}
    return b, sorted(nodes, key=lambda n: n['name'].lower())


# --- Origami Weather helpers ---------------------------------------------------------------------
def owx(entity, containers, **kw):
    c = {'type': 'custom:origami-weather', 'weather_entity': entity, 'color_mode': 'dark', 'background_mode': 'color',
         'background_color': DARK, 'background_color_dark': DARK, 'card_height': 'content', 'card_padding': '20px',
         'sun_enabled': False, 'moon_enabled': False, 'cloud_effects': False, 'mist_effects': False, 'precipitation_effects': False,
         'night_sky_effects': False, 'bird_effects': False, 'balloon_effects': False, 'plane_effects': False, 'shadow': False,
         'button_containers': containers, 'grid_options': {'columns': 'full'}}
    c.update(kw)
    return c


def tx(text=None, attribute=None, entity=None, size=None, weight=None, color=None, fmt=None, precision=None, wrap=False, margin=None):
    e = {'type': 'text'}
    for k, v in (('text', text), ('attribute', attribute), ('entity', entity), ('size', size), ('weight', weight), ('color', color),
                 ('format', fmt), ('precision', precision), ('margin', margin)):
        if v is not None:
            e[k] = v
    if wrap:
        e['overflow'] = 'wrap'
    return e


def ic(icon, size=None, color=None, thresholds=None, entity=None):
    e = {'type': 'icon', 'icon': icon}
    if size:
        e['icon_size'] = size
    if color:
        e['color'] = color
    if thresholds:
        e['color_thresholds'] = thresholds
    if entity:
        e['entity'] = entity
    return e


def btn(entity, elements, **kw):
    b = {'entity': entity, 'elements': elements}
    b.update(kw)
    return b


def box(buttons, **kw):
    c = {'buttons': buttons}
    c.update(kw)
    return c


def caption(text):
    return hdr(text)


# --- Weather pop-up ------------------------------------------------------------------------------
def now_card(L, home):
    W = L['weather']
    feels = L['sensors'].get('feels_like')
    cont = [box([btn(W, [tx(attribute='temperature', size='64px', weight='700', precision=0, fmt='°', color=AMBER)]),
                 btn(W, [tx(size='22px', weight='700', color=WHITE, wrap=True)], style='vertical', width='60%')],
                gap='16px', align_items='center')]
    sub = []
    if feels:
        sub.append(btn(feels, [tx(text='Feels like ', size='14px', weight='500', color=GREY), tx(precision=0, fmt='°', size='14px', weight='600', color=WHITE)]))
    sub.append(btn(W, [tx(text='Wind ', size='14px', weight='500', color=GREY), tx(attribute='wind_speed', precision=0, size='14px', weight='600', color=WHITE)]))
    sub.append(btn(W, [tx(text='Humidity ', size='14px', weight='500', color=GREY), tx(attribute='humidity', fmt='%', size='14px', weight='600', color=WHITE)]))
    cont.append(box(sub, gap='16px', margin='4px 0 0'))
    if home:
        cont.append(box([btn('sensor.dean_weather_summary', [tx(size='16px', weight='500', color=WHITE, wrap=True)], width='100%')],
                        margin='16px 0 0', padding='16px 0 0', border='none'))
        cont.append(box([btn('sensor.dean_what_to_wear', [ic('mdi:tshirt-crew-outline', '18px', AMBER), tx(text='What to wear', size='15px', weight='700', color=AMBER)], width='100%'),
                         btn('sensor.dean_what_to_wear', [tx(size='15px', weight='500', color=WHITE, wrap=True)], width='100%')],
                        margin='16px 0 0', gap='6px'))
    return owx(W, cont)


TABS = [('temp', 'Temp.', 'temperature', '°', 0), ('rain', 'Rain chance', 'precipitation_probability', '%', 0), ('precip', 'Precip.', 'precipitation', ' mm', 1)]


def hours_card(L):
    W = L['weather']
    cont = [box([btn(W, [tx(text='Next 12 hours', size='13px', weight='600', color=GREY)], width='100%'),
                 btn(W, [tx(text='Hourly forecast', size='22px', weight='700', color=WHITE)], width='100%')], gap='2px'),
            box([btn(W, [tx(text=n, size='13px', weight='700', color=WHITE)], tap_action={'action': 'toggle', 'entity': 'origami.hours', 'state': k},
                     background=True, background_color='rgba(229, 227, 221, 0.10)', button_round=True, padding='6px 12px')
                 for k, n, _, _, _ in TABS], gap='8px', margin='14px 0 6px')]
    for i, (k, n, attr, unit, prec) in enumerate(TABS):
        states = ['off', k] if i == 0 else [k]
        hours = []
        for h in range(12):
            els = [tx(attribute='datetime', fmt='%H:%M', size='12px', weight='600', color=GREY), ic('weather', '26px'),
                   tx(attribute=attr, fmt=unit, precision=prec, size='14px', weight='700', color=WHITE)]
            if k == 'temp':
                els.append({'type': 'bar', 'bar_shape': 'curve', 'bar_height': '2px', 'bar_color': AMBER,
                            'bar_values': [{'attribute': 'temperature', 'marker_size': '6px', 'marker_color': AMBER}]})
            hours.append(btn(W, els, forecast='hourly', forecast_offset=h, style='vertical'))
        cont.append(box(hours, layout='horizontal-scroll', scroll_count=6, gap='6px', align='center', scroll_fade=True,
                        visibility=[{'condition': 'state', 'entity': 'origami.hours', 'state': states}]))
    cont.append(box([btn(W, [tx(text='Next 5 days', size='18px', weight='700', color=WHITE)]),
                     btn(W, [tx(text='min / max', size='13px', weight='600', color=GREY)])], justify_content='between', margin='18px 0 4px'))
    days = []
    for d in range(5):
        days.append(btn(W, [tx(attribute='datetime', fmt='%A', size='15px', weight='700', color=WHITE),
                            ic('weather', '24px'),
                            tx(attribute='templow', fmt='°', precision=0, size='14px', weight='600', color=GREY),
                            {'type': 'bar', 'bar_min': -15, 'bar_max': 35, 'bar_height': '6px', 'bar_width': '40%', 'bar_color': AMBER,
                             'bar_values': [{'attribute': 'templow'}, {'attribute': 'temperature'}], 'bar_marker_size': '0'},
                            tx(attribute='temperature', fmt='°', precision=0, size='15px', weight='700', color=WHITE)],
                        forecast='daily', forecast_offset=d, width='100%', align='spread', inner_gap='10px'))
    cont.append(box(days, layout='grid', columns=1, gap='10px'))
    return owx(W, cont, visibility_fade=True)


def weather_popup(L, home=False):
    hint = []
    if L['weather'] == MET:
        hint = [S.md('*Met.no until Tomorrow.io is set up: no "feels like", no rain chance per hour, no air quality.*')]
    p = popup(f"#weather_{L['slug']}", L['name'], [caption('Right now'), now_card(L, home), caption('The next hours and days'), hours_card(L)] + hint,
              values=[{'entity': L['weather'], 'icon': 'mdi:weather-partly-cloudy', 'show_state': True, 'show_background': False}])
    return p


def place_card(L):
    """A compact card for one place on the Weather tab; a tap opens its pop-up."""
    W = L['weather']
    cont = [box([btn(W, [tx(text=L['name'], size='14px', weight='700', color=GREY)], width='100%'),
                 btn(W, [tx(attribute='temperature', size='44px', weight='700', precision=0, fmt='°', color=AMBER)]),
                 btn(W, [tx(size='18px', weight='700', color=WHITE, wrap=True)], style='vertical')], gap='12px', align_items='center'),
            box([btn(W, [tx(attribute='datetime', fmt='%a', size='12px', weight='600', color=GREY), ic('weather', '22px'),
                         tx(attribute='temperature', fmt='°', precision=0, size='13px', weight='700', color=WHITE),
                         tx(attribute='templow', fmt='°', precision=0, size='12px', weight='500', color=GREY)],
                     forecast='daily', forecast_offset=d, style='vertical') for d in range(5)],
                justify_content='between', margin='10px 0 0')]
    return owx(W, cont, card_tap_action=nav(f"#weather_{L['slug']}"))


# --- Air, sun, moon ----------------------------------------------------------------------------
AQI_STEPS = [{'value': 0, 'color': '#7FB069'}, {'value': 51, 'color': '#D9C35A'}, {'value': 101, 'color': '#E39A55'},
             {'value': 151, 'color': '#D0645A'}, {'value': 201, 'color': '#A58BC4'}, {'value': 301, 'color': '#93485A'}]


def aqi_card(L, big=True):
    s = L['sensors']
    A = s.get('us_epa_air_quality_index')
    if not A:
        return S.md(f"**{L['name']}: no air quality yet.** Set up Tomorrow.io (steps below) and enable its air quality sensors.")
    W = L['weather']
    cont = [box([btn(A, [tx(text='Index AQI', size='13px', weight='700', color=GREY)], width='100%'),
                 btn(A, [tx(size='56px' if big else '36px', weight='700', precision=0, color=WHITE)]),
                 btn(s.get('us_epa_health_concern', A), [ic('mdi:circle', '12px', thresholds=AQI_STEPS, entity=A),
                                                          tx(size='18px', weight='700', color=WHITE),
                                                          tx(text=f"  {L['name']} · Tomorrow.io", size='13px', weight='500', color=GREY)])],
                gap='4px 14px', align_items='center'),
            box([btn(A, [{'type': 'bar', 'bar_min': 0, 'bar_max': 400, 'bar_height': '8px', 'bar_threshold_mode': 'segments',
                          'bar_thresholds': AQI_STEPS, 'bar_marker': True, 'bar_marker_size': '16px', 'bar_fill': False}], width='100%'),
                ], margin='12px 0 0', gap='4px'),
            box([btn(A, [tx(text=str(v), size='11px', weight='500', color=GREY)]) for v in (0, 50, 100, 150, 200, 300, 400)],
                justify_content='between')]
    pm = [(k, n) for k, n in (('particulate_matter_2_5_mm', 'PM2.5'), ('particulate_matter_10_mm', 'PM10'), ('ozone', 'Ozone')) if s.get(k)]
    if pm and big:
        cont.append(box([btn(W, [tx(text='Pollutants', size='13px', weight='600', color=GREY)], width='100%')]
                        + [btn(s[k], [tx(text=n, size='13px', weight='700', color=WHITE), tx(size='20px', weight='700', color=WHITE, precision=1, wrap=True)],
                               style='split', width='30%') for k, n in pm], margin='16px 0 0', gap='8px', justify_content='between'))
    if s.get('us_epa_primary_pollutant') and big:
        cont.append(box([btn(s['us_epa_primary_pollutant'], [tx(text='Main pollutant: ', size='13px', weight='500', color=GREY),
                                                             tx(size='13px', weight='700', color=WHITE)])], margin='10px 0 0'))
    return owx(W, cont)


def sun_card():
    cd = 'sensor.dean_sun_countdown'
    cont = [box([btn(cd, [tx(attribute='until', size='14px', weight='600', color=GREY)], width='100%'),
                 btn(cd, [tx(size='44px', weight='700', color=SKY)])], gap='2px'),
            box([btn('sun.sun', [{'type': 'bar', 'bar_shape': 'sun', 'bar_height': '2px', 'bar_color': AMBER, 'bar_marker_size': '14px'}],
                     width='100%', height='110px')], margin='10px 0 0'),
            box([btn(cd, [tx(text='Sunrise ', size='13px', weight='500', color=GREY), tx(attribute='sunrise', size='13px', weight='700', color=WHITE)]),
                 btn(cd, [tx(text='Sunset ', size='13px', weight='500', color=GREY), tx(attribute='sunset', size='13px', weight='700', color=WHITE)])],
                justify_content='between'),
            box([btn(cd, [tx(text='Day length', size='15px', weight='500', color=WHITE)]),
                 btn(cd, [tx(attribute='day_length', size='15px', weight='700', color=WHITE)])], justify_content='between', margin='8px 0 0'),
            box([btn('sun.sun', [ic('mdi:angle-acute', '16px', AMBER), tx(text='Solar elevation', size='13px', weight='500', color=GREY)], width='48%'),
                 btn('sun.sun', [ic('mdi:compass-outline', '16px', AMBER), tx(text='Azimuth', size='13px', weight='500', color=GREY)], width='48%'),
                 btn('sun.sun', [tx(attribute='elevation', fmt='°', precision=1, size='22px', weight='700', color=WHITE)], width='48%'),
                 btn('sun.sun', [tx(attribute='azimuth', fmt='°', precision=0, size='22px', weight='700', color=WHITE)], width='48%')],
                margin='16px 0 0', gap='4px')]
    return owx(MET, cont)


PHASES = [('New moon', 'mdi:moon-new'), ('Waxing crescent', 'mdi:moon-waxing-crescent'), ('First quarter', 'mdi:moon-first-quarter'),
          ('Waxing gibbous', 'mdi:moon-waxing-gibbous'), ('Full moon', 'mdi:moon-full'), ('Waning gibbous', 'mdi:moon-waning-gibbous'),
          ('Last quarter', 'mdi:moon-last-quarter'), ('Waning crescent', 'mdi:moon-waning-crescent')]


def moon_card():
    M = 'sensor.dean_moon_phase'
    cont = [box([btn(M, [tx(text='Current phase', size='14px', weight='600', color=GREY)], width='100%'),
                 btn(M, [tx(size='28px', weight='700', color=WHITE)], width='100%'),
                 btn(M, [tx(attribute='illumination', fmt='% of the disc is lit', size='14px', weight='500', color=GREY)], width='100%')], gap='2px'),
            box([btn(M, [ic(i, '30px', 'rgba(229, 227, 221, 0.35)', thresholds=[{'value': n, 'color': WHITE}])], style='vertical') for n, i in PHASES],
                justify_content='between', margin='16px 0 4px'),
            box([btn(M, [tx(text='New moon', size='12px', weight='500', color=GREY)]), btn(M, [tx(text='Full moon', size='12px', weight='500', color=GREY)]),
                 btn(M, [tx(text='Waning', size='12px', weight='500', color=GREY)])], justify_content='between'),
            box([btn(M, [tx(text='Next phase', size='13px', weight='500', color=GREY), tx(attribute='next_phase', size='17px', weight='700', color=WHITE)], style='split', width='48%'),
                 btn(M, [tx(text='In days', size='13px', weight='500', color=GREY), tx(attribute='next_phase_in_days', size='17px', weight='700', color=WHITE)], style='split', width='48%')],
                margin='16px 0 0', justify_content='between')]
    return owx(MET, cont)


def tio_help(home, others):
    off = sorted(set(home['off']))
    if home['weather'] != MET and not off:
        return []
    lines = ['### Weather data: Tomorrow.io']
    if home['weather'] == MET:
        lines += ['Tomorrow.io is not set up. Until then Brooklyn uses Met.no (no air quality, no "feels like").',
                  '1. Make a free account at tomorrow.io and copy the API key.',
                  '2. Settings > Devices & services > Add integration > **Tomorrow.io**: paste the key.',
                  '3. Add a location named **Brooklyn**; add one location for each family member (their city).',
                  '4. On each location, enable the sensors: Feels like, US EPA air quality index, US EPA health concern, '
                  'US EPA primary pollutant, PM2.5, PM10, Ozone.',
                  '5. Tap **Rebuild** below (or wait for the next HA start).']
    else:
        lines += ['Enable these Tomorrow.io sensors for Brooklyn: ' + ', '.join(off) + '. Then tap **Rebuild**.']
    return [S.md('\n'.join(lines)), rebuild_key()]


def rebuild_key():
    return bub('sub-buttons', modules=['origami_base', 'origami_button'], origami_button={'columns': 1},
               sub_button={'main': [], 'bottom': [{'name': 'Rebuild the dashboards', 'icon': 'mdi:refresh', 'show_name': True,
                                                   'tap_action': {'action': 'perform-action', 'perform_action': 'shell_command.dean_origami_generate',
                                                                  'confirmation': {'text': 'Write the Origami dashboards again from the generator?'}}}]})


# --- Zigbee ------------------------------------------------------------------------------------
def zigbee_section(b, nodes):
    if not nodes:
        return [section([hdr('Zigbee'), S.md('No Zigbee2MQTT devices in the device registry.')])]
    def arr(xs):
        return '[' + ', '.join(json.dumps(x) for x in xs) + ']'
    devs = arr([n['ents'] for n in nodes])
    lqis = arr([n['lqi'] for n in nodes if n['lqi']])
    stale_ids = arr([n['primary'] for n in nodes if n['primary'].startswith('sensor.')])
    UN = "['unavailable', 'unknown']"
    on_js = f"{devs}.filter((d) => d.some((id) => !{UN}.includes(states(id)))).length"
    off_js = f"{devs}.filter((d) => d.every((id) => {UN}.includes(states(id)))).length"
    stale_js = f"{stale_ids}.filter((id) => (Date.now() - Date.parse(hass.states[id]?.last_updated ?? 0)) > 8 * 3600 * 1000).length"
    lqi_js = f"((v) => v.length ? Math.round(v.reduce((a, b) => a + b, 0) / v.length) : null)({lqis}.map((id) => parseFloat(states(id))).filter((x) => !isNaN(x)))"
    score_js = (f"((on, all, lqi) => Math.round(on / all * (lqi === null ? 100 : 70) + (lqi === null ? 0 : lqi / 255 * 30)))"
                f"({on_js}, {len(nodes)}, {lqi_js})")
    head = header('Zigbee2MQTT', [{'name': 'Version', 'show_icon': False, 'origami_header': {'name': b['version'] or 'Zigbee2MQTT'}},
                                   {'entity': b['link'], 'icon': 'mdi:circle', 'show_state': True,
                                    'origami_header': {'name': js("state === 'on' ? 'Link up' : 'Link down'"),
                                                       'color': js("state === 'on' ? 'var(--green-color)' : 'var(--red-color)'")}}], size='large')
    score = bub('separator', name='Mesh score', modules=['origami_base', 'origami_header'],
                origami_header={'value_position': 'above', 'value_size': '72px', 'weight': 'bold'},
                sub_button={'main': [{'show_icon': False, 'tap_action': NONE, 'origami_header': {'name': js(score_js)}}]}, grid_options={'columns': 'full'})
    facts_ = bub('sub-buttons', modules=['origami_base', 'origami_tiles'], origami_tiles={'layout': 'list', 'slim': True, 'dividers': True, 'sign': 'none'},
                 sub_button={'main': [], 'bottom': [
                     {'name': 'Average LQI', 'icon': 'mdi:signal', 'origami_tiles': {'state': js(f"((v) => v === null ? 'No data' : v + ' / 255')({lqi_js})")}},
                     {'name': 'Devices', 'icon': 'mdi:zigbee', 'origami_tiles': {'state': str(len(nodes))}}]})
    stats = header('', [
        {'name': 'Online', 'icon': 'mdi:check-network-outline', 'origami_header': {'name': js(f"({on_js}) + ' online'"), 'color': 'var(--green-color)'}},
        {'name': 'Offline', 'icon': 'mdi:close-network-outline', 'origami_header': {'name': js(f"({off_js}) + ' offline'"), 'color': 'var(--red-color)'}},
        {'name': 'Issues', 'icon': 'mdi:alert-circle-outline', 'origami_header': {'name': js(f"(({off_js}) + ({stale_js})) + ' issues'"), 'color': 'var(--orange-color)'}}],
        style='chip')
    stats['origami_header']['scroll'] = True
    note = []
    if not any(n['lqi'] for n in nodes):
        note = [S.md('*LQI: the Zigbee2MQTT "Linkquality" sensors are disabled in HA. Enable them (Settings > Entities, search "linkquality") for the LQI column and the score.*')]
    # Issues: offline devices and sensors with no new value in 8 hours (server-side list)
    rows = ', '.join(f"({json.dumps(n['name'])}, {json.dumps(n['ents'])}, {json.dumps(n['primary'])})" for n in nodes)
    issues = S.md("{% set ns = namespace(out=[]) %}"
                  f"{{% for name, ents, prim in [{rows}] %}}"
                  "{% if ents | select('is_state', ['unavailable', 'unknown']) | list | count == ents | count %}"
                  "{% set ns.out = ns.out + ['**' ~ name ~ '** · Offline'] %}"
                  "{% elif prim.startswith('sensor.') and states[prim] is not none and (now() - states[prim].last_updated).total_seconds() > 28800 %}"
                  "{% set ns.out = ns.out + ['**' ~ name ~ '** · Stopped reporting: no reading in ' ~ ((now() - states[prim].last_updated).total_seconds() // 3600) | int ~ ' hours'] %}"
                  "{% endif %}{% endfor %}"
                  "### Mesh issues\n{{ ns.out | join('\\n\\n') if ns.out else 'No issues.' }}")
    ctrl = []
    if b['permit']:
        ctrl.append(bub('button', button_type='switch', entity=b['permit'], name='Permit join', icon='mdi:account-plus-outline', modules=['origami_base'],
                        origami_base={'compact': True, 'toggle': True, 'tile': True},
                        sub_button={'main': [{'icon': 'mdi:circle', 'show_background': True, 'tap_action': {'action': 'toggle'}}]}, rows=1))
    if b['restart']:
        ctrl.append(bub('button', button_type='name', entity=b['restart'], name='Restart Zigbee2MQTT', icon='mdi:restart', modules=['origami_base'],
                        origami_base={'compact': True, 'tile': True},
                        button_action={'tap_action': {'action': 'perform-action', 'perform_action': 'button.press', 'target': {'entity_id': b['restart']},
                                                      'confirmation': {'text': 'Restart Zigbee2MQTT? The lights do not react for about a minute.'}}}, rows=1))
    table_rows = []
    for n in nodes:
        cells = [{'entity': n['primary'], 'name': n['name'], 'show_name': True, 'css_class': 'device', 'icon': 'mdi:circle',
                  'origami_table': {'color': js(f"{json.dumps(n['ents'])}.every((id) => {UN}.includes(states(id))) ? 'var(--red-color)' : 'var(--green-color)'")}}]
        cells.append({'entity': n['lqi'], 'css_class': 'lqi'} if n['lqi'] else {'css_class': 'lqi', 'name': '–', 'show_name': True})
        cells.append({'entity': n['battery'], 'css_class': 'battery'} if n['battery'] else {'css_class': 'battery', 'name': 'mains', 'show_name': True})
        table_rows.append({'name': n['name'], 'group': cells})
    table = bub('sub-buttons', modules=['origami_base', 'origami_table'],
                origami_table={'columns': [{'name': 'device', 'width': '1fr', 'align': 'start'},
                                           {'name': 'lqi', 'icon': 'mdi:signal', 'text_template': js("num(state, 0)")},
                                           {'name': 'battery', 'icon': 'mdi:battery', 'text_template': js("num(state, 0, '%')")}]},
                sub_button={'bottom_layout': 'rows', 'main': [], 'bottom': table_rows}, grid_options={'columns': 'full', 'rows': 'auto'})
    return [section([head, score, facts_, stats] + note + ctrl), section([issues]), section([hdr('Devices'), table], 2)]


# --- The dashboard -----------------------------------------------------------------------------
def lead():
    s = S.onoff_sentence()
    s = s.replace("Subway: {{ states('sensor.subway_status') }}. ", '')
    return ("# {{ 'Good morning' if now().hour < 12 else 'Good evening' if now().hour >= 18 else 'Good afternoon' }}\n"
            "**{{ now().strftime('%A %-d %B') }}** — " + s)


def brooklyn_card(L):
    c = S.weather_card('diorama')
    c['weather_entity'] = L['weather']
    c = json.loads(json.dumps(c).replace(json.dumps(MET), json.dumps(L['weather'])))
    now = c['button_containers'][0]['buttons'][0]
    now['elements'].insert(0, {'type': 'text', 'text': L['name'], 'size': '14px', 'weight': '700'})
    c['card_tap_action'] = nav(f"#weather_{L['slug']}")
    return c


def main(out):
    ents, devs = registry()
    home, others = locations(ents, devs)
    bridge, nodes = zigbee(ents, devs)
    Z = D.Codes('Y', 'Dean Demo')
    out = pathlib.Path(out)
    (out / 'demo').mkdir(parents=True, exist_ok=True)

    def dump(obj):
        t = yaml.dump(obj, Dumper=D.NoAlias, sort_keys=False, allow_unicode=True, width=160)
        return re.sub(r'Y[0-9]+ · ', '', t)

    room_pops = [D.room_popup(r, Z, f"#popup_{r['key']}", windows=False) for r in ROOMS]
    places = [home] + others
    tabs = {
        'home': [section([S.md(lead()), brooklyn_card(home)], 2), section([hdr('Rooms'), S.rooms_list(slim=True)]),
                 section(room_pops + [weather_popup(home, home=True), D.climate_popup(Z), D.media_popup(Z)])],
        'weather': [section([hdr('Home'), place_card(home)] + ([hdr('Family')] + [place_card(L) for L in others] if others else
                                                                [S.md('*Family places: add one Tomorrow.io location for each place (see the Air tab), then Rebuild.*')]), 2),
                    section([weather_popup(L, home=(L is home)) for L in places])],
        'air': [section([caption('Air quality'), aqi_card(home)] + [aqi_card(L, big=False) for L in others if L['sensors'].get('us_epa_air_quality_index')]
                        + tio_help(home, others)),
                section([caption('Sun'), sun_card(), caption('Moon'), moon_card()])],
        'zigbee': zigbee_section(bridge, nodes),
    }
    for k, secs in tabs.items():
        (out / 'demo' / f'{k}.yaml').write_text(f'# WO-0605 Dean Demo, tab {k}. Generated.\n' + dump(secs))
    D.CODES[:] = [c for c in D.CODES if not c[0].startswith('Y')]
    views = [{'title': t, 'path': k, 'icon': i, 'type': 'sections', 'max_columns': 3, 'theme': 'Origami Light', 'sections': f'INCLUDE:demo/{k}.yaml'}
             for k, t, i in (('home', 'Home', 'mdi:home'), ('weather', 'Weather', 'mdi:weather-partly-cloudy'),
                             ('air', 'Air', 'mdi:weather-windy'), ('zigbee', 'Zigbee', 'mdi:zigbee'))]
    D.write_dashboard('dean_demo', 'Dean Demo', views)
    print('dean demo:', len(places), 'places,', len(nodes), 'zigbee devices')
