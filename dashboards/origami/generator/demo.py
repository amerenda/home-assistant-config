"""WO-0605, WO-0607: the Dean Demo dashboard (origami/dean_demo.yaml).

Home: "Good <light window>", who is home, the next calendar event, the outside temperature and the light
window (a tap opens the Calendar subview in the day view); the Brooklyn weather card; the last pet
while nobody is home, or what plays while somebody is home; the All rooms key; the room tiles (D1)
with the room pop-ups (E2); 4 scene boxes (F6).
Weather: Brooklyn and each other Pirate Weather location, each with a pop-up (now, alerts, hours,
days, air quality, sun); the moon at the bottom. Zigbee: the Zigbee2MQTT mesh.
Pirate Weather locations, Jellyfin players and Zigbee2MQTT devices come from the HA registries, so
a new one shows at the next run of the generator (HA start, git-sync, Rebuild key).
Light on/off only through the SL scripts (skill home-assistant).
"""
import json, os, pathlib, re, yaml
from common import *  # noqa: F401,F403
import dashboards as D
import sketches as S

hdr = S.hdr

HOME_NAME = 'Brooklyn'
MET = 'weather.forecast_home'  # Met.no, until Pirate Weather has a Brooklyn location
CALENDAR = 'calendar.amerenda89_gmail_com'
CAL_PATH = '/dean-demo/calendar'
# Pirate Weather sensors that the dashboard uses (unique ID <entry>-sensor-<key>, or <entry>-sensor-<key>-daily-0)
PW_KEYS = ['alerts', 'air_quality_index', 'apparent_temperature', 'ozone', 'smoke', 'uv_index', 'sunrise_time', 'sunset_time']
# Home scene boxes (F6): label, SL scene name (sensor.sl_scenes)
HOME_SCENES = [('Chill City', 'Chill City'), ('Movie', 'movie'), ('Lovely Ocean', 'lovely ocean'), ('Shower', 'shower')]
DARK = '#232427'
AMBER = '#E6C68A'
SKY = '#9FD3E6'
GREY = 'rgba(229, 227, 221, 0.62)'
WHITE = '#E5E3DD'
# WO-0621: theme "Origami" has a light and a dark mode; HA picks the mode from the profile (Light, Dark, Auto).
# HA shows dark only if the profile theme also has a dark mode; with a theme without modes (dean) it forces light.
THEME = 'Origami'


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
    entries = _load('core.config_entries').get('entries', [])
    areas = {a['id']: a['name'] for a in _load('core.area_registry').get('areas', [])}
    core = _load('core.config')
    home_at = (core.get('latitude'), core.get('longitude'))
    return ents, devs, entries, areas, home_at


def slug(s):
    return re.sub(r'[^a-z0-9]+', '_', s.lower()).strip('_')


PW_UID = re.compile(r'-sensor-([a-z0-9_]+?)(?:-daily-(\d+))?$')


def at_home(entry, home_at):
    """An entry at the HA home location (or 0/0, "use current location") is Brooklyn, whatever its title."""
    cfg = {**(entry.get('data') or {}), **(entry.get('options') or {})}
    try:
        lat, lon = float(cfg.get('latitude')), float(cfg.get('longitude'))
    except (TypeError, ValueError):
        return False
    if lat == 0 and lon == 0:
        return True
    hl, ho = home_at
    return hl is not None and ho is not None and abs(lat - hl) < 0.01 and abs(lon - ho) < 0.01


def locations(ents, devs, entries, home_at=(None, None)):
    """Pirate Weather locations: one config entry for each place. The name is the entry title."""
    pw = [e for e in entries if e.get('domain') == 'pirateweather']
    titles = {e['entry_id']: e.get('title') for e in pw}
    homes = {e['entry_id'] for e in pw if at_home(e, home_at)}
    order = [e['entry_id'] for e in pw]
    locs = {}
    for e in ents:
        if e.get('platform') != 'pirateweather':
            continue
        ce = e.get('config_entry_id')
        dev = devs.get(e.get('device_id')) or {}
        name = titles.get(ce) or dev.get('name_by_user') or dev.get('name') or 'Pirate Weather'
        L = locs.setdefault(ce or name, {'name': name, 'weather': None, 'sensors': {}, 'off': [], 'home': ce in homes,
                                         'order': order.index(ce) if ce in order else len(order)})
        eid = e['entity_id']
        if eid.startswith('weather.'):
            if not e.get('disabled_by'):
                L['weather'] = eid
            continue
        m = PW_UID.search(e.get('unique_id') or '')
        if not m or m.group(1) not in PW_KEYS or m.group(2) not in (None, '0'):
            continue
        key = m.group(1)
        if e.get('disabled_by'):
            L['off'].append(key)
        elif key not in L['sensors'] or m.group(2) is None:
            L['sensors'][key] = eid
    out = sorted([L for L in locs.values() if L['weather']], key=lambda L: L['order'])
    home = next((L for L in out if L['name'].strip().lower() in (HOME_NAME.lower(), 'home')), None) \
        or next((L for L in out if L['home']), None)
    if home:
        home['name'] = HOME_NAME
        out.remove(home)
    else:
        home = {'name': HOME_NAME, 'weather': MET, 'sensors': {}, 'off': []}
    for L in [home] + out:
        L['slug'] = slug(L['name'])
    return home, out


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


