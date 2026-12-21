"""WO-0587: Origami layout sketches. Different arrangements of the main screen, each with a number.

Families of 1 to 3 sketches (no more than 3 in one family). Each sketch is a subview of the
Origami Lab (/origami-lab/s01 ...); the Sketches tab of the Lab lists them.
No time-window keys (Alex, 2026-12-21). Light on/off only through the SL scripts.
"""
import pathlib, re, yaml
from common import *  # noqa: F401,F403
import dashboards as D

SK = []      # dict(family, title, idea, source, build)
FAM = []     # family names, in order


def sketch(family, title, idea, source=''):
    def deco(fn):
        if family not in FAM:
            FAM.append(family)
        assert sum(1 for s in SK if s['family'] == family) < 3, family  # no more than 3 in one family
        SK.append(dict(family=family, title=title, idea=idea, source=source, build=fn))
        return fn
    return deco


Z = None  # code counter for the pop-up parts; their codes do not show in a sketch


def pops():
    return 'INCLUDE:lab/sketch-popups.yaml'


def hdr(name, values=None, style=None, size=None):
    return header(name, values, style=style, size=size)


# --- Blocks ----------------------------------------------------------------------
GREET_JS = "(h => h < 5 ? 'Still awake?' : h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : h < 22 ? 'Good evening' : 'Good night')(new Date().getHours())"
DATE_JS = "new Date().toLocaleDateString(undefined, {weekday: 'long', day: 'numeric', month: 'long'})"


def greet(above=None, size=None):
    oh = {'value_position': 'above', 'value_size': 'var(--ha-font-size-s)', 'value_max_width': '220px'}
    if size:
        oh['size'] = size
    return bub('separator', name=js(GREET_JS), modules=['origami_base', 'origami_header'], origami_header=oh,
               sub_button={'main': [{'show_icon': False, 'tap_action': NONE, 'origami_header': {'name': js(above or DATE_JS)}}]},
               grid_options={'columns': 'full'})


def rooms_cards(tap=None, variant='default'):
    return [room_card(r, tap(r) if tap else nav(f"#popup_{r['key']}"), variant=variant) for r in ROOMS]


def room_tiles(columns=2, scroll=False, state='temp'):
    ot = {'scroll': True} if scroll else {'columns': columns}
    bottom = []
    for r in ROOMS:
        b = {'entity': light(r), 'name': r['name'], 'icon': r['icon'], 'tap_action': nav(f"#popup_{r['key']}")}
        if state == 'temp' and r['temp']:
            b['origami_tiles'] = {'state': js(f"num(states('{temp(r)}'), 1) + '° · ' + (state === 'on' ? 'lights on' : 'lights off')")}
        bottom.append(b)
    return bub('sub-buttons', modules=['origami_base', 'origami_tiles'], origami_tiles=ot,
               sub_button={'main': [], 'bottom': bottom}, grid_options={'columns': 'full', 'rows': 'auto'})


def rooms_list(slim=False):
    ot = {'layout': 'list', 'pending': True}
    if slim:
        ot.update(slim=True, dividers=True)
    return bub('sub-buttons', modules=['origami_base', 'origami_tiles'], origami_tiles=ot, sub_button={'main': [], 'bottom': [
        {'entity': light(r), 'name': r['name'], 'icon': r['icon'], 'tap_action': room_toggle(r),
         'origami_tiles': {'sign': 'switch', 'on': js("state === 'on'"),
                           **({'state': js(f"num(states('{temp(r)}'), 1) + '° · ' + num(states('{hum(r)}'), 0, '%')")} if r['temp'] else {})}}
        for r in ROOMS]})


def favorites(scroll=True):
    fav = [{'entity': 'sensor.subway_status', 'name': 'Subway', 'icon': 'mdi:subway-variant', 'tap_action': nav('#popup_train')},
           {'entity': BY_KEY['bedroom']['ac'], 'name': 'Bed AC', 'icon': 'mdi:air-conditioner', 'tap_action': nav('#popup_climate')},
           {'entity': 'media_player.shield', 'name': 'Living TV', 'icon': 'mdi:television', 'tap_action': nav('#popup_media'),
            'origami_tiles': {'image': js('attr.entity_picture')}},
           {'entity': 'binary_sensor.living_room_animal', 'name': 'Uni', 'icon': 'mdi:cat', 'tap_action': nav('#popup_cams'),
            'origami_tiles': {'state': js("state === 'on' ? 'Seen now' : 'Last seen ' + ago('binary_sensor.living_room_animal')")}},
           {'entity': 'person.eirill', 'name': 'Eirill', 'tap_action': nav('#popup_people')},
           {'entity': 'sensor.system_monitor_processor_use', 'name': 'Server', 'icon': 'mdi:server', 'tap_action': nav('#popup_server')}]
    ot = {'scroll': True} if scroll else {'columns': 2}
    return bub('sub-buttons', modules=['origami_base', 'origami_tiles'], origami_tiles=ot, sub_button={'main': [], 'bottom': fav},
               grid_options={'columns': 'full', 'rows': 'auto'})


def all_rooms():
    return D.all_rooms_card()


def clock(size='large', style='digital'):
    return {'type': 'clock', 'clock_size': size, 'clock_style': style, 'grid_options': {'columns': 'full'}}


def calendar(view='listWeek'):
    """The calendars of the Kitchen dashboard (auto-entities; Mealie excluded)."""
    return {'type': 'custom:auto-entities', 'grid_options': {'columns': 'full'}, 'card': {'type': 'calendar', 'initial_view': view},
            'card_param': 'entities', 'filter': {'include': [{'domain': 'calendar'}], 'exclude': [{'entity_id': 'calendar.mealie_*'}]},
            'else': {'type': 'markdown', 'content': 'No calendar.'}}


def dinner():
    return {'type': 'custom:auto-entities', 'grid_options': {'columns': 'full'}, 'card': {'type': 'calendar', 'initial_view': 'listDay'},
            'card_param': 'entities', 'filter': {'include': [{'entity_id': 'calendar.mealie_*'}]},
            'else': {'type': 'markdown', 'content': 'No meal plan.'}}


def trains():
    """Northbound departures at Atlantic Av and Bergen St: the first card of the Subway dashboard."""
    p = pathlib.Path(__file__).resolve().parents[2] / 'views/subway/overview.yaml'  # dashboards/views/subway
    c = yaml.safe_load(p.read_text())['sections'][0]['cards'][1]
    c['grid_options'] = {'columns': 'full'}
    return c


def subway_status(big=False):
    return bub('button', button_type='state', entity='sensor.subway_status', name='Subway', icon='mdi:subway-variant',
               modules=['origami_base'], origami_base={'large': big}, state_content='state', button_action={'tap_action': nav('#popup_train')},
               sub_button={'main': [{'icon': 'mdi:chevron-right'}]}, rows=1.375)


