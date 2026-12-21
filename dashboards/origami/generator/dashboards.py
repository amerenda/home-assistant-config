"""WO-0586 generator, part 2: dashboards A, B, C - Dean and the Origami Lab sampler.

Usage: generate.py calls main(<dashboards dir>).
Each sample has a code: a letter for the dashboard or the Lab tab, and a number.
The Light tab and the Dark tab of a page show the same samples with the same codes.
"""
import os, pathlib, re, sys, yaml
from common import *  # noqa: F401,F403

UP = pathlib.Path(os.environ['ORIGAMI_SRC']) / 'dashboard'
OUT = None  # set by main()
WWW = None  # /config/www, set by generate.py (sketch pictures)
THEMES = [('light', 'Origami Light', 'mdi:white-balance-sunny', 'Light'), ('dark', 'Origami Dark', 'mdi:weather-night', 'Dark')]
CODES = []  # (code, title, where) for the index tab and the PR text


REG = {}


class _Codes:
    def __init__(self, letter, where):
        self.letter, self.n, self.where, self.seen = letter, 0, where, {}

    def __call__(self, title):
        if title in self.seen:
            return self.seen[title]
        self.n += 1
        c = f'{self.letter}{self.n}'
        self.seen[title] = c
        CODES.append((c, title, self.where))
        return c


def Codes(letter, where):
    """One code counter for each letter: the same title gets the same code everywhere."""
    if letter not in REG:
        REG[letter] = _Codes(letter, where)
    return REG[letter]


class NoAlias(yaml.SafeDumper):
    def ignore_aliases(self, data):
        return True


def upstream(path, subs):
    text = (UP / path).read_text()
    for a, b in subs:
        text = re.sub(re.escape(a) + r'(?![a-z0-9_])', b, text)
    return yaml.safe_load(text)


def weather(kind):
    subs = [('weather.home', WEATHER), ('sensor.living_room_temperature', temp(BY_KEY['living_room'])),
            ('sensor.office_temperature', temp(BY_KEY['bedroom'])), ('sensor.bathroom_temperature', temp(BY_KEY['bathroom']))]
    c = upstream(f'weather/{kind}.yaml', subs)
    if kind == 'house':  # the room names of the house
        t = yaml.safe_dump(c, sort_keys=False)
        t = t.replace("text: Office", "text: Bed").replace("text: 'Office'", "text: Bed")
        c = yaml.safe_load(t)
    return c


NOTIFY_CSS = yaml.safe_load((UP / 'greeting/card.yaml').read_text())['cards'][1]['css']


def greeting(code):
    """Origami greeting (greeting/card.yaml): the greeting, the time window above it, and the notifications."""
    g = bub('separator', name=js("(h => h < 5 ? 'Still awake?' : h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : h < 22 ? 'Good evening' : 'Good night')(new Date().getHours())"),
            modules=['origami_base', 'origami_header'],
            origami_header={'value_position': 'above', 'value_size': 'var(--ha-font-size-s)', 'value_max_width': '140px'},
            sub_button={'main': [{'entity': 'sensor.sl_current_window', 'show_icon': False, 'tap_action': NONE,
                                  'origami_header': {'name': js(f"'{code} · ' + {CUR_WINDOW_JS} + ' window'")}}]})
    ents = []
    for r in ROOMS:
        if r['cam']:
            ents += [{'entity': f"binary_sensor.{r['key']}_animal", 'name': f"Pet · {r['name']}"},
                     {'entity': f"binary_sensor.{r['key']}_person", 'name': f"Person · {r['name']}"}]
    n = {'type': 'custom:origami-notifications', 'weather': WEATHER, 'hide_when_empty': False, 'rotate': 3,
         'entities': ents, 'css': NOTIFY_CSS}
    return {'type': 'grid', 'square': False, 'columns': 2, 'cards': [g, n], 'grid_options': {'columns': 'full'}}


def rooms_header(name, table_toggle=True):
    vals = [{'name': 'Temperature', 'icon': 'mdi:thermometer', 'origami_header': {'name': js(avg_temp_js())}},
            {'name': 'Lights', 'icon': 'mdi:lightbulb-outline', 'origami_header': {
                'name': js(rooms_on_js()), 'icon': js(f"({rooms_on_js()}) > 0 ? 'mdi:lightbulb-on' : ''"),
                'color': js(f"({rooms_on_js()}) > 0 ? 'var(--state-light-active-color)' : 'var(--secondary-text-color)'"),
                'background': js(f"({rooms_on_js()}) > 0 ? 'var(--tint)' : ''")}}]
    for v in vals:
        v['tap_action'] = {'action': 'perform-action', 'perform_action': 'input_boolean.toggle',
                           'target': {'entity_id': 'input_boolean.origami_climate_table'}} if table_toggle else NONE
    if table_toggle:
        vals.append({'name': 'Climate table', 'entity': 'input_boolean.origami_climate_table', 'icon': 'mdi:chevron-down',
                     'show_background': False, 'origami_header': {'icon': {'on': 'mdi:chevron-up'}}, 'tap_action': {'action': 'toggle'}})
    c = header(name, vals)
    c['origami_header'] = {'weight': 'medium', 'value_style': 'chip', 'icon_size': 'var(--icon-size-l)'}
    return c


def climate_table(conditional=True):
    """Origami climate table (climate-table/card.yaml) with the Table module."""
    rows = []
    for r in ROOMS:
        cells = [{'entity': temp(r) if r['temp'] else light(r), 'name': r['short'], 'show_name': True, 'css_class': 'room',
                  'icon': 'mdi:circle', 'origami_table': {'color': js(TEMP_COLOR) if r['temp'] else 'transparent'}}]
        cells.append({'entity': light(r), 'css_class': 'light', 'icon': 'mdi:lightbulb-outline', 'tap_action': room_toggle(r),
                      'origami_table': {'icon': {'on': 'mdi:lightbulb-on'}}})
        if r.get('ac'):
            cells.append({'entity': r['ac'], 'css_class': 'ac', 'icon': 'mdi:air-conditioner', 'show_state': True,
                          'origami_table': {'text': js("attr.temperature != null ? num(attr.temperature, 1) + '°' : '–'")}})
        if r['temp']:
            cells += [{'entity': temp(r), 'css_class': 'temperature'}, {'entity': hum(r), 'css_class': 'humidity'}]
        rows.append({'name': r['short'], 'group': cells})
    c = bub('sub-buttons', modules=['origami_base', 'origami_table'],
            origami_table={'columns': [
                {'name': 'room', 'width': '1fr', 'align': 'start'},
                {'name': 'light'},
                {'name': 'ac', 'icon': 'mdi:snowflake'},
                {'name': 'temperature', 'icon': 'mdi:thermometer', 'text_template': js("num(state, 1) + '°'")},
                {'name': 'humidity', 'icon': 'mdi:water-percent', 'text_template': js("num(state, 0, '%')")}]},
            sub_button={'bottom_layout': 'rows', 'main': [], 'bottom': rows}, grid_options={'columns': 'full', 'rows': 'auto'})
    if conditional:
        return {'type': 'conditional', 'conditions': [{'condition': 'state', 'entity': 'input_boolean.origami_climate_table', 'state': 'on'}],
                'card': c, 'grid_options': {'columns': 'full'}}
    return c


def all_rooms_card(code=None):
    """All rooms: the name, a count of the rooms that are on, and the power key (script.sl_toggle_all)."""
    return bub('button', button_type='name', name=(f'{code} · ' if code else '') + 'All rooms',
               icon='mdi:home-lightbulb-outline', modules=['origami_base'], button_action={'tap_action': ALL_TOGGLE},
               sub_button={'main': [
                   {'show_icon': False, 'show_background': False, 'tap_action': NONE,
                    'origami_base': {'name': js(f"(n => n ? n + ' of 5 on' : 'All off')({rooms_on_js()})")}},
                   {'icon': 'mdi:power', 'show_background': True, 'tap_action': ALL_TOGGLE,
                    'origami_base': {'on': js(f"({rooms_on_js()}) > 0")}}]},
               rows=1.375)