JELLYFIN_ICON = 'mdi:play-circle-outline'


# Rooms where a tablet (Jellyfin app) is the media source, not the speaker of common.ROOMS
TABLET_ROOMS = ['kitchen']


def dean_rooms(ents, devs, areas):
    """The rooms of this dashboard. A tablet room gets the Jellyfin players of its HA area instead of the speaker."""
    jelly = [p for p in players(ents, devs, areas, []) if p['icon'] == JELLYFIN_ICON]
    return [{**r, 'speaker': None, 'tablets': [p['entity'] for p in jelly if p['room'] == r['name']]}
            if r['key'] in TABLET_ROOMS else r for r in ROOMS]


def players(ents, devs, areas, room_list):
    """Media players with a room: the room TVs and speakers, and the Jellyfin players (room = HA area of the device)."""
    out, seen = [], set()
    for r in room_list:
        for k, icon in (('tv', 'mdi:television'), ('cast', 'mdi:cast'), ('speaker', 'mdi:speaker')):
            e = r.get(k)
            if e and e not in seen:
                seen.add(e)
                out.append({'entity': e, 'room': r['name'], 'icon': icon})
    for e in ents:
        if e.get('platform') != 'jellyfin' or not e['entity_id'].startswith('media_player.') or e.get('disabled_by'):
            continue
        dev = devs.get(e.get('device_id')) or {}
        room = areas.get(e.get('area_id') or dev.get('area_id'))
        # unique ID <server id>-<session id>: the session gives the profile (sensor.jellyfin_now_playing)
        uid = e.get('unique_id') or ''
        out.append({'entity': e['entity_id'], 'room': room or (dev.get('name_by_user') or dev.get('name') or 'Jellyfin'), 'icon': JELLYFIN_ICON,
                    'session': uid.split('-', 1)[1] if '-' in uid else '',
                    'device_id': next((i[1] for i in dev.get('identifiers', []) if len(i) == 2 and i[0] == 'jellyfin'), '')})
    return out


def profile_js(p):
    """The Jellyfin user of the player's session (by session ID, else the only session of its device), first letter capital."""
    sid, did = json.dumps(p.get('session', '')), json.dumps(p.get('device_id', ''))
    return ("((s) => s && s.user ? s.user.charAt(0).toUpperCase() + s.user.slice(1) : '')("
            f"((l) => l.find((x) => x.id === {sid}) || (l.filter((x) => x.device_id === {did}).length === 1 ? l.find((x) => x.device_id === {did}) : null))"
            "(hass.states['sensor.jellyfin_now_playing']?.attributes?.sessions || []))")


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


def tiles(rows, **ot):
    """An Origami Tiles list (slim rows, lines between them)."""
    o = {'layout': 'list', 'slim': True, 'dividers': True, 'sign': 'none'}
    o.update(ot)
    return bub('sub-buttons', modules=['origami_base', 'origami_tiles'], origami_tiles=o,
               sub_button={'main': [], 'bottom': rows}, grid_options={'columns': 'full', 'rows': 'auto'})


# --- Weather pop-up ------------------------------------------------------------------------------
def now_card(L, home):
    W = L['weather']
    feels = L['sensors'].get('apparent_temperature')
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


# key, name, forecast attribute, unit, decimals, scale of the curve (none: lowest to highest value)
TABS = [('temp', 'Temp.', 'temperature', '°', 0, {}), ('rain', 'Rain chance', 'precipitation_probability', '%', 0, {'bar_min': 0, 'bar_max': 100}),
        ('precip', 'Precip.', 'precipitation', ' mm', 1, {'bar_min': 0})]