def ac_cards():
    return [ac_card(r, name=r['name']) for r in ROOMS if r.get('ac')]


def temps_graph(hours=24, extra=None):
    og = {'fill': 'none', 'values': True, 'hours_to_show': hours,
          'entities': [{'entity': temp(r), 'name': r['short']} for r in TEMP_ROOMS] + [{'entity': BY_KEY['living_room']['ac_out'], 'name': 'Out'}]}
    if extra:
        og.update(extra)
    return bub('button', button_type='name', show_icon=False, show_name=False, modules=['origami_base', 'origami_graph'],
               origami_base={'frameless': True}, origami_graph=og, grid_options={'columns': 'full'})


def spark(r):
    return bub('button', button_type='name', entity=temp(r), name=r['name'], icon=r['icon'], modules=['origami_base', 'origami_graph'],
               origami_graph={'entities': [temp(r)], 'position': 'background', 'color': 'temperature'}, button_action={'tap_action': nav(f"#popup_{r['key']}")},
               sub_button={'main': [{'entity': temp(r), 'show_state': True, 'show_icon': False, 'show_background': True},
                                    {'entity': light(r), 'icon': 'mdi:lightbulb', 'show_background': True, 'tap_action': room_toggle(r)}]}, rows=1.375)


def power_bars():
    return [bub('button', button_type='name', entity=r['ac_power'], name=f"{r['short']} AC", icon='mdi:flash',
                modules=['origami_base', 'origami_graph'],
                origami_graph={'entities': [{'entity': r['ac_power'], 'type': 'bars'}], 'hours_to_show': 168, 'grid': True},
                sub_button={'main': [{'entity': r['ac_power'], 'show_state': True, 'show_icon': False}]}, rows='auto')
            for r in ROOMS if r.get('ac')]


def media_now():
    return media_card('media_player.shield', 'Living Room TV', icon='mdi:television', layout='tv', cover={'playing': 'above', 'paused': 'above'})


def people_tiles(columns=2):
    return bub('sub-buttons', modules=['origami_base', 'origami_tiles'], origami_tiles={'columns': columns}, sub_button={'main': [], 'bottom': [
        {'entity': 'person.alex_merenda', 'name': 'Alex'}, {'entity': 'person.eirill', 'name': 'Eirill'},
        {'entity': 'sensor.pixel_9_pro_xl_battery_level', 'name': 'Phone', 'icon': 'mdi:cellphone'},
        {'entity': 'sensor.pixel_watch_3_battery_level', 'name': 'Watch', 'icon': 'mdi:watch'},
        {'entity': 'sensor.sm_x230_battery_level', 'name': 'Kitchen tablet', 'icon': 'mdi:tablet'},
        {'entity': 'binary_sensor.anyone_home', 'name': 'Home', 'icon': 'mdi:home-account'}]}, grid_options={'columns': 'full', 'rows': 'auto'})


def map_card(rows=6):
    return {'type': 'map', 'entities': ['person.alex_merenda', 'person.eirill'], 'default_zoom': 12, 'theme_mode': 'auto',
            'grid_options': {'columns': 'full', 'rows': rows}}


CAMS = [r for r in ROOMS if r['cam']]


def cam(r, rows=None):
    c = {'type': 'picture-glance', 'title': r['name'], 'camera_image': f"camera.{r['key']}_fluent", 'camera_view': 'auto',
         'entities': [{'entity': f"switch.{r['key']}_privacy_mode", 'icon': 'mdi:cctv-off'},
                      {'entity': f"binary_sensor.{r['key']}_motion"}, {'entity': f"binary_sensor.{r['key']}_person"},
                      {'entity': f"binary_sensor.{r['key']}_animal"}],
         'grid_options': {'columns': 'full'}}
    return c


def pet_snapshot():
    return {'type': 'markdown', 'grid_options': {'columns': 'full'}, 'content':
            "{% set loc = states('input_text.event_image_location') %}{% set ts = states('input_text.event_image_timestamp') %}"
            "{% if loc not in ['', 'unknown', 'unavailable'] %}![Uni](/local/pets/{{ loc }}_{{ ts }}.jpg)\n\n"
            "**Uni** - {{ loc | replace('_', ' ') | title }}{% else %}No pet picture yet.{% endif %}"}


def server_card():
    return bub('button', button_type='name', entity='sensor.system_monitor_processor_use', name='Server', icon='mdi:server',
               modules=['origami_base', 'origami_graph'], origami_base={'frameless': True, 'padding': 'var(--ha-space-6)'},
               origami_graph={'entities': ['sensor.system_monitor_processor_use', 'sensor.system_monitor_memory_usage'],
                              'position': 'background', 'height': '100%', 'min': 0, 'legend': True},
               button_action={'tap_action': nav('#popup_server')},
               sub_button={'main': [{'entity': 'sensor.system_monitor_processor_use', 'name': 'CPU', 'show_name': True, 'show_icon': False, 'show_background': True},
                                    {'entity': 'sensor.system_monitor_memory_usage', 'name': 'RAM', 'show_name': True, 'show_icon': False, 'show_background': True}]})


def facts():
    return bub('sub-buttons', modules=['origami_base', 'origami_tiles'],
               origami_tiles={'layout': 'list', 'slim': True, 'dividers': True, 'sign': 'none'}, sub_button={'main': [], 'bottom': [
                   {'entity': 'sensor.subway_status', 'name': 'Subway', 'icon': 'mdi:subway-variant'},
                   {'entity': 'sensor.sun_next_setting', 'name': 'Sunset', 'icon': 'mdi:weather-sunset-down'},
                   {'entity': 'sensor.sun_next_rising', 'name': 'Sunrise', 'icon': 'mdi:weather-sunset-up'},
                   {'entity': 'sensor.backup_last_successful_automatic_backup', 'name': 'Last backup', 'icon': 'mdi:backup-restore'},
                   {'entity': 'sensor.uap_ac_lite_clients', 'name': 'WiFi clients', 'icon': 'mdi:wifi'},
                   {'entity': 'binary_sensor.anyone_home', 'name': 'Anyone home', 'icon': 'mdi:home-account'}]})


def big_buttons(items, size='120px', columns=2):
    return bub('sub-buttons', modules=['origami_base', 'origami_button'], origami_button={'columns': columns, 'labels': 'below', 'field_size': size},
               sub_button={'main': [], 'bottom': [dict(name=n, icon=i, show_name=True, tap_action=t, **({'entity': e} if e else {})) for n, i, t, e in items]},
               grid_options={'columns': 'full', 'rows': 'auto'})