def lights_header(code, tap=None):
    v = {'icon': 'mdi:chevron-right', 'show_name': True, 'content_layout': 'icon-right', 'show_background': False,
         'origami_header': {'name': js(f"(n => n ? n + ' of 5 on' : 'All off')({rooms_on_js()})")}, 'tap_action': tap or NONE}
    return header(f'{code} · Lights', [v])


def pet_card(code):
    return {'type': 'vertical-stack', 'grid_options': {'columns': 'full'}, 'cards': [
        header(f'{code} · Latest pet detection'),
        {'type': 'conditional', 'conditions': [{'entity': 'input_text.event_image_location', 'state_not': ''},
                                               {'entity': 'input_text.event_image_location', 'state_not': 'unknown'}],
         'card': {'type': 'markdown', 'content': "{% set loc = states('input_text.event_image_location') %}"
                  "{% set ts = states('input_text.event_image_timestamp') %}![Pet](/local/pets/{{ loc }}_{{ ts }}.jpg)"}}]}


# --- Room content (pop-up or subview) ---------------------------------------
def room_blocks(r, C, color_screen=False, header_tap=None, minis=True, windows=True):
    cards = []
    lb = lights_block(r, mini_scenes='scenes' if minis else None, header_tap=header_tap, groups_key=minis)
    lb[0]['name'] = f"{C('Room lights header')} · Lights"
    cards.append({'type': 'vertical-stack', 'cards': lb})
    if windows:
        cards.append({'type': 'vertical-stack', 'cards': [header(f"{C('Room time-window keys')} · Time of day"), window_buttons(r)]})
    if len(r['groups']) > 1:
        cards.append({'type': 'vertical-stack', 'cards': [header(f"{C('Room light groups')} · Groups"), groups_list(r)]})
    if color_screen:
        cards.append({'type': 'vertical-stack', 'cards': [header(f"{C('Hue-like color screen')} · Colors")] + hue_cards(r)})
    if r['temp'] or r.get('ac'):
        st = []
        if r['temp']:
            h = climate_header(r)
            h['name'] = f"{C('Room climate header')} · Climate"
            st += [h, temp_graph(r)]
        if r.get('ac'):
            st.append(ac_card(r))
        cards.append({'type': 'vertical-stack', 'cards': st})
    media = []
    if r.get('cast'):
        media.append(media_card(r['cast'], f"{r['short']} TV", icon='mdi:television', layout='tv'))
    if r.get('speaker'):
        media.append(media_card(r['speaker'], r['speaker'].split('.')[1].replace('_', ' ').capitalize(), icon='mdi:speaker'))
    if media:
        cards.append({'type': 'vertical-stack', 'cards': [header(f"{C('Room media')} · Media")] + media})
    if r['cam']:
        cards.append({'type': 'vertical-stack', 'cards': [header(f"{C('Room camera')} · Camera"), camera_row(r), camera_states(r)]})
    off = everything_off(r)
    off['sub_button']['bottom'][0]['name'] = f"{C('Lights off key')} · Lights off"
    cards.append(off)
    return cards


def room_popup(r, C, hash_, color_screen=False, windows=True):
    vals = []
    if r['temp']:
        vals = [{'entity': temp(r), 'icon': 'mdi:thermometer', 'show_state': True, 'show_background': False},
                {'entity': hum(r), 'icon': 'mdi:water-percent', 'show_state': True, 'show_background': False}]
    mini = {'scenes': scenes_mini(r)}
    if len(r['groups']) > 1:
        mini[f"groups_{r['key']}"] = groups_mini(r)
    p = popup(hash_, f"{C('Room pop-up')} · {r['name']}", room_blocks(r, C, color_screen, header_tap=nav('#popup_lights'), windows=windows),
              values=vals, mini=mini)
    p['origami_popup']['value_style'] = 'text'
    return p


def lights_popup(C, hash_='#popup_lights'):
    """Lights pop-up (lights/README.md) on the SL scripts: all rooms, the windows, a row for each room."""
    rows = []
    for r in ROOMS:
        rows.append({'entity': light(r), 'name': r['name'], 'icon': r['icon'], 'tap_action': room_toggle(r),
                     'origami_tiles': {'sign': 'switch', 'on': js("state === 'on'")}})
    rooms_list = bub('sub-buttons', modules=['origami_base', 'origami_tiles'], origami_tiles={'layout': 'list', 'pending': True},
                     sub_button={'main': [], 'bottom': rows})
    bright = bub('sub-buttons', modules=['origami_slider'], sub_button={'main': [], 'bottom': [
        {'entity': light(r), 'name': r['short'], 'sub_button_type': 'slider', 'always_visible': True, 'read_only_slider': True}
        for r in ROOMS]})
    cards = [all_rooms_card(), header(f"{C('Lights pop-up: windows')} · Time of day"), window_buttons(labels='below'),
             header(f"{C('Lights pop-up: rooms')} · Rooms"), rooms_list,
             header(f"{C('Lights pop-up: brightness')} · Brightness (read-only)"), bright]
    return popup(hash_, f"{C('Lights pop-up')} · Lights", cards,
                 values=[{'entity': 'sensor.sl_current_window', 'icon': 'mdi:clock-outline', 'show_background': False,
                          'origami_popup': {'name': js(CUR_WINDOW_JS)}}])


def climate_popup(C, hash_='#popup_climate'):
    g = bub('button', button_type='name', show_icon=False, show_name=False, modules=['origami_base', 'origami_graph'],
            origami_base={'frameless': True},
            origami_graph={'fill': 'none', 'values': True, 'tabs': [
                {'name': 'Temperature', 'icon': 'mdi:thermometer', 'entities': [{'entity': temp(r), 'name': r['short']} for r in TEMP_ROOMS]},
                {'name': 'Humidity', 'icon': 'mdi:water-percent', 'entities': [{'entity': hum(r), 'name': r['short']} for r in TEMP_ROOMS],
                 'band': {'from': 40, 'to': 60}},
                {'name': 'AC', 'icon': 'mdi:air-conditioner', 'entities': [
                    {'entity': [r['ac'] for r in ROOMS if r.get('ac')], 'name': 'Cooling', 'state': 'cooling', 'type': 'bars'},
                    {'entity': BY_KEY['living_room']['ac_out'], 'name': 'Outside'}]}]})
    cards = [header(f"{C('Climate pop-up: history')} · Last day"), g,
             header(f"{C('Climate pop-up: AC')} · Air conditioners")] + [ac_card(r, name=r['name']) for r in ROOMS if r.get('ac')] + [
             header(f"{C('Climate pop-up: table')} · Rooms"), climate_table(conditional=False)]
    return popup(hash_, f"{C('Climate pop-up')} · Climate", cards,
                 values=[{'name': 'Average', 'icon': 'mdi:thermometer', 'show_background': False, 'origami_popup': {'name': js(avg_temp_js())}}])


def media_popup(C, hash_='#popup_media'):
    cards = [header(f"{C('Media pop-up: TVs')} · TVs"),
             media_card('media_player.shield', 'Living Room TV', icon='mdi:television', layout='tv'),
             media_card('media_player.living_room_tv_2', 'Bedroom TV', icon='mdi:television', layout='tv'),
             header(f"{C('Media pop-up: speakers')} · Speakers")] + [
             media_card(e, n) for e, n in (('media_player.kitchen_display', 'Kitchen display'),
                                          ('media_player.bedroom_display', 'Bedroom display'),
                                          ('media_player.bathroom_speaker', 'Bathroom speaker'))] + [
             header(f"{C('Media pop-up: volume rows')} · Volume"),
             bub('sub-buttons', modules=['origami_slider'], sub_button={'main': [], 'bottom': [
                 {'entity': e, 'name': n, 'sub_button_type': 'slider', 'always_visible': True}
                 for e, n in (('media_player.kitchen_display', 'Kitchen'), ('media_player.bedroom_display', 'Bedroom'),
                              ('media_player.bathroom_speaker', 'Bathroom'))]})]
    return popup(hash_, f"{C('Media pop-up')} · Media", cards)