def hours_card(L):
    W = L['weather']
    cont = [box([btn(W, [tx(text='Next 12 hours', size='13px', weight='600', color=GREY)], width='100%'),
                 btn(W, [tx(text='Hourly forecast', size='22px', weight='700', color=WHITE)], width='100%')], gap='2px'),
            box([btn(W, [tx(text=n, size='13px', weight='700', color=WHITE)], tap_action={'action': 'toggle', 'entity': 'origami.hours', 'state': k},
                     background=True, background_color='rgba(229, 227, 221, 0.10)', button_round=True, padding='6px 12px')
                 for k, n, *_ in TABS], gap='8px', margin='14px 0 6px')]
    for i, (k, n, attr, unit, prec, scale) in enumerate(TABS):
        states = ['off', k] if i == 0 else [k]
        hours = []
        for h in range(12):
            els = [tx(attribute='datetime', fmt='%H:%M', size='12px', weight='600', color=GREY), ic('weather', '26px'),
                   tx(attribute=attr, fmt=unit, precision=prec, size='14px', weight='700', color=WHITE)]
            # the same curve in each tab: the rows have the same height, so a tab change does not move the card
            els.append(dict({'type': 'bar', 'bar_shape': 'curve', 'bar_height': '2px', 'bar_color': AMBER,
                             'bar_values': [{'attribute': attr, 'marker_size': '6px', 'marker_color': AMBER}]}, **scale))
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
                            {'type': 'bar', 'bar_min': -15, 'bar_max': 35, 'bar_height': '6px', 'bar_width': '30%', 'bar_color': AMBER,
                             'bar_values': [{'attribute': 'templow'}, {'attribute': 'temperature'}], 'bar_marker_size': '0'},
                            tx(attribute='temperature', fmt='°', precision=0, size='15px', weight='700', color=WHITE)],
                        forecast='daily', forecast_offset=d, width='100%', align='spread', inner_gap='10px'))
    cont.append(box(days, layout='grid', columns=1, gap='10px'))
    # no visibility_fade: it keeps the old row in the layout for 350 ms, so the card grows and then shrinks
    return owx(W, cont)


def alerts_block(L):
    """Pirate Weather alerts: the sensor state is the count; one alert has title, severity, expires; more have _0, _1 ..."""
    a = L['sensors'].get('alerts')
    if not a:
        return []
    text = (f"{{% set n = states('{a}') | int(0) %}}{{% if n == 0 %}}No weather alerts.{{% else %}}{{% for i in range(n) %}}"
            "{% set k = '' if n == 1 else '_' ~ i %}"
            f"**{{{{ state_attr('{a}', 'title' ~ k) }}}}** · {{{{ state_attr('{a}', 'severity' ~ k) }}}}  \n"
            f"Until {{{{ as_timestamp(state_attr('{a}', 'expires' ~ k), 0) | timestamp_custom('%a %-d %b, %H:%M') }}}}\n\n"
            "{% endfor %}{% endif %}")
    head = header('Alerts', [{'entity': a, 'icon': 'mdi:alert-circle-outline', 'show_background': False,
                              'origami_header': {'name': js("(n => n ? n + (n === 1 ? ' alert' : ' alerts') : 'None')(parseInt(state) || 0)"),
                                                 'color': js("(parseInt(state) || 0) ? 'var(--orange-color)' : 'var(--green-color)'")}}])
    return [head, S.md(text)]


AQI_STEPS = [{'value': 0, 'color': '#7FB069'}, {'value': 51, 'color': '#D9C35A'}, {'value': 101, 'color': '#E39A55'},
             {'value': 151, 'color': '#D0645A'}, {'value': 201, 'color': '#A58BC4'}, {'value': 301, 'color': '#93485A'}]
AQI_WORD_JS = ("(v => isNaN(v) ? 'No data' : v <= 50 ? 'Good' : v <= 100 ? 'Moderate' : v <= 150 ? 'Unhealthy for some'"
               " : v <= 200 ? 'Unhealthy' : v <= 300 ? 'Very unhealthy' : 'Hazardous')(parseFloat(state))")


AQI_COLOR_JS = ("(v => isNaN(v) ? 'var(--secondary-text-color)' : " + json.dumps([s['color'] for s in AQI_STEPS])
                + "[[51, 101, 151, 201, 301].filter((x) => v >= x).length])(parseFloat(state))")