def launcher_items():
    it = [('Lights', 'mdi:lightbulb-group', nav('#popup_lights'), None), ('Climate', 'mdi:thermostat', nav('#popup_climate'), None),
          ('Media', 'mdi:speaker', nav('#popup_media'), None), ('Cameras', 'mdi:cctv', nav('#popup_cams'), None),
          ('Subway', 'mdi:subway-variant', nav('#popup_train'), None), ('People', 'mdi:account-group', nav('#popup_people'), None),
          ('Server', 'mdi:server', nav('#popup_server'), None), ('Calendar', 'mdi:calendar', nav('#popup_calendar'), None)]
    return it + [(r['short'], r['icon'], nav(f"#popup_{r['key']}"), light(r)) for r in ROOMS]


def md(text, columns='full'):
    return {'type': 'markdown', 'content': text, 'grid_options': {'columns': columns}}


def rooms_section(tap=None, variant='default'):
    return section([D.rooms_header('Rooms'), D.climate_table()] + rooms_cards(tap, variant))


# --- Pop-ups shared by every sketch (lab/sketch-popups.yaml) ------------------------------------
def popup_section():
    rp = [D.room_popup(r, Z, f"#popup_{r['key']}", windows=False) for r in ROOMS]
    lights = popup('#popup_lights', 'Lights', [all_rooms(), hdr('Rooms'), rooms_list(),
                                               hdr('Brightness (read-only)'),
                                               bub('sub-buttons', modules=['origami_slider'], sub_button={'main': [], 'bottom': [
                                                   {'entity': light(r), 'name': r['short'], 'sub_button_type': 'slider', 'always_visible': True,
                                                    'read_only_slider': True} for r in ROOMS]})])
    cams = popup('#popup_cams', 'Cameras', [cam(r) for r in CAMS] + [pet_snapshot()])
    train = popup('#popup_train', 'Subway', [subway_status(), trains()])
    people = popup('#popup_people', 'People', [people_tiles(), map_card(5)])
    server = popup('#popup_server', 'Server', [server_card(), facts()])
    cal = popup('#popup_calendar', 'Calendar', [calendar(), hdr('Dinner'), dinner()])
    return section(rp + [lights, D.climate_popup(Z), D.media_popup(Z), cams, train, people, server, cal])


# --- Floor plan pictures (schematic, not to scale) ---------------------------------------------
PLAN = {'living_room': (2, 2, 56, 46), 'kitchen': (60, 2, 38, 30), 'bathroom': (60, 34, 38, 22),
        'bedroom': (2, 50, 56, 48), 'hallway': (60, 58, 38, 40)}


def plan_svg(fill='#F0EEEA', stroke='#BDBBB8', text='#4F4C49', labels=True):
    rects = ''.join(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="3" fill="{fill}" stroke="{stroke}" stroke-width="0.6"/>'
                    + (f'<text x="{x + 3}" y="{y + 7}" font-family="Montserrat, sans-serif" font-size="4.2" font-weight="700" fill="{text}">{BY_KEY[k]["name"]}</text>' if labels else '')
                    for k, (x, y, w, h) in PLAN.items())
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" width="1000" height="1000">{rects}</svg>'


def heat_svg(color):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10" width="100" height="100" preserveAspectRatio="none"><rect width="10" height="10" rx="1" fill="{color}" fill-opacity="0.45"/></svg>'


def write_pictures():
    if D.WWW is None:
        return
    d = pathlib.Path(D.WWW) / 'origami-sketches'
    d.mkdir(parents=True, exist_ok=True)
    (d / 'plan.svg').write_text(plan_svg())
    (d / 'plan-dark.svg').write_text(plan_svg('#2F2D2A', '#65635F', '#E5E3DD'))
    (d / 'plan-blank.svg').write_text(plan_svg(labels=False))
    for n, c in (('cool', '#587397'), ('ok', '#758671'), ('warm', '#B27C43'), ('hot', '#A75050')):
        (d / f'heat-{n}.svg').write_text(heat_svg(c))


def plan_elements(heat=False):
    el = []
    for k, (x, y, w, h) in PLAN.items():
        r = BY_KEY[k]
        cx, cy = x + w / 2, y + h / 2
        if heat and r['temp']:
            for name, cond in (('cool', {'below': 22}), ('ok', {'above': 21.99, 'below': 25}), ('warm', {'above': 24.99, 'below': 27}), ('hot', {'above': 26.99})):
                el.append({'type': 'conditional', 'conditions': [{'condition': 'numeric_state', 'entity': temp(r), **cond}],
                           'elements': [{'type': 'image', 'image': f'/local/origami-sketches/heat-{name}.svg', 'tap_action': nav(f'#popup_{k}'),
                                         'style': {'left': f'{cx}%', 'top': f'{cy}%', 'width': f'{w - 1}%', 'height': f'{h - 1}%'}}]})
        el.append({'type': 'state-icon', 'entity': light(r), 'icon': r['icon'], 'tap_action': room_toggle(r), 'hold_action': nav(f'#popup_{k}'),
                   'style': {'left': f'{cx}%', 'top': f'{cy}%', '--mdc-icon-size': '34px'}})
        if r['temp']:
            el.append({'type': 'state-label', 'entity': temp(r), 'tap_action': nav(f'#popup_{k}'),
                       'style': {'left': f'{cx}%', 'top': f'{cy + 9}%', 'font-weight': '700', 'font-size': '15px'}})
        if r['cam']:
            el.append({'type': 'state-icon', 'entity': f"binary_sensor.{k}_motion", 'tap_action': nav('#popup_cams'),
                       'style': {'left': f'{x + w - 6}%', 'top': f'{y + 6}%'}})
    return el


def plan(image='plan.svg', heat=False):
    return {'type': 'picture-elements', 'image': f'/local/origami-sketches/{image}', 'elements': plan_elements(heat),
            'grid_options': {'columns': 'full'}}


# --- Sketches --------------------------------------------------------------------------------
# A sketch returns a list of sections, or a dict with 'sections' and view options ('theme').
U = 'github.com/hazymorning/origami'
LZ = 'lazyadmin.nl/smart-home/home-assistant-dashboard-examples'


def onoff_sentence():
    return ("{% set on = ['living_room','kitchen','bathroom','bedroom','hallway'] | map('regex_replace','^','light.') | select('is_state','on') "
            "| map('state_attr','friendly_name') | list %}"
            "{% set tv = states('media_player.shield') %}"
            "{{ 'Lights are on in ' ~ on | join(', ') ~ '.' if on else 'All lights are off.' }} "
            "{{ 'The TV plays ' ~ (state_attr('media_player.shield','media_title') or 'something') ~ '.' if tv == 'playing' else '' }} "
            "{% for c, n in [('climate.151732605151026_climate','living room'), ('climate.151732607639365_climate','bedroom')] %}"
            "{% if state_attr(c, 'hvac_action') == 'cooling' %}The {{ n }} AC cools to {{ state_attr(c,'temperature') }}°. {% endif %}{% endfor %}"
            "Subway: {{ states('sensor.subway_status') }}. Outside {{ states('sensor.151732605151026_outdoor_temperature') }}°.")