NAV_STYLES = yaml.safe_load((UP / 'navigation-bar/card.yaml').read_text())['styles']


def navbar(other_tab=None):
    """Navbar Card with the Origami styles (navigation-bar/card.yaml); routes for Dean."""
    sp = ', '.join(f"'{s}'" for s in SPEAKERS)
    routes = [
        {'label': 'Lights', 'icon': 'mdi:lightbulb', 'icon_selected': 'mdi:lightbulb-on', 'selected_color': 'var(--state-light-active-color)',
         'selected': f"[[[ return [{', '.join(repr(light(r)) for r in ROOMS)}].some((id) => states[id]?.state === 'on'); ]]]",
         'badge': {'show': f"[[[ return [{', '.join(repr(light(r)) for r in ROOMS)}].some((id) => states[id]?.state === 'on'); ]]]",
                   'count': f"[[[ return [{', '.join(repr(light(r)) for r in ROOMS)}].filter((id) => states[id]?.state === 'on').length; ]]]"},
         'tap_action': nav('#popup_lights')},
        {'label': 'Climate', 'icon': 'mdi:snowflake', 'selected_color': 'var(--state-climate-cool-color)',
         'selected': "[[[ return ['climate.151732605151026_climate', 'climate.151732607639365_climate'].some((id) => states[id]?.attributes?.hvac_action === 'cooling'); ]]]",
         'tap_action': nav('#popup_climate')},
        {'label': 'Media', 'icon': 'mdi:speaker', 'icon_selected': 'mdi:speaker-play', 'selected_color': 'var(--state-media_player-active-color)',
         'selected': f"[[[ return [{sp}, 'media_player.shield', 'media_player.living_room_tv_2'].some((id) => states[id]?.state === 'playing'); ]]]",
         'tap_action': nav('#popup_media')},
    ]
    if other_tab:
        routes.append({'label': other_tab[1], 'icon': other_tab[2], 'tap_action': nav(other_tab[0])})
    return {'type': 'custom:navbar-card', 'routes': routes,
            'media_player': {'album_cover_background': True, 'desktop_position': 'bottom-center', 'players': [
                {'entity': f"[[[ const s = [{sp}]; return s.find((id) => states[id]?.state === 'playing') ?? s.find((id) => states[id]?.state === 'paused') ?? s[0]; ]]]",
                 'show': f"[[[ return [{sp}].some((id) => ['playing', 'paused'].includes(states[id]?.state) && states[id]?.attributes?.media_title); ]]]",
                 'tap_action': nav('#popup_media')}]},
            'desktop': {'min_width': 700, 'mode': 'docked', 'position': 'bottom', 'show_labels': 'popup_only', 'show_popup_label_backgrounds': True},
            'mobile': {'mode': 'floating', 'show_labels': 'popup_only'}, 'haptic': {'tap_action': True, 'url': False},
            'layout': {'auto_padding': {'enabled': True, 'media_player_px': 96, 'mobile_px': 100}, 'reflect_child_state': True},
            'styles': NAV_STYLES}


# --- A, B, C - Dean -----------------------------------------------------------
def dean_home(letter, mode, room_tap, base, color_screen=False):
    C = Codes(letter, f'{letter} - Dean')
    first = [greeting(C('Greeting and notifications')),
             {'type': 'vertical-stack', 'grid_options': {'columns': 'full'}, 'cards': [header(f"{C('Weather (diorama)')} · Weather"), weather('diorama')]}]
    lights = [lights_header(C('Lights header'), tap=nav('#popup_lights')), all_rooms_card(C('All rooms key')),
              header(f"{C('Home time-window keys')} · Time of day"), window_buttons()]
    # The climate table opens under the rooms header (chevron, temperature or lights chip)
    rooms = [rooms_header(f"{C('Rooms header')} · Rooms"), climate_table()]
    rc = C('Room card')
    for r in ROOMS:
        card = room_card(r, room_tap(r))
        card['name'] = f'{rc} · {r["name"]}' if r is ROOMS[0] else r['name']
        rooms.append(card)
    other = [t for t in THEMES if t[0] != mode][0]
    secs = [section(first + lights), section(rooms + [pet_card(C('Latest pet detection'))])]
    pops = [navbar(other_tab=(f'{base}/{other[0]}', other[3], other[2]))]
    if letter != 'B':
        for r in ROOMS:
            pops.append(room_popup(r, C, f"#popup_{r['key']}", color_screen=color_screen))
    pops += [lights_popup(C), climate_popup(C), media_popup(C)]
    secs.append(section(pops))
    return secs, C


def write_dashboard(name, title, views, hide_codes=None):
    """hide_codes: a code letter whose labels do not show ("C3 · Lights" shows as "Lights")."""
    OUT.mkdir(parents=True, exist_ok=True)
    head = (f'# WO-0586: {title}. Origami (github.com/hazymorning/origami V3.1) on Bubble Card.\n'
            '# Generated at HA start and after each git-sync by dashboards/origami/generator (git). Do not edit.\n'
            '# Each light control calls an SL script (skill home-assistant: one light path).\n')
    text = yaml.dump({'title': title, 'views': views}, Dumper=NoAlias, sort_keys=False, allow_unicode=True, width=160)
    text = re.sub(r"'?INCLUDE:([a-z/_.]+)'?", r'!include \1', text)
    if hide_codes:
        text = re.sub(hide_codes + r'[0-9]+ · ', '', text)
    (OUT / f'{name}.yaml').write_text(head + text)


def dean(letter):
    base = f'/origami-{letter.lower()}'
    views = []
    subviews = []
    for mode, theme, icon, label_ in THEMES:
        if letter == 'B':
            tap = lambda r, m=mode: nav(f"{base}/{r['key'].replace('_', '-')}-{m}")
        else:
            tap = lambda r: nav(f"#popup_{r['key']}")
        secs, C = dean_home(letter, mode, tap, base, color_screen=(letter == 'C'))
        views.append({'title': label_, 'path': mode, 'icon': icon, 'type': 'sections', 'max_columns': 3, 'theme': theme,
                      'sections': secs})
        if letter == 'B':
            for r in ROOMS:
                # A room page has no pop-up, so no mini pop-ups: no palette key, and the groups show as a list.
                cards = room_blocks(r, C, header_tap=nav(f'{base}/{mode}#popup_lights'), minis=False)
                secs2 = [section([header(f"{C('Room page')} · {r['name']}", size='large')])] + [section([c]) for c in cards]
                subviews.append({'title': f"{r['name']} ({label_})", 'path': f"{r['key'].replace('_', '-')}-{mode}", 'icon': r['icon'],
                                 'subview': True, 'back_path': f'{base}/{mode}', 'type': 'sections', 'max_columns': 3,
                                 'theme': theme, 'sections': secs2})
    # C is the live candidate (Alex, 2026-12-21): its cards show no codes
    write_dashboard(f'origami_{letter.lower()}', f'{letter} - Dean', views + subviews, hide_codes='C' if letter == 'C' else None)
    if letter == 'C':
        CODES[:] = [c for c in CODES if not c[0].startswith('C')]