def aqi_block(L):
    s = L['sensors']
    A = s.get('air_quality_index')
    if not A:
        return [S.md(f"*{L['name']}: no air quality yet. Enable the Pirate Weather sensor Air Quality Index (Advanced > Units: us).*")]
    W = L['weather']
    head = header('Air quality', [{'entity': A, 'icon': 'mdi:circle', 'show_background': False,
                                   'origami_header': {'name': js(AQI_WORD_JS), 'color': js(AQI_COLOR_JS)}}])
    cont = [box([btn(A, [tx(text='US AQI', size='13px', weight='700', color=GREY)], width='100%'),
                 btn(A, [tx(size='56px', weight='700', precision=0, color=WHITE)]),
                 btn(A, [ic('mdi:circle', '14px', thresholds=AQI_STEPS, entity=A)])], gap='4px 14px', align_items='center'),
            box([btn(A, [{'type': 'bar', 'bar_min': 0, 'bar_max': 400, 'bar_height': '8px', 'bar_threshold_mode': 'segments',
                          'bar_thresholds': AQI_STEPS, 'bar_marker': True, 'bar_marker_size': '16px', 'bar_fill': False}], width='100%')],
                margin='12px 0 0', gap='4px'),
            box([btn(A, [tx(text=str(v), size='11px', weight='500', color=GREY)]) for v in (0, 50, 100, 150, 200, 300, 400)],
                justify_content='between')]
    more = [(k, n, u) for k, n, u in (('ozone', 'Ozone', ' DU'), ('smoke', 'Smoke', ' µg/m³'), ('uv_index', 'UV index', '')) if s.get(k)]
    if more:
        cont.append(box([btn(s[k], [tx(text=n, size='13px', weight='700', color=GREY), tx(size='20px', weight='700', color=WHITE, precision=0, fmt=u, wrap=True)],
                             style='split', width='30%') for k, n, u in more], margin='16px 0 0', gap='8px', justify_content='between'))
    return [head, owx(W, cont)]


SUN_REL_JS = ("(t => isNaN(t) ? '–' : (m => (m < 0 ? '' : 'in ') + Math.floor(Math.abs(m) / 60) + ' h '"
              " + String(Math.abs(m) % 60).padStart(2, '0') + ' min' + (m < 0 ? ' ago' : ''))(Math.round((t - Date.now()) / 60000)))"
              "(Date.parse(state))")


def sun_block(L, home=False):
    """Sunrise and sunset of the place, as a time from now (the place can be in another time zone)."""
    s = L['sensors']
    cards = [caption('Sun')]
    if home:
        cards.append(sun_card())
    rows = [{'entity': s[k], 'name': n, 'icon': i, 'tap_action': NONE, 'origami_tiles': {'state': js(SUN_REL_JS)}}
            for k, n, i in (('sunrise_time', 'Sunrise', 'mdi:weather-sunset-up'), ('sunset_time', 'Sunset', 'mdi:weather-sunset-down')) if s.get(k)]
    if rows:
        cards.append(tiles(rows))
    elif not home:
        cards.append(S.md(f"*{L['name']}: enable the Pirate Weather sensors Sunrise and Sunset (daily forecast, day 0).*"))
    return cards


def weather_popup(L, home=False):
    hint = []
    if L['weather'] == MET:
        hint = [S.md('*Met.no until a Pirate Weather location named Brooklyn exists: no "feels like", no alerts, no air quality.*')]
    cards = ([caption('Right now'), now_card(L, home)] + alerts_block(L) + [caption('The next hours and days'), hours_card(L)]
             + aqi_block(L) + sun_block(L, home) + hint)
    return popup(f"#weather_{L['slug']}", L['name'], cards,
                 values=[{'entity': L['weather'], 'icon': 'mdi:weather-partly-cloudy', 'show_state': True, 'show_background': False}])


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
    # The buttons fill the card, and a button without its own tap opens HA's more-info dialog: each one opens the pop-up too
    tap = nav(f"#weather_{L['slug']}")
    for c in cont:
        for b in c['buttons']:
            b['tap_action'] = tap
    return owx(W, cont, card_tap_action=tap)


# --- Sun and moon (home) -------------------------------------------------------------------------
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
                 btn(cd, [tx(attribute='day_length', size='15px', weight='700', color=WHITE)])], justify_content='between', margin='8px 0 0')]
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
            box([btn(M, [tx(text='Next phase', size='13px', weight='500', color=GREY), tx(attribute='next_phase', size='17px', weight='700', color=WHITE)], style='split', width='48%'),
                 btn(M, [tx(text='In days', size='13px', weight='500', color=GREY), tx(attribute='next_phase_in_days', size='17px', weight='700', color=WHITE)], style='split', width='48%')],
                margin='16px 0 0', justify_content='between')]
    return owx(MET, cont)