# 1 Origami classic -------------------------------------------------------------------------------
@sketch('Origami classic', 'Origami home', 'The home view of Origami as its author uses it: greeting, weather, favorites, rooms, nav bar.', U + ' (README, Home view)')
def s_origami_home():
    return [section([greet(), weather_card('diorama'), hdr('Favorites'), favorites()]), rooms_section(), section([D.navbar()])]


@sketch('Origami classic', 'Rooms first', 'Rooms at the top, a small sky under them, favorites last: a screen that is mostly for control.', U + ' (rooms README)')
def s_rooms_first():
    return [rooms_section(), section([hdr('Outside'), weather_card('sky'), hdr('Favorites'), favorites()]), section([D.navbar()])]


@sketch('Origami classic', 'Tablet columns', 'Three sections side by side on a tablet (rooms, climate, media); pop-ups open in the middle.', U + ' (README, Arrange the view)')
def s_tablet():
    return [rooms_section(), section([hdr('Climate'), temps_graph()] + ac_cards()),
            section([hdr('Media'), media_now(), media_card('media_player.kitchen_display', 'Kitchen display')])]


# 2 Now ------------------------------------------------------------------------------------------
@sketch('Now', 'Only what is on', 'Shows only what is active: lit rooms, a cooling AC, playing media, a camera that sees motion. Else "All quiet".', 'szimnau.dk/en/blog/ha-context-aware-home-screen; vdbrink.github.io dashboard layout')
def s_only_on():
    cards = [greet()]
    for r in ROOMS:
        cards.append({'type': 'conditional', 'conditions': [{'condition': 'state', 'entity': light(r), 'state': 'on'}],
                      'card': spark(r) if r['temp'] else room_card(r, nav(f"#popup_{r['key']}"))})
    for r in ROOMS:
        if r.get('ac'):
            cards.append({'type': 'conditional', 'conditions': [{'condition': 'state', 'entity': r['ac'], 'state_not': 'off'}], 'card': ac_card(r, name=r['name'])})
    cards.append({'type': 'conditional', 'conditions': [{'condition': 'state', 'entity': 'media_player.shield', 'state': 'playing'}], 'card': media_now()})
    for r in CAMS:
        cards.append({'type': 'conditional', 'conditions': [{'condition': 'state', 'entity': f"binary_sensor.{r['key']}_motion", 'state': 'on'}], 'card': cam(r)})
    cards.append({'type': 'conditional', 'conditions': [{'condition': 'state', 'entity': light(r), 'state': 'off'} for r in ROOMS],
                  'card': md('## All quiet\nNo light, no media, no motion.')})
    return [section(cards)]


@sketch('Now', 'Time-of-day screen', 'The screen changes with the hour: morning = weather, subway, trains; day = rooms and favorites; evening = media, rooms, AC.', 'trmnl.com (scheduled views); iOS Smart Stack')
def s_daypart():
    morning = [{'condition': 'time', 'after': '05:00', 'before': '11:00'}]
    day = [{'condition': 'time', 'after': '11:00', 'before': '17:00'}]
    evening = [{'condition': 'time', 'after': '17:00', 'before': '23:59'}]

    def vis(cards, cond):
        return [{**c, 'visibility': cond} for c in cards]
    return [section([greet()] + vis([weather_card('sky'), subway_status(True), trains()], morning)
                    + vis([room_tiles(), favorites()], day) + vis([media_now(), room_tiles()] + ac_cards(), evening)
                    + [md('*The cards change at 05:00, 11:00 and 17:00.*')])]


@sketch('Now', 'Sentence home', 'The greeting, then one sentence that the template writes about the home (lights, TV, AC, subway), then the rooms.', 'github.com/matt8707/hass-config (sidebar sentence)')
def s_sentence():
    return [section([greet(size='large'), md('### ' + onoff_sentence()), room_tiles(columns=3)])]


# 3 Weather first ---------------------------------------------------------------------------------
@sketch('Weather first', 'Sky hero', 'The sky card fills the top half; the rest of the screen is a short room list.', 'github.com/hazymorning/origami_weather (Sky)')
def s_sky():
    return [section([weather_card('sky', height='420px'), rooms_list(slim=True)])]


@sketch('Weather first', 'Diorama with chips', 'The diorama landscape with the home summary as chips over it: average temperature, lights on, subway.', 'github.com/hazymorning/origami_weather (Diorama); Origami header chips')
def s_diorama_chips():
    chips = [{'name': 'Inside', 'icon': 'mdi:thermometer', 'origami_header': {'name': js(avg_temp_js())}, 'tap_action': nav('#popup_climate')},
             {'name': 'Lights', 'icon': 'mdi:lightbulb', 'origami_header': {'name': js(rooms_on_js())}, 'tap_action': nav('#popup_lights')},
             {'entity': 'sensor.subway_status', 'icon': 'mdi:subway-variant', 'show_state': True, 'tap_action': nav('#popup_train')}]
    return [section([greet(), weather_card('diorama'), hdr('Home', chips, style='chip'), room_tiles(scroll=True)])]


@sketch('Weather first', 'Sun ribbon', 'A day ribbon from sunrise to sunset with "now" on it, the next sunrise and sunset, the outside temperature, then the rooms.', 'Inference from the iOS weather sun widget')
def s_sun():
    ribbon = ("{% set r = as_timestamp(states('sensor.sun_next_rising')) %}{% set s = as_timestamp(states('sensor.sun_next_setting')) %}"
              "{% set n = now().timestamp() %}{% set day = s < r %}"
              "{% set p = ((n - (r - 86400)) / (s - (r - 86400)) * 20) | int if day else 0 %}"
              "### {{ 'Day' if day else 'Night' }}\n"
              "`{{ '=' * ([p, 20] | min) }}o{{ '-' * ([20 - p, 0] | max) }}`\n\n"
              "Sunrise **{{ as_timestamp(states('sensor.sun_next_rising')) | timestamp_custom('%H:%M') }}** · "
              "Sunset **{{ as_timestamp(states('sensor.sun_next_setting')) | timestamp_custom('%H:%M') }}** · "
              "Outside **{{ states('sensor.151732605151026_outdoor_temperature') }} °C**")
    return [section([greet(), md(ribbon), weather_card('diorama'), room_tiles()])]


# 4 Floor plan ------------------------------------------------------------------------------------
@sketch('Floor plan', 'Plan with icons', 'A schematic plan of the home (not to scale): tap a room icon to switch its lights, hold it for the room pop-up; temperature under each icon; motion at the corner.', 'partners.smartthings.com/map-view; Homey "Spacey Plan"; ' + LZ)
def s_plan():
    return [section([greet(), plan()]), section([hdr('Favorites'), favorites()])]