# --- Origami Lab ----------------------------------------------------------------
def lab_tabs():
    tabs = []

    def tab(letter, title, icon, build):
        C = Codes(letter, f'Lab {letter} {title}')
        tabs.append((letter, title, icon, build(C)))

    # D: room cards
    def rooms_tab(C):
        S = []
        c = C('Room card: vertical tile (Origami)')
        S.append(section([label(c, 'Room card: vertical tile', 'tap: pop-up · hold: lights on/off')] +
                         [room_card(r, nav(f"#d_{r['key']}")) for r in ROOMS], 2))
        c = C('Room card: camera mark')
        S.append(section([label(c, 'Room card with the camera mark', 'a camera icon while the camera watches')] +
                         [room_card(r, nav(f"#d_{r['key']}"), variant='camera') for r in ROOMS if r['cam']]))
        c = C('Room rows: compact pill switch')
        rows = []
        for r in ROOMS:
            rows.append(bub('button', button_type='name', entity=light(r), name=r['name'], icon=r['icon'], modules=['origami_base'],
                            origami_base={'compact': True, 'toggle': True, 'tile': True},
                            button_action={'tap_action': nav(f"#d_{r['key']}")},
                            sub_button={'main': [{'entity': light(r), 'icon': 'mdi:circle', 'show_background': True, 'tap_action': room_toggle(r)}]},
                            rows=1))
        S.append(section([label(c, 'Room rows, compact, pill switch', 'pill: lights on/off')] + rows))
        c = C('Room rows: joined list')
        rows = []
        for i, r in enumerate(ROOMS):
            j = 'first' if i == 0 else 'last' if i == len(ROOMS) - 1 else 'middle'
            rows.append(bub('button', button_type='name', entity=light(r), name=r['name'], icon=r['icon'], modules=['origami_base'],
                            origami_base={'compact': True, 'toggle': True, 'join': j},
                            button_action={'tap_action': nav(f"#d_{r['key']}")},
                            sub_button={'main': [{'entity': light(r), 'icon': 'mdi:circle', 'show_background': True, 'tap_action': room_toggle(r)}]},
                            rows=1))
        S.append(section([label(c, 'Room rows joined on one card')] + [{'type': 'vertical-stack', 'cards': rows}]))
        c = C('Rooms: Tiles list')
        S.append(section([label(c, 'Rooms as a settings list', 'switch: lights on/off'),
                          bub('sub-buttons', modules=['origami_base', 'origami_tiles'], origami_tiles={'layout': 'list', 'pending': True},
                              sub_button={'main': [], 'bottom': [
                                  {'entity': light(r), 'name': r['name'], 'icon': r['icon'], 'tap_action': room_toggle(r),
                                   'origami_tiles': {'sign': 'switch', 'on': js("state === 'on'"),
                                                     'state': js(f"num(states('{temp(r)}'), 1) + '° · ' + num(states('{hum(r)}'), 0, '%')") if r['temp'] else None}}
                                  for r in ROOMS]})]))
        c = C('Rooms: Tiles grid')
        S.append(section([label(c, 'Rooms as a grid of tiles', 'tap: pop-up'),
                          bub('sub-buttons', modules=['origami_base', 'origami_tiles'], origami_tiles={'columns': 2},
                              sub_button={'main': [], 'bottom': [
                                  {'entity': light(r), 'name': r['name'], 'icon': r['icon'], 'tap_action': nav(f"#d_{r['key']}"),
                                   'origami_tiles': {'state': js(f"num(states('{temp(r)}'), 1) + '°'") if r['temp'] else None}}
                                  for r in ROOMS]}, grid_options={'columns': 'full', 'rows': 'auto'})]))
        c = C('Rooms: scrolling tiles')
        S.append(section([label(c, 'Rooms in one row that scrolls'),
                          bub('sub-buttons', modules=['origami_base', 'origami_tiles'], origami_tiles={'scroll': True},
                              sub_button={'main': [], 'bottom': [
                                  {'entity': light(r), 'name': r['name'], 'icon': r['icon'], 'tap_action': nav(f"#d_{r['key']}")}
                                  for r in ROOMS]}, grid_options={'columns': 'full', 'rows': 'auto'})], 2))
        c = C('Rooms header with chips')
        S.append(section([label(c, 'Rooms header: average temperature, rooms on, table'), rooms_header('Rooms'), climate_table()], 2))
        c = C('Room card with window keys below')
        cards = []
        for r in (BY_KEY['living_room'], BY_KEY['bedroom']):
            cards.append(bub('button', button_type='state', entity=light(r), name=r['name'], show_icon=False, state_content='state',
                             modules=['origami_base', 'origami_button'], origami_base={'large': True},
                             origami_button={'labels': 'below', 'scroll': True, 'active': js("states('sensor.sl_current_window')"),
                                             'outline': js("states('sensor.sl_current_window')")},
                             button_action={'tap_action': NONE}, rows='auto',
                             sub_button={'bottom_layout': 'rows', 'main': [{'entity': light(r), 'icon': 'mdi:power', 'show_background': True, 'tap_action': room_toggle(r)}],
                                         'bottom': [{'name': 'Scenes', 'group': [{'name': n, 'icon': i, 'show_name': True, 'tap_action': room_window(r, w)} for w, n, i in WINDOWS]}]}))
        S.append(section([label(c, 'Room card with the window scenes below', 'Button labels: below, scroll')] + cards, 2))
        mini_pops = []
        for r in ROOMS:
            mini_pops.append(popup(f"#d_{r['key']}", r['name'], lights_block(r, mini_scenes='scenes') + [window_buttons(r)],
                                   mini={'scenes': scenes_mini(r), **({f"groups_{r['key']}": groups_mini(r)} if len(r['groups']) > 1 else {})}))
        S.append(section(mini_pops))
        return S

    tab('D', 'Rooms', 'mdi:floor-plan', rooms_tab)

    # E: room pop-ups
    def popups_tab(C):
        S = []
        c = C('Room pop-up: full (Origami room)')
        S.append(section([label(c, 'Full room pop-up', 'lights, windows, groups, climate, AC, media, camera')] +
                         [open_button(c, f"#e_full_{r['key']}", r['name'], r['icon']) for r in ROOMS] +
                         [room_popup(r, Codes('E', 'Lab E Pop-ups'), f"#e_full_{r['key']}") for r in ROOMS]))
        c = C('Room pop-up: lights only')
        pops = []
        for r in ROOMS:
            pops.append(popup(f"#e_min_{r['key']}", r['name'], lights_block(r, mini_scenes='scenes') + [window_buttons(r, labels='below')],
                              mini={'scenes': scenes_mini(r), **({f"groups_{r['key']}": groups_mini(r)} if len(r['groups']) > 1 else {})}))
        S.append(section([label(c, 'Small pop-up: lights and windows only')] +
                         [open_button(c, f"#e_min_{r['key']}", r['name'], r['icon']) for r in ROOMS] + pops))
        c = C('Room pop-up: chip values')
        pops = []
        for r in TEMP_ROOMS:
            p = popup(f"#e_chip_{r['key']}", r['name'], [climate_header(r), temp_graph(r)] + ([ac_card(r)] if r.get('ac') else []),
                      values=[{'entity': temp(r), 'icon': 'mdi:thermometer', 'show_state': True},
                              {'entity': hum(r), 'icon': 'mdi:water-percent', 'show_state': True},
                              {'entity': light(r), 'icon': 'mdi:lightbulb-outline', 'show_state': True}])
            p['origami_popup'] = {'value_style': 'chip'}
            pops.append(p)
        S.append(section([label(c, 'Pop-up header with chips', 'temperature, humidity, lights')] +
                         [open_button(c, f"#e_chip_{r['key']}", r['name'], r['icon']) for r in TEMP_ROOMS] + pops))
        c = C('Room pop-up: values beside the title')
        r = BY_KEY['bedroom']
        p = popup('#e_beside', r['name'], room_blocks(r, Codes('E', 'Lab E Pop-ups')),
                  values=[{'entity': temp(r), 'icon': 'mdi:thermometer', 'show_state': True, 'show_background': False}])
        p['origami_popup']['value_position'] = 'beside'
        S.append(section([label(c, 'Values beside the title'), open_button(c, '#e_beside', 'Bedroom', 'mdi:bed'), p]))
        c = C('Room pop-up: TV cover behind')
        r = BY_KEY['living_room']
        p = popup('#e_art', r['name'], [media_card('media_player.shield', 'Living Room TV', icon='mdi:television', layout='tv',
                                                  extra_ob={'tile': False})] + lights_block(r, mini_scenes='scenes'),
                  mini={'scenes': scenes_mini(r)})
        p['origami_popup']['art'] = 'media_player.shield'
        S.append(section([label(c, 'Pop-up with the TV cover blurred behind it'), open_button(c, '#e_art', 'Living Room', 'mdi:sofa'), p]))
        c = C('Lights pop-up')
        S.append(section([label(c, 'Lights pop-up: all rooms'), open_button(c, '#popup_lights', 'Lights', 'mdi:lightbulb-group'),
                          lights_popup(Codes('E', 'Lab E Pop-ups'))]))
        c = C('Climate pop-up')
        S.append(section([label(c, 'Climate pop-up: history, ACs, table'), open_button(c, '#popup_climate', 'Climate', 'mdi:thermostat'),
                          climate_popup(Codes('E', 'Lab E Pop-ups'))]))
        c = C('Media pop-up')
        S.append(section([label(c, 'Media pop-up: TVs, speakers, volume'), open_button(c, '#popup_media', 'Media', 'mdi:speaker'),
                          media_popup(Codes('E', 'Lab E Pop-ups'))]))
        return S

    tab('E', 'Pop-ups', 'mdi:dock-window', popups_tab)

    # F: lights
    def lights_tab(C):
        S = []
        S.append(section([label(C('All rooms key'), 'All rooms key', 'script.sl_toggle_all'), all_rooms_card()]))
        S.append(section([label(C('Windows: keys, labels inside'), 'Window keys, labels inside', 'all rooms'), window_buttons(labels='inside', columns=2)]))
        S.append(section([label(C('Windows: big fields, labels below'), 'Window keys, big fields'), window_buttons(labels='below')]))
        S.append(section([label(C('Windows: segmented bar'), 'Window keys as a segmented bar'), window_buttons(segmented=True)]))
        S.append(section([label(C('Windows: chips that scroll'), 'Window keys as chips'), window_buttons(scroll=True, chips=True, labels='inside')]))
        grads = {'morning': 'linear-gradient(135deg, #E6C68A, #EABA89 55%, #A3747C)', 'day': 'linear-gradient(135deg, #BCC6CA, #8DA399 60%, #E6C68A)',
                 'evening': 'linear-gradient(135deg, #AE6E55, #8C7185 55%, #606883)', 'night': 'linear-gradient(135deg, #353a4e, #606883 55%, #8f6a55)'}
        boxes = bub('sub-buttons', modules=['origami_base', 'origami_button'],
                    origami_button={'columns': 2, 'active': js("states('sensor.sl_current_window')")},
                    sub_button={'main': [], 'bottom': [{'name': n, 'icon': i, 'show_name': True, 'content_layout': 'icon-top',
                                                       'origami_button': {'field': grads[w], 'label': 'All rooms'}, 'tap_action': all_window(w)}
                                                      for w, n, i in WINDOWS]}, grid_options={'columns': 'full', 'rows': 'auto'})
        S.append(section([label(C('Windows: boxes with color fields'), 'Window boxes with color fields'), boxes]))
        S.append(section([label(C('Room power tiles'), 'Room power tiles', 'tap: lights on/off'),
                          bub('sub-buttons', modules=['origami_base', 'origami_tiles'], origami_tiles={'columns': 3},
                              sub_button={'main': [], 'bottom': [{'entity': light(r), 'name': r['short'], 'icon': r['icon'], 'tap_action': room_toggle(r)} for r in ROOMS]},
                              grid_options={'columns': 'full', 'rows': 'auto'})], 2))
        S.append(section([label(C('Room lights blocks'), 'Room lights block (All + brightness)', 'in a pop-up the palette opens the windows')] +
                         sum([lights_block(r, groups_key=False) for r in (BY_KEY['living_room'], BY_KEY['bedroom'])], [])))
        S.append(section([label(C('Brightness rows (read-only)'), 'Brightness rows, read-only', 'Slider module'),
                          bub('sub-buttons', modules=['origami_slider'], sub_button={'main': [], 'bottom': [
                              {'entity': light(r), 'name': r['name'], 'sub_button_type': 'slider', 'always_visible': True, 'read_only_slider': True} for r in ROOMS]})]))
        masters = [bub('button', button_type='slider', entity=light(r), name=r['name'], show_name=True, show_state=False, show_icon=False,
                       read_only_slider=True, tap_action=NONE, modules=['origami_base', 'origami_slider'], origami_slider={'master': True})
                   for r in ROOMS]
        S.append(section([label(C('Master brightness bars (read-only)'), 'Master bars, read-only', 'one per room')] + masters))
        S.append(section([label(C('Light groups lists'), 'Light groups of each room', 'script.sl_group_toggle')] +
                         sum([[header(r['name']), groups_list(r)] for r in ROOMS], [])))
        S.append(section([label(C('Light groups grid'), 'Light groups as tiles')] + [groups_list(BY_KEY['bedroom'], style='grid')]))
        S.append(section([label(C('Room windows rows'), 'Window keys for each room', 'script.origami_room_window')] +
                         sum([[header(r['name']), window_buttons(r, columns=4)] for r in ROOMS], []), 2))
        S.append(section([label(C('Hue-like color screen'), 'Hue-like color screen (bulbs)', 'same card as Smart Lighting')] +
                         hue_cards(BY_KEY['living_room']) + hue_cards(BY_KEY['bedroom'])))
        return S

    tab('F', 'Lights', 'mdi:lightbulb-group', lights_tab)

    # G: climate
    def climate_tab(C):
        S = []
        S.append(section([label(C('AC card (Climate module)'), 'AC card with − and +', 'script.origami_thermostat_step')] +
                         [ac_card(r, name=r['name']) for r in ROOMS if r.get('ac')]))
        S.append(section([label(C('AC card, no tile'), 'AC card on the card background')] +
                         [ac_card(r, name=r['name'], tile=False) for r in ROOMS if r.get('ac')]))
        fans = []
        for r in ROOMS:
            if r.get('ac_fan'):
                fans.append(bub('button', button_type='switch', entity=r['ac_fan'], name=f"{r['short']} fresh air", icon='mdi:fan',
                                modules=['origami_base', 'origami_fan'], origami_base={'group': True, 'tile': True}, state_content=['state', 'percentage'],
                                sub_button={'main': [{'icon': 'mdi:power', 'show_background': True, 'tap_action': {'action': 'toggle'}}]}, rows=1.375))
        S.append(section([label(C('AC fresh air fan (Fan module)'), 'AC fresh-air fan', 'Fan module')] + fans))
        S.append(section([label(C('Room graph: temperature colors'), 'Last day, temperature colors', 'AC behind')] +
                         sum([[climate_header(r), temp_graph(r)] for r in TEMP_ROOMS], []), 2))
        tabs = [bub('button', button_type='name', show_icon=False, show_name=False, modules=['origami_base', 'origami_graph'],
                    origami_base={'frameless': True},
                    origami_graph={'fill': 'none', 'values': True, 'tabs': [
                        {'name': 'Temperature', 'icon': 'mdi:thermometer', 'entities': [{'entity': temp(r), 'name': r['short']} for r in TEMP_ROOMS]},
                        {'name': 'Humidity', 'icon': 'mdi:water-percent', 'entities': [{'entity': hum(r), 'name': r['short']} for r in TEMP_ROOMS],
                         'band': {'from': 40, 'to': 60}}]})]
        S.append(section([label(C('Graph with tabs'), 'All rooms, tabs for temperature and humidity')] + tabs, 2))
        bg = [bub('button', button_type='name', entity=temp(r), name=r['name'], icon=r['icon'], modules=['origami_base', 'origami_graph'],
                  origami_graph={'entities': [temp(r)], 'position': 'background', 'color': 'temperature'},
                  sub_button={'main': [{'entity': temp(r), 'show_state': True, 'show_icon': False, 'show_background': True}]}, rows=1.375)
              for r in TEMP_ROOMS]
        S.append(section([label(C('Graph behind the card'), 'Graph behind the content')] + bg))
        bars = [bub('button', button_type='name', entity=r['ac_power'], name=f"{r['short']} AC power", icon='mdi:flash',
                    modules=['origami_base', 'origami_graph'], origami_graph={'entities': [{'entity': r['ac_power'], 'type': 'bars'}], 'hours_to_show': 168, 'grid': True},
                    sub_button={'main': [{'entity': r['ac_power'], 'show_state': True, 'show_icon': False}]}, rows='auto')
                for r in ROOMS if r.get('ac')]
        S.append(section([label(C('Bars: AC power, last week'), 'Bars for each day', 'AC power')] + bars))
        S.append(section([label(C('Graph with band and extrema'), 'Humidity with a good band, highest and lowest')] +
                         [bub('button', button_type='name', entity=hum(BY_KEY['bedroom']), name='Bedroom humidity', icon='mdi:water-percent',
                              modules=['origami_base', 'origami_graph'],
                              origami_graph={'entities': [hum(BY_KEY['bedroom'])], 'band': {'from': 40, 'to': 60, 'name': 'Good'}, 'extrema': True, 'grid': True},
                              rows='auto')]))
        S.append(section([label(C('Climate table'), 'Climate table', 'Table module'), climate_table(conditional=False)], 2))
        ac_hist = bub('button', button_type='name', show_icon=False, show_name=False, modules=['origami_base', 'origami_graph'],
                      origami_base={'frameless': True},
                      origami_graph={'entities': [{'entity': BY_KEY['living_room']['ac'], 'name': 'Living AC', 'type': 'states'},
                                                  {'entity': BY_KEY['bedroom']['ac'], 'name': 'Bed AC', 'type': 'states'}], 'hours_to_show': 48})
        S.append(section([label(C('States graph: what the ACs did'), 'AC states, last 2 days'), ac_hist]))
        return S

    tab('G', 'Climate', 'mdi:thermostat', climate_tab)

    # H: media
    def media_tab(C):
        S = []
        S.append(section([label(C('Speaker card'), 'Speaker card with volume', 'Media module')] +
                         [media_card(e, n) for e, n in (('media_player.kitchen_display', 'Kitchen display'), ('media_player.bathroom_speaker', 'Bathroom speaker'))]))
        S.append(section([label(C('TV card (TV layout)'), 'TV card, Cast picture')] +
                         [media_card('media_player.living_room_tv', 'Living Room TV', icon='mdi:television', layout='tv', players=['media_player.shield']),
                          media_card('media_player.bedroom_tv', 'Bedroom TV', icon='mdi:television', layout='tv', players=['media_player.living_room_tv_2'])]))
        S.append(section([label(C('Compact media rows'), 'Compact rows')] +
                         [media_card(e, n, compact=True) for e, n in (('media_player.kitchen_display', 'Kitchen'), ('media_player.bedroom_display', 'Bedroom'),
                                                                      ('media_player.bathroom_speaker', 'Bathroom'), ('media_player.shield', 'Living TV'))]))
        S.append(section([label(C('Cover above the name'), 'Large cover above the name'),
                          media_card('media_player.shield', 'Living Room TV', icon='mdi:television', cover={'playing': 'above', 'paused': 'above'})]))
        S.append(section([label(C('Cover as background'), 'Cover fills the card'),
                          media_card('media_player.kitchen_display', 'Kitchen display', cover=['background', 'icon'])]))
        play = media_card('media_player.shield', 'Living Room TV', icon='mdi:television')
        play['rows'] = 'auto'
        play['sub_button'] = {'bottom_layout': 'rows', 'main': [], 'bottom': [
            {'name': 'Playback', 'group': [
                {'icon': 'mdi:skip-previous', 'tap_action': {'action': 'perform-action', 'perform_action': 'media_player.media_previous_track', 'target': {'entity_id': 'media_player.shield'}}},
                {'icon': 'mdi:play', 'css_class': 'play', 'entity': 'media_player.shield', 'origami_base': {'icon': js("state === 'playing' ? 'mdi:pause' : ''")},
                 'tap_action': {'action': 'perform-action', 'perform_action': 'media_player.media_play_pause', 'target': {'entity_id': 'media_player.shield'}}},
                {'icon': 'mdi:skip-next', 'tap_action': {'action': 'perform-action', 'perform_action': 'media_player.media_next_track', 'target': {'entity_id': 'media_player.shield'}}}]},
            {'name': 'Volume', 'group': [{'entity': 'media_player.shield', 'sub_button_type': 'slider', 'always_visible': True}]}]}
        S.append(section([label(C('Play row and volume row'), 'Play row with ring, volume row'), play]))
        S.append(section([label(C('Volume rows'), 'Volume rows for all speakers', 'Slider module'),
                          bub('sub-buttons', modules=['origami_slider'], sub_button={'main': [], 'bottom': [
                              {'entity': e, 'name': n, 'sub_button_type': 'slider', 'always_visible': True}
                              for e, n in (('media_player.kitchen_display', 'Kitchen'), ('media_player.bedroom_display', 'Bedroom'),
                                           ('media_player.bathroom_speaker', 'Bathroom'), ('media_player.shield', 'Living TV'),
                                           ('media_player.living_room_tv_2', 'Bed TV'))]})]))
        S.append(section([label(C('Media tiles'), 'Media players as tiles', 'cover in place of the icon'),
                          bub('sub-buttons', modules=['origami_base', 'origami_tiles'], origami_tiles={'columns': 2},
                              sub_button={'main': [], 'bottom': [
                                  {'entity': e, 'name': n, 'icon': i, 'origami_tiles': {'image': js('attr.entity_picture')}}
                                  for e, n, i in (('media_player.shield', 'Living TV', 'mdi:television'), ('media_player.living_room_tv_2', 'Bed TV', 'mdi:television'),
                                                  ('media_player.kitchen_display', 'Kitchen', 'mdi:speaker'), ('media_player.bathroom_speaker', 'Bathroom', 'mdi:speaker'))]},
                              grid_options={'columns': 'full', 'rows': 'auto'})]))
        S.append(section([label(C('TV power row'), 'TV power (remote entity)', 'tap: on/off'),
                          bub('sub-buttons', modules=['origami_base', 'origami_tiles'], origami_tiles={'layout': 'list'},
                              sub_button={'main': [], 'bottom': [
                                  {'entity': e, 'name': n, 'icon': 'mdi:television', 'tap_action': {'action': 'toggle'}}
                                  for e, n in (('media_player.living_room_tv', 'Living Room TV'), ('media_player.bedroom_tv', 'Bedroom TV'))]})]))
        return S

    tab('H', 'Media', 'mdi:speaker-multiple', media_tab)

    # I: headers, greeting, notifications
    def headers_tab(C):
        S = []
        S.append(section([label(C('Greeting and notifications'), 'Greeting and notifications', 'Origami Notifications card'), greeting('I1')], 2))
        S.append(section([label(C('Header: text values'), 'Header with text values'),
                          header('Living Room', [{'entity': temp(BY_KEY['living_room']), 'icon': 'mdi:thermometer', 'show_state': True, 'show_background': False},
                                                 {'entity': hum(BY_KEY['living_room']), 'icon': 'mdi:water-percent', 'show_state': True, 'show_background': False}])]))
        h = rooms_header('Rooms', table_toggle=False)
        S.append(section([label(C('Header: chips'), 'Header with chips'), h]))
        sw = header('Time of day', [{'name': n, 'icon': i, 'tap_action': all_window(w)} for w, n, i in WINDOWS], style='switch')
        S.append(section([label(C('Header: small switch'), 'Header with a small switch', 'windows, all rooms'), sw]))
        tb = header('History', [{'name': n, 'show_name': True, 'show_icon': False, 'tap_action': {'action': 'fire-dom-event', 'graph_tab': n}}
                                for n in ('Temperature', 'Humidity')], style='tabs')
        g = bub('button', button_type='name', show_icon=False, show_name=False, modules=['origami_base', 'origami_graph'], origami_base={'frameless': True},
                origami_graph={'fill': 'none', 'values': True, 'tab_bar': False, 'tabs': [
                    {'name': 'Temperature', 'entities': [{'entity': temp(r), 'name': r['short']} for r in TEMP_ROOMS]},
                    {'name': 'Humidity', 'entities': [{'entity': hum(r), 'name': r['short']} for r in TEMP_ROOMS]}]})
        S.append(section([label(C('Header: tabs over a graph'), 'Header tabs that switch a graph'), tb, g], 2))
        S.append(section([label(C('Header: large title'), 'Large header'), header('Dean', size='large')]))
        S.append(section([label(C('Header: values above'), 'Values above the title'),
                          bub('separator', name='Good evening', modules=['origami_base', 'origami_header'],
                              origami_header={'value_position': 'above', 'value_size': 'var(--ha-font-size-s)'},
                              sub_button={'main': [{'entity': 'sensor.sl_current_window', 'show_icon': False, 'tap_action': NONE,
                                                    'origami_header': {'name': js(CUR_WINDOW_JS + " + ' window'")}}]})]))
        S.append(section([label(C('Notifications: list'), 'Notifications card alone'),
                          {'type': 'custom:origami-notifications', 'weather': WEATHER, 'hide_when_empty': False,
                           'entities': ['binary_sensor.anyone_home'] + [f"binary_sensor.{r['key']}_motion" for r in ROOMS if r['cam']], 'css': NOTIFY_CSS}]))
        return S

    tab('I', 'Headers', 'mdi:format-header-1', headers_tab)

    # J: weather
    def weather_tab(C):
        return [section([label(C('Weather: diorama'), 'Diorama', 'tap: next days'), weather('diorama')], 2),
                section([label(C('Weather: sky'), 'Sky', 'tap: next days'), weather('sky')], 2),
                section([label(C('Weather: house'), 'House with room temperatures'), weather('house')], 2)]

    tab('J', 'Weather', 'mdi:weather-partly-cloudy', weather_tab)

    # K: tiles and lists
    def tiles_tab(C):
        S = []
        fav = [{'entity': p, 'name': p.split('.')[1].split('_')[0].capitalize()} for p in PEOPLE] + [
            {'entity': WEATHER, 'name': 'Weather', 'icon': 'mdi:weather-partly-cloudy'},
            {'entity': BY_KEY['bedroom']['ac'], 'name': 'Bed AC', 'icon': 'mdi:air-conditioner'},
            {'entity': 'media_player.shield', 'name': 'Living TV', 'icon': 'mdi:television', 'origami_tiles': {'image': js('attr.entity_picture')}},
            {'entity': 'sensor.sl_current_window', 'name': 'Window', 'icon': 'mdi:clock-outline'}]
        S.append(section([label(C('Favorites: tile grid'), 'Favorites as tiles'),
                          bub('sub-buttons', modules=['origami_base', 'origami_tiles'], origami_tiles={'columns': 2},
                              sub_button={'main': [], 'bottom': fav}, grid_options={'columns': 'full', 'rows': 'auto'})], 2))
        S.append(section([label(C('Favorites: scrolling row'), 'Favorites in a row that scrolls'),
                          bub('sub-buttons', modules=['origami_base', 'origami_tiles'], origami_tiles={'scroll': True},
                              sub_button={'main': [], 'bottom': fav}, grid_options={'columns': 'full', 'rows': 'auto'})], 2))
        S.append(section([label(C('List with signs'), 'List: open, run, switch'),
                          bub('sub-buttons', modules=['origami_base', 'origami_tiles'], origami_tiles={'layout': 'list'},
                              sub_button={'main': [], 'bottom': [
                                  {'entity': 'script.sl_all_rooms_off', 'name': 'All rooms off', 'icon': 'mdi:power', 'tap_action': ALL_OFF},
                                  {'entity': 'switch.living_room_privacy_mode', 'name': 'Living Room camera privacy', 'icon': 'mdi:cctv-off', 'tap_action': {'action': 'toggle'}},
                                  {'entity': WEATHER, 'name': 'Weather', 'icon': 'mdi:weather-partly-cloudy', 'tap_action': MORE}]})]))
        S.append(section([label(C('Slim list with dividers'), 'Slim list of facts'),
                          bub('sub-buttons', modules=['origami_base', 'origami_tiles'], origami_tiles={'layout': 'list', 'slim': True, 'dividers': True, 'sign': 'none'},
                              sub_button={'main': [], 'bottom': [
                                  {'entity': 'sensor.sl_current_window', 'name': 'Time window', 'icon': 'mdi:clock-outline'},
                                  {'entity': 'sensor.sl_z2m_sync_status', 'name': 'Zigbee sync', 'icon': 'mdi:sync'},
                                  {'entity': 'binary_sensor.zigbee2mqtt_bridge_connection_state', 'name': 'Zigbee2MQTT', 'icon': 'mdi:zigbee'},
                                  {'entity': 'binary_sensor.slzb_06mg24u_ethernet', 'name': 'SLZB Ethernet', 'icon': 'mdi:ethernet'},
                                  {'entity': 'binary_sensor.anyone_home', 'name': 'Anyone home', 'icon': 'mdi:home-account'}]})]))
        S.append(section([label(C('Checklist'), 'Checklist: who is home', 'read-only'),
                          bub('sub-buttons', modules=['origami_base', 'origami_tiles'], origami_tiles={'layout': 'list', 'slim': True, 'dividers': True, 'sign': 'check'},
                              sub_button={'main': [], 'bottom': [
                                  {'entity': p, 'name': p.split('.')[1].split('_')[0].capitalize(), 'icon': 'mdi:account', 'tap_action': MORE,
                                   'origami_tiles': {'on': js("state === 'home'"), 'state': js("state === 'home' ? 'Home' : 'Away'")}} for p in PEOPLE]})]))
        S.append(section([label(C('Button chips'), 'Chips that scroll', 'Button module'),
                          bub('sub-buttons', modules=['origami_base', 'origami_button'], origami_button={'chips': True, 'scroll': True},
                              sub_button={'main': [], 'bottom': [{'name': r['name'], 'icon': r['icon'], 'show_name': True, 'entity': light(r),
                                                                  'tap_action': room_toggle(r)} for r in ROOMS]})], 2))
        S.append(section([label(C('Button boxes'), 'Boxes with the icon on top'),
                          bub('sub-buttons', modules=['origami_base', 'origami_button'], origami_button={'columns': 3},
                              sub_button={'main': [], 'bottom': [{'name': r['short'], 'icon': r['icon'], 'show_name': True, 'content_layout': 'icon-top',
                                                                  'entity': light(r), 'tap_action': room_toggle(r),
                                                                  'origami_button': {'label': js(f"num(states('{temp(r)}'), 1) + '°'") if r['temp'] else 'No sensor'}} for r in ROOMS]},
                              grid_options={'columns': 'full', 'rows': 'auto'})], 2))
        return S

    tab('K', 'Tiles', 'mdi:view-grid-outline', tiles_tab)

    # L: security
    def security_tab(C):
        S = []
        cams = [r for r in ROOMS if r['cam']]
        S.append(section([label(C('Camera privacy rows'), 'Camera privacy, pill switches')] + [
            {**camera_row(r), 'name': r['name']} for r in cams]))
        S.append(section([label(C('Camera detections'), 'What each camera sees', 'Tiles grid')] +
                         sum([[header(r['name']), camera_states(r)] for r in cams], []), 2))
        S.append(section([label(C('Detection history'), 'Motion and person, last day', 'Graph states')] + [
            bub('button', button_type='name', entity=f"binary_sensor.{r['key']}_motion", name=r['name'], icon='mdi:motion-sensor',
                modules=['origami_base', 'origami_graph'],
                origami_graph={'entities': [{'entity': f"binary_sensor.{r['key']}_motion", 'name': 'Motion', 'type': 'states'},
                                            {'entity': f"binary_sensor.{r['key']}_person", 'name': 'Person', 'type': 'states'}]}, rows='auto')
            for r in cams], 2))
        S.append(section([label(C('People'), 'People', 'Tiles'),
                          bub('sub-buttons', modules=['origami_base', 'origami_tiles'], origami_tiles={'columns': 2},
                              sub_button={'main': [], 'bottom': [{'entity': p, 'name': p.split('.')[1].split('_')[0].capitalize()} for p in PEOPLE]},
                              grid_options={'columns': 'full', 'rows': 'auto'})]))
        S.append(section([pet_card(C('Latest pet detection'))]))
        return S

    tab('L', 'Security', 'mdi:shield-home-outline', security_tab)

    # M: system
    def system_tab(C):
        S = []
        bat = bub('sub-buttons', modules=['origami_base', 'origami_table'],
                  origami_table={'columns': [{'name': 'room', 'width': '1fr', 'align': 'start'},
                                             {'name': 'battery', 'icon': 'mdi:battery', 'text_template': js("num(state, 0, '%')")}]},
                  sub_button={'bottom_layout': 'rows', 'main': [], 'bottom': [
                      {'name': r['short'], 'group': [{'entity': f"sensor.{r['key']}_t_1_battery", 'name': r['short'], 'show_name': True, 'css_class': 'room', 'icon': r['icon']},
                                                     {'entity': f"sensor.{r['key']}_t_1_battery", 'css_class': 'battery'}]} for r in TEMP_ROOMS]},
                  grid_options={'columns': 'full', 'rows': 'auto'})
        S.append(section([label(C('Sensor batteries table'), 'Sensor batteries', 'Table module'), bat]))
        S.append(section([label(C('Zigbee status list'), 'Zigbee and SLZB', 'slim list'),
                          bub('sub-buttons', modules=['origami_base', 'origami_tiles'], origami_tiles={'layout': 'list', 'slim': True, 'dividers': True, 'sign': 'none'},
                              sub_button={'main': [], 'bottom': [
                                  {'entity': 'binary_sensor.zigbee2mqtt_bridge_connection_state', 'name': 'Bridge', 'icon': 'mdi:zigbee'},
                                  {'entity': 'binary_sensor.slzb_06mg24u_ethernet', 'name': 'SLZB Ethernet', 'icon': 'mdi:ethernet'},
                                  {'entity': 'binary_sensor.slzb_06mg24u_internet', 'name': 'SLZB Internet', 'icon': 'mdi:web'},
                                  {'entity': 'sensor.sl_z2m_sync_status', 'name': 'SL sync', 'icon': 'mdi:sync'}]})]))
        srv = bub('button', button_type='name', entity=BY_KEY['bedroom']['ac_power'], name='AC power', icon='mdi:flash',
                  modules=['origami_base', 'origami_graph'], origami_base={'frameless': True, 'padding': 'var(--ha-space-6)'},
                  origami_graph={'entities': [r['ac_power'] for r in ROOMS if r.get('ac')], 'position': 'background', 'height': '100%', 'min': 0, 'legend': True},
                  sub_button={'main': [{'entity': r['ac_power'], 'name': r['short'], 'show_name': True, 'show_icon': False, 'show_background': True} for r in ROOMS if r.get('ac')]})
        S.append(section([label(C('Server-style card'), 'Frameless card, graph behind, legend', 'as the Origami server card'), srv], 2))
        return S

    tab('M', 'System', 'mdi:server-outline', system_tab)

    # N: navigation bar
    def navbar_tab(C):
        return [section([label(C('Navigation bar'), 'Navigation bar (Navbar Card)', 'at the bottom of the screen'),
                         header('The bar stands at the bottom of this tab.'), navbar()] +
                        [lights_popup(Codes('N', 'Lab N Nav bar')), climate_popup(Codes('N', 'Lab N Nav bar')), media_popup(Codes('N', 'Lab N Nav bar'))], 2)]

    tab('N', 'Nav bar', 'mdi:dock-bottom', navbar_tab)
    return tabs