# --- Weather places form (packages/weather_places.yaml, scripts_shell/weather_places.py) --------------
def places_form():
    """Add, rename and remove a watched place. The city is looked up with Open-Meteo; the script copies the home settings."""
    inputs = {'type': 'entities', 'grid_options': {'columns': 'full'}, 'entities': [
        {'entity': 'input_text.weather_place_city', 'name': 'City (for example Frisco, CO)', 'icon': 'mdi:city-variant-outline'},
        {'entity': 'input_text.weather_place_name', 'name': 'Name (empty = the city)', 'icon': 'mdi:rename'},
        {'entity': 'select.weather_place', 'name': 'Watched place (rename, remove)', 'icon': 'mdi:map-marker'}]}
    remove = act('script.weather_place_remove')
    remove['confirmation'] = {'text': 'Remove the selected watched place?'}
    keys = bub('sub-buttons', modules=['origami_base', 'origami_button'], origami_button={'columns': 3},
               sub_button={'main': [], 'bottom': [
                   {'name': 'Add', 'icon': 'mdi:map-marker-plus', 'show_name': True, 'tap_action': act('script.weather_place_add')},
                   {'name': 'Rename', 'icon': 'mdi:rename', 'show_name': True, 'tap_action': act('script.weather_place_rename')},
                   {'name': 'Remove', 'icon': 'mdi:map-marker-remove', 'show_name': True, 'tap_action': remove}]},
               grid_options={'columns': 'full', 'rows': 'auto'})
    usage = tiles([{'entity': 'sensor.weather_places', 'name': 'Pirate Weather calls', 'icon': 'mdi:counter', 'tap_action': NONE,
                    'origami_tiles': {'state': js("(a => a.calls_per_day ? a.calls_per_day + ' a day (limit about ' + Math.round(a.calls_per_month_limit / 31) + ')' : '–')"
                                                  "(hass.states['sensor.weather_places']?.attributes || {})")}}])
    status = S.md("{{ states('input_text.weather_place_status') if states('input_text.weather_place_status') not in ['', 'unknown'] else '' }}")
    return [hdr('Edit places'), inputs, keys, status, usage]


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
    facts_ = tiles([{'name': 'Average LQI', 'icon': 'mdi:signal', 'origami_tiles': {'state': js(f"((v) => v === null ? 'No data' : v + ' / 255')({lqi_js})")}},
                    {'name': 'Devices', 'icon': 'mdi:zigbee', 'origami_tiles': {'state': str(len(nodes))}}])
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


# --- Home: greeting ------------------------------------------------------------------------------
WINDOW_JS = "states('sensor.sl_current_window')"
# A Date whose fields are the time in the HA time zone (the SL windows and the calendar use HA local time)
HA_NOW_JS = "new Date(new Date().toLocaleString('en-US', { timeZone: hass.config.time_zone }))"
# The start of the next light window, from the SL profiles (sensor.sl_windows): today after now, or the first one tomorrow
NEXT_WINDOW_JS = (
    "(() => { const d = hass.states['sensor.sl_windows']?.attributes?.data || {};"
    " const days = ['sunday', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday'];"
    " const iso = (t) => t.getFullYear() + '-' + String(t.getMonth() + 1).padStart(2, '0') + '-' + String(t.getDate()).padStart(2, '0');"
    " const prof = (t) => (d.profiles || {})[(d.date_assignments || {})[iso(t)] || (d.day_assignments || {})[days[t.getDay()]]] || {};"
    f" const now = {HA_NOW_JS}; const hm = String(now.getHours()).padStart(2, '0') + ':' + String(now.getMinutes()).padStart(2, '0');"
    " const today = Object.values(prof(now)).filter((v) => v > hm).sort();"
    " const first = Object.values(prof(new Date(now.getTime() + 86400000))).sort();"
    " return today.length ? today[0] : first.length ? first[0] : ''; })()")
CAP_JS = "(s => s ? s.charAt(0).toUpperCase() + s.slice(1) : '')"
GREET_JS = f"'Good ' + ({WINDOW_JS} || 'day')"
WINDOW_STATE_JS = f"{CAP_JS}({WINDOW_JS}) + ((t => t ? ' · until ' + t : '')({NEXT_WINDOW_JS}))"
# Who is home: the first name of each person at home (PEOPLE in common.py)
# WO-0641: the trusted guests that are home (packages/trusted_guests.yaml) add "A guest is home"
PRESENCE_JS = ("(p => { const n = p.filter((e) => states(e) === 'home').map((e) => (hass.states[e]?.attributes?.friendly_name || e).split(' ')[0]);"
               " const g = (hass.states['sensor.trusted_guests']?.attributes?.guests || []).filter((x) => states(x.entity_id) === 'home').length;"
               " const guests = g === 0 ? '' : g === 1 ? 'A guest is home' : g + ' guests are home';"
               " const members = n.length === 0 ? '' : n.length === 1 ? n[0] + ' is home'"
               " : n.slice(0, -1).join(', ') + ' and ' + n[n.length - 1] + ' are home';"
               " return [members, guests].filter(Boolean).join(' · ') || 'No one is home'; })(" + json.dumps(PEOPLE) + ")")