@sketch('Floor plan', 'Heat map', 'The same plan colored by room temperature (blue under 22°, green, amber, red from 27°).', 'City-builder data overlays; github.com/ElementZoom/Flux-UI-Home-Assistant-Dashboard')
def s_heat():
    return [section([hdr('Heat map', [{'name': 'Avg', 'icon': 'mdi:thermometer', 'origami_header': {'name': js(avg_temp_js())}}], style='chip'),
                     plan('plan-blank.svg', heat=True)]), section([D.climate_table(conditional=False)])]


@sketch('Floor plan', 'Cockpit split', 'Tablet: the plan on the right like a moving map; fixed "instrument tapes" on the left (temperatures, AC, power).', 'Garmin G1000 PFD / MFD (rotatepilot.com/guides/garmin-g1000-guide)')
def s_plan_tablet():
    return [section([hdr('Instruments')] + [spark(r) for r in TEMP_ROOMS] + ac_cards()), section([plan('plan-dark.svg')], 2)]


# 5 Bento -----------------------------------------------------------------------------------------
@sketch('Bento', 'Bento grid', 'A bento box of mixed-size tiles: clock, sky, subway, AC, TV, rooms.', 'Apple keynote bento grids; Bubble "Signature Square" modules')
def s_bento():
    return [section([clock('medium'), weather_card('sky', height='180px'), subway_status(), ac_card(BY_KEY['bedroom'], name='Bedroom'),
                     media_card('media_player.shield', 'TV', icon='mdi:television', layout='tv', compact=True), room_tiles(columns=3)], 2)]


@sketch('Bento', 'Bento with camera', 'The biggest tile is the living-room camera; the rest are small status tiles.', 'Apple Home (cameras first); Ring / Nest app home')
def s_bento_cam():
    return [section([cam(BY_KEY['living_room']), room_tiles(columns=3), favorites(scroll=False)], 2)]


@sketch('Bento', 'Small multiples', 'Equal tiles that are all small graphs (room temperatures, AC power, server): the home as numbers.', 'edwardtufte.com (sparklines, small multiples); github.com/aristocratos/btop')
def s_bento_spark():
    return [section([hdr('Rooms')] + [spark(r) for r in TEMP_ROOMS] + [hdr('Energy')] + power_bars() + [server_card()], 2)]


# 6 Ambient ---------------------------------------------------------------------------------------
@sketch('Ambient', 'Big clock', 'Wall-tablet calm: a large clock, the date, a thin sky and one scrolling row of rooms.', 'Nest Hub / Echo Show ambient mode')
def s_clock():
    return [section([clock('large'), greet(), weather_card('sky', height='160px'), room_tiles(scroll=True)])]


@sketch('Ambient', 'Watch face', 'An analog clock with "complications": room temperatures above, outside temperature below.', 'developer.apple.com/design/human-interface-guidelines/complications')
def s_watch():
    chips = [{'entity': temp(r), 'name': r['short'], 'icon': r['icon'], 'show_state': True} for r in TEMP_ROOMS]
    return [section([hdr('Inside', chips, style='chip'), clock('large', 'analog'),
                     hdr('Outside', [{'entity': BY_KEY['living_room']['ac_out'], 'icon': 'mdi:thermometer', 'show_state': True}], style='chip')])]


@sketch('Ambient', 'Photo frame', 'A photo frame: the latest picture of Uni fills the screen, the clock and the greeting under it.', 'WallPanel screensaver (community.home-assistant.io); Nest Hub Photo Frame')
def s_frame():
    return [section([pet_snapshot(), clock('medium'), greet()])]


# 7 Lists -----------------------------------------------------------------------------------------
@sketch('Lists', 'Grouped lists', 'Like the iOS Settings app: grouped lists for rooms, climate and the house.', 'Origami Tiles list; iOS Settings')
def s_lists():
    return [section([greet(), hdr('Rooms'), rooms_list(), hdr('Climate')] + ac_cards() + [hdr('Home'), facts()])]


@sketch('Lists', 'Slim fact sheet', 'One-line rows only: a dense, quiet sheet of facts for reading, not tapping.', 'thelightphone.com (Light Phone III); Origami slim list')
def s_slim():
    return [section([greet(), rooms_list(slim=True), facts()])]


# 8 Data ------------------------------------------------------------------------------------------
@sketch('Data', 'Climate table home', 'The climate table is the main screen: each room a row with light, AC, temperature and humidity; a graph under it.', U + ' (climate-table)')
def s_table():
    return [section([greet(), D.rooms_header('Rooms', table_toggle=False), D.climate_table(conditional=False), temps_graph()])]


@sketch('Data', 'Sparkline rows', 'Each room is one row with its last day drawn behind it and a light key at the end.', 'Tufte sparklines; Origami Graph (background)')
def s_sparks():
    return [section([greet()] + [spark(r) for r in TEMP_ROOMS] + [room_card(BY_KEY['hallway'], nav('#popup_hallway'))])]


@sketch('Data', 'Ops board', 'A control-room board: server load, backup, WiFi clients, device batteries, AC power.', 'Grafana / NOC boards; Origami server pop-up')
def s_ops():
    bat = [{'entity': f'sensor.{k}_battery', 'name': n} for k, n in (('living_room_t_1', 'Living sensor'), ('bedroom_t_1', 'Bed sensor'), ('kitchen_t_1', 'Kitchen sensor'),
                                                                     ('bathroom_t_1', 'Bath sensor'), ('living_room_hue_dial_1', 'Hue dial'), ('bedroom_hue_dim_1', 'Hue dimmer'))]
    return [section([server_card(), facts()]), section([hdr('Batteries'), bub('sub-buttons', modules=['origami_base', 'origami_tiles'],
                    origami_tiles={'layout': 'list', 'slim': True, 'dividers': True, 'sign': 'none'}, sub_button={'main': [], 'bottom': bat})] + power_bars())]


# 9 Media -----------------------------------------------------------------------------------------
@sketch('Media', 'Now playing hero', 'The TV cover fills the top with the play keys; the speakers as slim rows; rooms scroll under it.', 'Spotify Car Thing; Control4 "Active Media Bar"')
def s_media():
    return [section([media_now(), media_card('media_player.kitchen_display', 'Kitchen display', compact=True),
                     media_card('media_player.bathroom_speaker', 'Bathroom speaker', compact=True), room_tiles(scroll=True)])]


@sketch('Media', 'Infotainment split', 'Tablet: media on the left half, climate fixed on the right, like a car center screen.', 'rivian.com/stories/new-software-rivianos-2; Tesla center display')
def s_car():
    return [section([media_now(), media_card('media_player.living_room_tv_2', 'Bedroom TV', icon='mdi:television', layout='tv')]),
            section(ac_cards() + [temps_graph(6)])]


# 10 Climate --------------------------------------------------------------------------------------
@sketch('Climate', 'Climate cockpit', 'Two big AC controls, the outside temperature, every room with a comfort band, and the energy of the week.', 'Aviation primary flight display')
def s_climate():
    return [section([hdr('Air', [{'entity': BY_KEY['living_room']['ac_out'], 'icon': 'mdi:thermometer', 'show_state': True}], style='chip')] + ac_cards()
                    + [temps_graph(24, {'band': {'from': 21, 'to': 25, 'name': 'Comfort'}})] + power_bars())]