def lab():
    tabs = lab_tabs()
    views = []
    # The index tab lists the codes
    rows = []
    for code, title, where in CODES:
        if where.startswith('Lab '):
            rows.append(f'| **{code}** | {title} | {where[4:]} |')
    idx = {'type': 'markdown', 'content': '## Origami Lab\nEach sample has a code: the tab letter and a number. '
           'The Light tab and the Dark tab of a page show the same samples.\n\n| Code | Sample | Tab |\n|---|---|---|\n' + '\n'.join(rows)}
    views.append({'title': 'Index', 'path': 'index', 'type': 'sections', 'max_columns': 2,
                  'theme': 'Origami', 'sections': [section([idx], 2)]})
    for letter, title, icon, secs in tabs:
        # One file for each tab: the Light and the Dark tab include the same sections
        (OUT / 'lab').mkdir(parents=True, exist_ok=True)
        (OUT / 'lab' / f'{letter.lower()}.yaml').write_text(
            f'# WO-0586: Origami Lab, tab {letter} {title}. Generated: change the generator, not this file.\n'
            + yaml.dump(secs, Dumper=NoAlias, sort_keys=False, allow_unicode=True, width=160))
        secs = f'INCLUDE:lab/{letter.lower()}.yaml'
        for mode, theme, micon, label_ in THEMES:
            # No tab icon: the tab bar shows the titles, so each code is easy to find
            views.append({'title': f'{letter} {title}' + (' (dark)' if mode == 'dark' else ''), 'path': f'{letter.lower()}-{mode}',
                          'type': 'sections', 'max_columns': 4, 'theme': theme,
                          'sections': secs})
    views[0]['sections'][0]['cards'][0]['content'] += '\n| **O1** | Menu (Origami Header) | Origami Menu dashboard |'
    # WO-0587: the layout sketches, a Sketches tab after the Index and one subview for each sketch
    import sketches
    views[1:1] = sketches.views(OUT)
    write_dashboard('origami_lab', 'Origami Lab', views)