EVENT_NAME_JS = f"(hass.states['{CALENDAR}']?.attributes?.message || 'No event').trim()"
EVENT_WHEN_JS = (
    "((a, on) => { if (!a.start_time) return ''; if (on) return 'Now';"
    f" const s = new Date(a.start_time.replace(' ', 'T')); const now = {HA_NOW_JS};"
    " const day = (t) => new Date(t.getFullYear(), t.getMonth(), t.getDate()).getTime();"
    " const diff = Math.round((day(s) - day(now)) / 86400000);"
    " const d = diff === 0 ? 'Today' : diff === 1 ? 'Tomorrow' : s.toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' });"
    " return a.all_day ? d : d + ' ' + s.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' }); })"
    f"(hass.states['{CALENDAR}']?.attributes || {{}}, states('{CALENDAR}') === 'on')")


def greeting(home):
    W = home['weather']
    big = bub('separator', name='', modules=['origami_base', 'origami_header'],
              origami_header={'value_position': 'above', 'value_size': '44px', 'weight': 'bold'},
              sub_button={'main': [{'show_icon': False, 'tap_action': nav(CAL_PATH), 'origami_header': {'name': js(GREET_JS)}}]},
              grid_options={'columns': 'full'})
    who = bub('separator', name='', modules=['origami_base', 'origami_header'],
              origami_header={'value_position': 'above', 'value_size': 'var(--ha-font-size-l)', 'weight': 'medium'},
              sub_button={'main': [{'show_icon': False, 'tap_action': NONE, 'origami_header': {'name': js(PRESENCE_JS)}}]},
              grid_options={'columns': 'full'})
    facts = tiles([
        {'entity': CALENDAR, 'icon': 'mdi:calendar-outline', 'tap_action': nav(CAL_PATH),
         'origami_tiles': {'name': js(EVENT_NAME_JS), 'state': js(EVENT_WHEN_JS)}},
        {'entity': W, 'name': 'Outside', 'icon': 'mdi:thermometer', 'tap_action': nav(f"#weather_{home['slug']}"),
         'origami_tiles': {'state': js(f"(a => a.temperature !== undefined ? num(a.temperature, 0) + '°' : '–')(hass.states['{W}']?.attributes || {{}})")}},
        {'entity': 'sensor.sl_current_window', 'name': 'Light window', 'icon': 'mdi:clock-time-four-outline', 'tap_action': NONE,
         'origami_tiles': {'state': js(WINDOW_STATE_JS)}}])
    return [big, who, facts]


def calendar_view():
    return {'title': 'Calendar', 'path': 'calendar', 'icon': 'mdi:calendar', 'subview': True, 'back_path': '/dean-demo/home',
            'type': 'panel', 'theme': THEME, 'cards': [{'type': 'calendar', 'entities': [CALENDAR], 'initial_view': 'dayGridDay'}]}