@sketch('Climate', 'Instrument gauges', 'A gauge for each room temperature and each AC power: read the home like instruments.', 'Car instrument clusters; HA gauge card')
def s_gauges():
    g = [{'type': 'gauge', 'entity': temp(r), 'name': r['short'], 'min': 15, 'max': 32, 'needle': True,
          'segments': [{'from': 15, 'color': '#587397'}, {'from': 21, 'color': '#758671'}, {'from': 25, 'color': '#B27C43'}, {'from': 28, 'color': '#A75050'}],
          'grid_options': {'columns': 6}} for r in TEMP_ROOMS]
    p = [{'type': 'gauge', 'entity': r['ac_power'], 'name': f"{r['short']} AC", 'min': 0, 'max': 1500, 'grid_options': {'columns': 6}} for r in ROOMS if r.get('ac')]
    return [section([greet()] + g + p)]


# 11 People ---------------------------------------------------------------------------------------
@sketch('People', 'Who is home', 'People first: who is home, phone, watch and kitchen tablet batteries, the map; rooms under it.', 'Life360 / Find My; github.com/hazymorning/origami/discussions/81')
def s_people():
    return [section([greet(), people_tiles(), map_card(5)]), section([room_tiles(columns=3)])]


@sketch('People', 'Map first', 'A full map is the main screen; the home status as chips at the top.', 'RTS minimap / strategy-game map; Find My')
def s_map():
    chips = [{'entity': 'binary_sensor.anyone_home', 'icon': 'mdi:home-account', 'show_state': True},
             {'name': 'Lights', 'icon': 'mdi:lightbulb', 'origami_header': {'name': js(rooms_on_js())}, 'tap_action': nav('#popup_lights')}]
    return [section([hdr('Home', chips, style='chip'), map_card(10)])]


# 12 Security -------------------------------------------------------------------------------------
@sketch('Security', 'Camera wall', 'A video wall of the three cameras with their privacy switches, then the detections of each camera.', 'NVR wall UIs; Apple Home camera strip')
def s_cams():
    return [section([cam(r) for r in CAMS], 2), section([hdr('Detections')] + [camera_states(r) for r in CAMS])]


@sketch('Security', 'Uni monitor', 'The cat is the home screen: the latest picture of Uni and the pet detections of each camera over the last day.', 'home-assistant-config dashboards/views/uni (Uni dashboard)')
def s_uni():
    return [section([hdr('Uni'), pet_snapshot()] + [bub('button', button_type='name', entity=f"binary_sensor.{r['key']}_animal", name=r['name'], icon='mdi:paw',
                                                         modules=['origami_base', 'origami_graph'],
                                                         origami_graph={'entities': [{'entity': f"binary_sensor.{r['key']}_animal", 'type': 'states'}]}, rows='auto') for r in CAMS])]


# 13 Agenda ---------------------------------------------------------------------------------------
@sketch('Agenda', 'Family hub', 'Calendar first: the week as a list, dinner from Mealie, the subway for the morning.', 'Skylight / DAKboard; community.home-assistant.io "HA Family Hub"')
def s_agenda():
    return [section([greet(), calendar('listWeek')]), section([hdr('Dinner'), dinner(), hdr('Subway'), subway_status()])]


@sketch('Agenda', 'Day timeline', 'Today as a timeline: sunrise, now, sunset, dusk, the next backup; the day of the calendar under it.', 'structured.app; sectograph.com')
def s_timeline():
    tl = ("{% set items = [(as_timestamp(states('sensor.sun_next_rising'), 0), 'Sunrise'), (as_timestamp(states('sensor.sun_next_setting'), 0), 'Sunset'),"
          " (as_timestamp(states('sensor.sun_next_dusk'), 0), 'Dusk'), (as_timestamp(states('sensor.backup_next_scheduled_automatic_backup'), 0), 'Backup'),"
          " (now().timestamp(), '**Now**')] | sort(attribute=0) %}"
          "{% for t, n in items if t %}| {{ t | timestamp_custom('%H:%M') }} | {{ n }} |\n{% endfor %}")
    return [section([greet(), md('| Time | |\n|---|---|\n' + tl), calendar('listDay')])]


# 14 Transit --------------------------------------------------------------------------------------
@sketch('Transit', 'Departure board', 'A station board: subway status big, then the next northbound trains, then the sky for the walk.', 'MTA countdown clocks; home-assistant-config Subway dashboard')
def s_board():
    return [section([subway_status(True), trains(), weather_card('sky', height='160px')])]


# 15 Text -----------------------------------------------------------------------------------------
@sketch('Text', 'Teletext page', 'A teletext page: page numbers as the menu (P101 Rooms, P102 Climate ...), plain text values.', 'community.home-assistant.io "Retro teletext-based CRT dashboard"')
def s_teletext():
    t = ("```\nP100  DEAN TELETEXT        {{ now().strftime('%a %d %b %H:%M') }}\n\n"
         "P101  ROOMS     {{ ['light.living_room','light.kitchen','light.bathroom','light.bedroom','light.hallway'] | select('is_state','on') | list | count }} OF 5 LIT\n"
         "P102  CLIMATE   LIV {{ states('sensor.living_room_t_1_temperature') }}C  BED {{ states('sensor.bedroom_t_1_temperature') }}C\n"
         "P103  OUTSIDE   {{ states('sensor.151732605151026_outdoor_temperature') }}C\n"
         "P104  SUBWAY    {{ states('sensor.subway_status') | upper }}\n"
         "P105  TV        {{ states('media_player.shield') | upper }}\n"
         "P106  SERVER    CPU {{ states('sensor.system_monitor_processor_use') }}%\n```")
    keys = [('P101 Rooms', 'mdi:numeric-1-box', nav('#popup_lights'), None), ('P102 Climate', 'mdi:numeric-2-box', nav('#popup_climate'), None),
            ('P104 Subway', 'mdi:numeric-4-box', nav('#popup_train'), None), ('P105 TV', 'mdi:numeric-5-box', nav('#popup_media'), None)]
    return [section([md(t), bub('sub-buttons', modules=['origami_base', 'origami_button'], origami_button={'chips': True, 'scroll': True},
                                sub_button={'main': [], 'bottom': [dict(name=n, icon=i, show_name=True, tap_action=a) for n, i, a, _ in keys]})])]