def menu_dashboard():
    """O: the Origami Header card replaces the header of the whole dashboard, so it has a dashboard of its own."""
    C = Codes('O', 'Origami Menu')
    c = C('Menu (Origami Header)')
    views = []
    for mode, theme, micon, label_ in THEMES:
        other = [t for t in THEMES if t[0] != mode][0]
        menu = {'type': 'custom:origami-header-card', 'mode': 'menu', 'position': 'top', 'layout': 'grid', 'all_users': True,
                'buttons': [{'name': other[3], 'icon': other[2], 'tap_action': nav(f'/origami-menu/{other[0]}')},
                            {'name': 'Lab', 'icon': 'mdi:flask-outline', 'tap_action': nav('/origami-lab/index')},
                            {'name': 'A - Dean', 'icon': 'mdi:alpha-a-box-outline', 'tap_action': nav('/origami-a/light')},
                            {'name': 'B - Dean', 'icon': 'mdi:alpha-b-box-outline', 'tap_action': nav('/origami-b/light')},
                            {'name': 'C - Dean', 'icon': 'mdi:alpha-c-box-outline', 'tap_action': nav('/origami-c/light')},
                            {'name': 'Menu', 'icon': 'mdi:menu', 'special': 'sidebar'},
                            {'name': 'Edit', 'icon': 'mdi:pencil-outline', 'special': 'edit'}],
                'cards': room_card(BY_KEY['living_room'], nav('/origami-lab/d-light'))}
        views.append({'title': label_, 'path': mode, 'icon': micon, 'type': 'sections', 'max_columns': 2, 'theme': theme,
                      'sections': [section([label(c, 'Menu: Origami Header card', 'this dashboard has no header: pull the menu down at the top'),
                                            menu, header('Menu: Dark or Light, Lab, A, B, C')], 2)]})
    write_dashboard('origami_menu', 'Origami Menu', views)


def main(out):
    global OUT
    OUT = pathlib.Path(out)
    for L in 'ABC':
        dean(L)
    lab()
    menu_dashboard()
    # WO-0605: the Dean Demo dashboard
    import demo
    demo.main(OUT)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'CODES.md').write_text('# WO-0586 sample codes\n\n| Code | Sample | Where |\n|---|---|---|\n' +
                                  '\n'.join(f'| {c} | {t} | {w} |' for c, t, w in CODES) + '\n')
    print(len(CODES), 'codes')