# --- Home: pet or media --------------------------------------------------------------------------
def pet_or_media(plist):
    nobody = [{'condition': 'state', 'entity': 'zone.home', 'state': '0'}]
    somebody = [{'condition': 'state', 'entity': 'zone.home', 'state_not': '0'}]
    loc, ts = 'input_text.event_image_location', 'input_text.event_image_timestamp'
    where = f"(s => s ? s.split('_').map((p) => p.charAt(0).toUpperCase() + p.slice(1)).join(' ') : '–')(states('{loc}'))"
    when = ("(s => /^\\d{8}_\\d{6}$/.test(s) ? new Date(+s.slice(0, 4), +s.slice(4, 6) - 1, +s.slice(6, 8), +s.slice(9, 11), +s.slice(11, 13))"
            ".toLocaleString(undefined, { weekday: 'short', hour: '2-digit', minute: '2-digit' }) : '')"
            f"(states('{ts}'))")
    pet = {'type': 'vertical-stack', 'cards': [
        header('Last pet seen', [{'entity': loc, 'icon': 'mdi:paw', 'show_background': False, 'origami_header': {'name': js(f"{where} + ' · ' + {when}")}}]),
        {'type': 'conditional', 'conditions': [{'condition': 'state', 'entity': loc, 'state_not': ''},
                                               {'condition': 'state', 'entity': loc, 'state_not': 'unknown'}],
         'card': {'type': 'markdown', 'content': f"{{% set loc = states('{loc}') %}}{{% set ts = states('{ts}') %}}![Pet](/local/pets/{{{{ loc }}}}_{{{{ ts }}}}.jpg)"}}]}
    cards = [{'type': 'conditional', 'conditions': nobody, 'card': pet, 'grid_options': {'columns': 'full'}}]
    jelly = {}
    for p in plist:
        if p['icon'] == JELLYFIN_ICON:
            jelly.setdefault(p['room'], []).append(p['entity'])
    for p in plist:
        # WO-0626: a Jellyfin card shows read-only progress; its volume goes through CEC to the receiver, so HA cannot show it
        c = media_card(p['entity'], p['room'], icon=p['icon'], progress=p['icon'] == JELLYFIN_ICON)
        # A room TV or speaker does not show while a Jellyfin player in the same room plays (the Jellyfin card has the title)
        quiet = [] if p['icon'] == JELLYFIN_ICON else [{'condition': 'state', 'entity': j, 'state_not': 'playing'} for j in jelly.get(p['room'], [])]
        who = []
        if p['icon'] == JELLYFIN_ICON:
            who = [{'entity': 'sensor.jellyfin_now_playing', 'name': 'Profile', 'icon': 'mdi:account', 'show_background': False, 'tap_action': NONE,
                    'origami_header': {'name': js(profile_js(p)), 'hidden': js(f"!({profile_js(p)})")}}]
        cards.append({'type': 'conditional', 'conditions': somebody + [{'condition': 'state', 'entity': p['entity'], 'state': 'playing'}] + quiet,
                      'card': {'type': 'vertical-stack', 'cards': [header(f"Playing · {p['room']}", who or None), c]}, 'grid_options': {'columns': 'full'}})
    return cards


# --- Home: rooms and scenes ------------------------------------------------------------------------
def room_scenes_js(r):
    return (f"((hass.states['sensor.sl_scenes']?.attributes?.scenes) || [])"
            f".filter((s) => s.room === {json.dumps(r['name'])} && s.window === undefined)")


TITLE_JS = "(s => s.replace(/\\b\\w/g, (c) => c.toUpperCase()))"


def scenes_mini_all(r, slots=8):
    """E3 scene key: the 4 window keys of the room, then its other SL scenes (script.origami_room_scene, by position)."""
    bottom = [{'name': n, 'icon': i, 'show_name': True, 'tap_action': room_window(r, w)} for w, n, i in WINDOWS]
    for i in range(slots):
        one = f"{room_scenes_js(r)}[{i}]"
        bottom.append({'name': f'Scene {i + 1}', 'icon': 'mdi:palette-outline', 'show_name': True,
                       'tap_action': act('script.origami_room_scene', room=r['name'], index=i),
                       'origami_button': {'hidden': js(f"!{one}"), 'name': js(f"(s => s ? {TITLE_JS}(s.name) : '')({one})")}})
    # A fixed width: the scene names come from templates, so fit-content does not see them
    return {'width': '230px', 'frameless': True, 'cards': [bub(
        'sub-buttons', modules=['origami_base', 'origami_button'],
        origami_button={'columns': 1, 'icon_size': 'var(--icon-size-xs)', 'active': js("states('sensor.sl_current_window')")},
        sub_button={'main': [], 'bottom': bottom})]}


def room_popup(r, Z):
    """E2 room pop-up without the time-of-day keys; its scene key (E3) also lists the other scenes of the room."""
    p = D.room_popup(r, Z, f"#popup_{r['key']}", windows=False)
    p['origami_popup']['mini_popups']['scenes'] = scenes_mini_all(r)
    return p