@sketch('Text', 'Morning paper', 'A front page: a big headline, a lead paragraph that the template writes, then the columns.', 'Newspaper front page; webpeak.org/blog/newspaper-graphic-design')
def s_paper():
    lead = ("# {{ 'Good morning' if now().hour < 12 else 'Good evening' if now().hour >= 18 else 'Good afternoon' }}\n"
            "**{{ now().strftime('%A %-d %B') }}** — " + onoff_sentence())
    return [section([md(lead), weather_card('diorama')], 2), section([hdr('Rooms'), rooms_list(slim=True)]), section([hdr('Subway'), subway_status(), trains()])]


@sketch('Text', 'Swiss type', 'Swiss typography: one huge number (the inside temperature), flush-left type, rooms as a typeset list.', 'en.wikipedia.org/wiki/International_Typographic_Style')
def s_swiss():
    # Origami Header with a very large value above the title: one huge number
    big = bub('separator', name='Inside, average', modules=['origami_base', 'origami_header'],
              origami_header={'value_position': 'above', 'value_size': '104px', 'weight': 'bold'},
              sub_button={'main': [{'show_icon': False, 'tap_action': nav('#popup_climate'), 'origami_header': {'name': js(avg_temp_js())}}]},
              grid_options={'columns': 'full'})
    return [section([big, rooms_list(slim=True), facts()])]


# 16 Big buttons ----------------------------------------------------------------------------------
@sketch('Big buttons', 'Guest mode', 'Six big buttons for a guest or a sitter: all lights, TV, ACs, the cat camera, the subway. No settings.', 'docs2.hubitat.com Easy Dashboard (one view per person); guest tablets')
def s_guest():
    return [section([md('## Welcome'), big_buttons([('All lights', 'mdi:lightbulb-group', ALL_TOGGLE, None),
                                                   ('TV', 'mdi:television', nav('#popup_media'), 'media_player.shield'),
                                                   ('Bedroom AC', 'mdi:air-conditioner', nav('#popup_climate'), BY_KEY['bedroom']['ac']),
                                                   ('Living AC', 'mdi:air-conditioner', nav('#popup_climate'), BY_KEY['living_room']['ac']),
                                                   ('Cat camera', 'mdi:cat', nav('#popup_cams'), None),
                                                   ('Subway', 'mdi:subway-variant', nav('#popup_train'), None)])])]


@sketch('Big buttons', 'One button', 'One huge "All off" button and one status line: the screen asks one question.', 'brilliant.tech (single-purpose wall panel)')
def s_one():
    return [section([md("## {{ ['light.living_room','light.kitchen','light.bathroom','light.bedroom','light.hallway'] | select('is_state','on') | list | count }} rooms on"),
                     big_buttons([('All off', 'mdi:power', ALL_OFF, None)], size='220px', columns=1)])]


@sketch('Big buttons', 'Four quadrants', 'Four big quadrants (Lights, Climate, Media, Cameras) and a fixed climate strip at the bottom.', 'Polestar 2 / Android Automotive (arstechnica.com review)')
def s_quads():
    return [section([big_buttons([('Lights', 'mdi:lightbulb-group', nav('#popup_lights'), None), ('Climate', 'mdi:thermostat', nav('#popup_climate'), None),
                                  ('Media', 'mdi:speaker', nav('#popup_media'), 'media_player.shield'), ('Cameras', 'mdi:cctv', nav('#popup_cams'), None)], size='140px')]
                    + ac_cards())]


# 17 Launcher -------------------------------------------------------------------------------------
@sketch('Launcher', 'App grid', 'Like a phone home screen: an icon for each area (Lights, Climate, Media, Cameras, Subway, People, Server, Calendar, each room); each opens a pop-up.', 'Bubble "Quick Launcher" module (Bubble-Card discussions #2519)')
def s_launcher():
    items = launcher_items()
    return [section([greet(), bub('sub-buttons', modules=['origami_base', 'origami_button'], origami_button={'columns': 4, 'labels': 'below', 'field_size': '64px'},
                                  sub_button={'main': [], 'bottom': [dict(name=n, icon=i, show_name=True, tap_action=t, **({'entity': e} if e else {})) for n, i, t, e in items]},
                                  grid_options={'columns': 'full', 'rows': 'auto'}), D.navbar()])]


@sketch('Launcher', 'Room deck', 'One tall card per room in a row that scrolls sideways; tap a card for the room.', 'Palm webOS cards; Control4 swipe between rooms')
def s_carousel():
    return [section([greet(), bub('sub-buttons', modules=['origami_base', 'origami_button'], origami_button={'scroll': True, 'labels': 'below', 'field_size': '150px'},
                                  sub_button={'main': [], 'bottom': [{'name': r['name'], 'icon': r['icon'], 'show_name': True, 'entity': light(r),
                                                                      'tap_action': nav(f"#popup_{r['key']}")} for r in ROOMS]},
                                  grid_options={'columns': 'full', 'rows': 'auto'}), favorites()])]


@sketch('Launcher', 'Dock only', 'An almost empty screen: the clock, the date and the dock. Everything lives in pop-ups.', 'github.com/Clooos/Home-Assistant-Mobile-First')
def s_dock():
    return [section([clock('large'), greet(), D.navbar()])]


# 18 Ask ------------------------------------------------------------------------------------------
@sketch('Ask', 'Ask the home', 'Conversation first: one big "Ask" field (Assist, text or voice), suggestion chips under it, and only the controls of the last answer.', 'josh.ai; Google Home "Ask Home"; Raycast command bar')
def s_ask():
    ask = {'type': 'button', 'name': 'Ask the home', 'icon': 'mdi:message-processing-outline', 'show_state': False,
           'tap_action': {'action': 'assist'}, 'grid_options': {'columns': 'full', 'rows': 3}}
    hints = bub('sub-buttons', modules=['origami_base', 'origami_button'], origami_button={'chips': True, 'scroll': True},
                sub_button={'main': [], 'bottom': [{'name': t, 'show_name': True, 'tap_action': {'action': 'assist'}} for t in
                                                   ('Turn off the lights', 'Is the bedroom AC on?', 'Next train', 'Where is Uni?')]})
    return [section([greet(size='large'), ask, hints, md('### ' + onoff_sentence())])]


# 19 Skins ----------------------------------------------------------------------------------------
@sketch('Skins', 'E-ink calm', 'Black on white, no shadows, no pictures: clock, facts, rooms, today. For an e-paper or a calm screen.', 'trmnl.com; github.com/sibbl/hass-lovelace-kindle-screensaver')
def s_ink():
    return {'theme': 'Origami Ink', 'sections': [section([clock('medium'), greet(), rooms_list(slim=True), facts(), calendar('listDay')])]}


@sketch('Skins', 'Phosphor terminal', 'Green phosphor on black, a status report in a monospace block, then slim rows.', 'github.com/Jamham3853/homeassistant-pipboy-theme; github.com/aristocratos/btop')
def s_phosphor():
    t = ("```\n{% for r in [('living_room','LIVING'),('kitchen','KITCHEN'),('bathroom','BATH'),('bedroom','BED')] %}"
         "{{ r[1].ljust(8) }} light={{ states('light.' ~ r[0]).ljust(3) }} temp={{ states('sensor.' ~ r[0] ~ '_t_1_temperature') }}C hum={{ states('sensor.' ~ r[0] ~ '_t_1_humidity') }}%\n{% endfor %}"
         "HALL     light={{ states('light.hallway') }}\n"
         "AC.LIV   {{ states('climate.151732605151026_climate') }} -> {{ state_attr('climate.151732605151026_climate','temperature') }}C\n"
         "AC.BED   {{ states('climate.151732607639365_climate') }} -> {{ state_attr('climate.151732607639365_climate','temperature') }}C\n"
         "TV       {{ states('media_player.shield') }}\nSUBWAY   {{ states('sensor.subway_status') }}\n"
         "CPU      {{ states('sensor.system_monitor_processor_use') }}%  RAM {{ states('sensor.system_monitor_memory_usage') }}%\n```")
    return {'theme': 'Origami Phosphor', 'sections': [section([md('### dean@home:~$ status'), md(t), rooms_list(slim=True)])]}


@sketch('Skins', 'Nothing bento', 'Black and white with one red accent: a bento of graphs and keys.', 'community.home-assistant.io "Nothing OS aesthetic card and theme"; nothing.community')
def s_nothing():
    return {'theme': 'Origami Nothing', 'sections': [section([clock('medium'), room_tiles(columns=3)] + [spark(r) for r in TEMP_ROOMS[:2]] + [server_card()], 2)]}


# 20 Odd shapes -----------------------------------------------------------------------------------
@sketch('Odd shapes', 'Status strip', 'One long strip of big chips that you can read across the room (for a bar-shaped screen).', 'vdbrink.github.io/homeassistant/homeassistant_dashboard_stretch_layout')
def s_strip():
    chips = [{'name': 'Time', 'icon': 'mdi:clock-outline', 'origami_header': {'name': js("new Date().toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'})")}},
             {'name': 'Inside', 'icon': 'mdi:thermometer', 'origami_header': {'name': js(avg_temp_js())}},
             {'entity': BY_KEY['living_room']['ac_out'], 'icon': 'mdi:weather-partly-cloudy', 'show_state': True},
             {'name': 'Lights', 'icon': 'mdi:lightbulb', 'origami_header': {'name': js(rooms_on_js())}, 'tap_action': nav('#popup_lights')},
             {'entity': 'sensor.subway_status', 'icon': 'mdi:subway-variant', 'show_state': True},
             {'entity': 'media_player.shield', 'icon': 'mdi:television', 'show_state': True}]
    strip = hdr('Dean', chips, style='chip')
    strip['origami_header'].update({'icon_size': 'var(--icon-size-l)', 'value_size': 'var(--ha-font-size-xl)', 'scroll': True})
    return [section([strip], 3)]


@sketch('Odd shapes', 'Square panel', 'A 3x3 grid of square keys for a small square wall panel (480x480): one function per key.', 'github.com/carmenvetere/basement-wall-panel-esp32')
def s_square():
    items = launcher_items()[:9]
    return [section([bub('sub-buttons', modules=['origami_base', 'origami_button'], origami_button={'columns': 3},
                         sub_button={'main': [], 'bottom': [dict(name=n, icon=i, show_name=True, content_layout='icon-top', tap_action=t, **({'entity': e} if e else {}))
                                                            for n, i, t, e in items]}, grid_options={'columns': 'full', 'rows': 'auto'})])]


@sketch('Odd shapes', 'StandBy landscape', 'A phone on its side at night: a big analog clock on one side, one room control on the other.', 'iOS StandBy (pcmag.com StandBy guide)')
def s_standby():
    r = BY_KEY['bedroom']
    return [section([clock('large', 'analog')]), section(lights_block(r) + [ac_card(r, name='Bedroom AC')])]


# --- weather helper (height for the sky) -------------------------------------------------------
def weather_card(kind, height=None):
    c = D.weather(kind)
    if height:
        c['card_height'] = height
    return c


# --- Views -------------------------------------------------------------------------------------
def views(out):
    global Z
    Z = D.Codes('Z', 'Sketch pop-ups')
    write_pictures()
    out = pathlib.Path(out)
    (out / 'lab').mkdir(parents=True, exist_ok=True)

    def dump(obj):
        t = yaml.dump(obj, Dumper=D.NoAlias, sort_keys=False, allow_unicode=True, width=160)
        return re.sub(r'Z[0-9]+ · ', '', t)

    (out / 'lab' / 'sketch-popups.yaml').write_text('# WO-0587: pop-ups of every sketch. Generated.\n' + dump(popup_section()))
    vs, rows, keys = [], [], []
    for n, s in enumerate(SK, 1):
        num = f'{n:02d}'
        res = s['build']()
        theme = res.get('theme', 'Origami Light') if isinstance(res, dict) else 'Origami Light'
        secs = res['sections'] if isinstance(res, dict) else res
        head = section([label(f'#{num}', f"{s['family']} · {s['title']}", s['idea'])])
        (out / 'lab' / f's{num}.yaml').write_text(f"# WO-0587 sketch {num}: {s['family']} - {s['title']}. Generated.\n" + dump([head] + secs + [pops()]))
        vs.append({'title': f"{num} {s['title']}", 'path': f's{num}', 'subview': True, 'back_path': '/origami-lab/sketches',
                   'type': 'sections', 'max_columns': 3, 'theme': theme, 'sections': f'INCLUDE:lab/s{num}.yaml'})
        rows.append(f"| **{num}** | {s['family']} | {s['title']} | {s['idea']} | {s['source']} |")
        keys.append({'name': f"{num} · {s['title']}", 'icon': 'mdi:view-dashboard-outline', 'tap_action': nav(f'/origami-lab/s{num}'),
                     'origami_tiles': {'state': s['family'], 'sign': 'open'}})
    D.CODES[:] = [c for c in D.CODES if not c[0].startswith('Z')]
    fams = len(FAM)
    index = [section([label('Sketches', f'{len(SK)} layouts in {fams} families', 'tap a number to open the sketch; back arrow returns here'),
                      bub('sub-buttons', modules=['origami_base', 'origami_tiles'], origami_tiles={'layout': 'list'},
                          sub_button={'main': [], 'bottom': keys}, grid_options={'columns': 'full', 'rows': 'auto'})], 2),
             section([md('| # | Family | Sketch | Idea | Source |\n|---|---|---|---|---|\n' + '\n'.join(rows))], 2)]
    (out / 'lab' / 'sketches.yaml').write_text('# WO-0587: the Sketches tab. Generated.\n' + dump(index))
    tab = {'title': 'Sketches', 'path': 'sketches', 'type': 'sections', 'max_columns': 2, 'theme': 'Origami Light', 'sections': 'INCLUDE:lab/sketches.yaml'}
    return [tab] + vs