# Colors of an SL scene for its box: up to 3 bulbs (xy color, color temperature, or white)
SCENE_GRAD_JS = (
    "(s => { const g = (v) => v <= 0.0031308 ? 12.92 * v : 1.055 * Math.pow(v, 1 / 2.4) - 0.055;"
    " const xy = (x, y) => { const Y = 1, X = Y / y * x, Z = Y / y * (1 - x - y);"
    " const c = [X * 1.656492 - Y * 0.354851 - Z * 0.255038, -X * 0.707196 + Y * 1.655397 + Z * 0.036152, X * 0.051713 - Y * 0.121364 + Z * 1.011530].map((v) => Math.max(0, g(v)));"
    " const m = Math.max(...c, 1e-6); return 'rgb(' + c.map((v) => Math.round(v / m * 255)).join(', ') + ')'; };"
    " const one = (l) => l.color && l.color.x ? xy(l.color.x, l.color.y) : l.color_temp ? (l.color_temp >= 400 ? '#FFB46B' : l.color_temp >= 300 ? '#FFD39B' : '#FFF0DA') : '#FFE2B0';"
    " const c = Object.values(s.lights || {}).slice(0, 3).map(one);"
    " return 'linear-gradient(135deg, ' + (c.length > 1 ? c : [c[0] || '#FFE2B0', c[0] || '#FFE2B0']).join(', ') + ')'; })")


def scene_boxes():
    bottom = []
    for label_, name in HOME_SCENES:
        find = f"((hass.states['sensor.sl_scenes']?.attributes?.scenes) || []).find((s) => s.name === {json.dumps(name)})"
        bottom.append({'name': label_, 'icon': 'mdi:palette', 'show_name': True, 'content_layout': 'icon-top',
                       'tap_action': act('script.sl_scene_apply_name', name=name),
                       'origami_button': {'field': js(f"(s => s ? {SCENE_GRAD_JS}(s) : 'var(--fill-quiet)')({find})"),
                                          'label': js(f"(s => s ? s.room : 'Not found')({find})"),
                                          'disabled': js(f"!{find}")}})
    return bub('sub-buttons', modules=['origami_base', 'origami_button'], origami_button={'columns': 2},
               sub_button={'main': [], 'bottom': bottom}, grid_options={'columns': 'full', 'rows': 'auto'})


def brooklyn_card(L):
    c = S.weather_card('diorama')
    c['weather_entity'] = L['weather']
    c = json.loads(json.dumps(c).replace(json.dumps(MET), json.dumps(L['weather'])))
    now = c['button_containers'][0]['buttons'][0]
    now['elements'].insert(0, {'type': 'text', 'text': L['name'], 'size': '14px', 'weight': '700'})
    c['card_tap_action'] = nav(f"#weather_{L['slug']}")
    return c


# --- The dashboard -----------------------------------------------------------------------------
def main(out):
    ents, devs, entries, areas, home_at = registry()
    home, others = locations(ents, devs, entries, home_at)
    bridge, nodes = zigbee(ents, devs)
    dean = dean_rooms(ents, devs, areas)
    plist = players(ents, devs, areas, dean)
    Z = D.Codes('Y', 'Dean Demo')
    out = pathlib.Path(out)
    (out / 'demo').mkdir(parents=True, exist_ok=True)

    def dump(obj):
        t = yaml.dump(obj, Dumper=D.NoAlias, sort_keys=False, allow_unicode=True, width=160)
        return re.sub(r'Y[0-9]+ · ', '', t)

    places = [home] + others
    rooms = [room_card(r, nav(f"#popup_{r['key']}")) for r in dean]
    tabs = {
        'home': [section(greeting(home) + [brooklyn_card(home)], 2),
                 section(pet_or_media(plist) + [D.all_rooms_card(), hdr('Rooms')] + rooms),
                 section([hdr('Scenes'), scene_boxes()]),
                 section([room_popup(r, Z) for r in dean] + [weather_popup(home, home=True)])],
        'weather': [section([hdr('Home'), place_card(home)] + ([hdr('Watched')] + [place_card(L) for L in others] if others else []), 2),
                    section(places_form(), 2),
                    section([caption('Moon'), moon_card()], 2),
                    section([weather_popup(L, home=(L is home)) for L in places])],
        'zigbee': zigbee_section(bridge, nodes),
    }
    for k, secs in tabs.items():
        (out / 'demo' / f'{k}.yaml').write_text(f'# WO-0605/WO-0607 Dean Demo, tab {k}. Generated.\n' + dump(secs))
    D.CODES[:] = [c for c in D.CODES if not c[0].startswith('Y')]
    views = [{'title': t, 'path': k, 'icon': i, 'type': 'sections', 'max_columns': 3, 'theme': THEME, 'sections': f'INCLUDE:demo/{k}.yaml'}
             for k, t, i in (('home', 'Home', 'mdi:home'), ('weather', 'Weather', 'mdi:weather-partly-cloudy'), ('zigbee', 'Zigbee', 'mdi:zigbee'))]
    views.append(calendar_view())
    D.write_dashboard('dean_demo', 'Dean', views)
    print('dean demo:', len(places), 'places,', len(nodes), 'zigbee devices,', len(plist), 'players')
