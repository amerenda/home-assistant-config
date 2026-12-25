"""WO-0586 generator: shared data and card builders.

Light rule (skill home-assistant): no card calls light.* on a bulb or a room group.
Each light action calls an SL script. Brightness only shows (read-only slider).
"""
import copy

# --- Rooms -----------------------------------------------------------------
# key: SL room key (sl_room_toggle, sl_room_off). name: SL room name (sl_group_toggle, origami_room_window).
ROOMS = [
    dict(key='living_room', name='Living Room', short='Living', icon='mdi:sofa', temp=True,
         ac='climate.151732605151026_climate', ac_fan='fan.151732605151026_fresh_air', ac_out='sensor.151732605151026_outdoor_temperature',
         ac_power='sensor.151732605151026_realtime_power', cam=True, groups=[('fixtures', 'Fixtures', 'mdi:ceiling-light')],
         tv='media_player.living_room_tv', cast='media_player.shield', speaker=None),
    dict(key='kitchen', name='Kitchen', short='Kitchen', icon='mdi:silverware-fork-knife', temp=True, ac=None, cam=True,
         groups=[('fixtures', 'Fixtures', 'mdi:ceiling-light')], tv=None, cast=None, speaker='media_player.kitchen_display'),
    dict(key='bathroom', name='Bathroom', short='Bath', icon='mdi:shower', temp=True, ac=None, cam=False,
         groups=[('fixtures', 'Fixtures', 'mdi:ceiling-light')], tv=None, cast=None, speaker='media_player.bathroom_speaker'),
    dict(key='bedroom', name='Bedroom', short='Bed', icon='mdi:bed', temp=True,
         ac='climate.151732607639365_climate', ac_fan='fan.151732607639365_fresh_air', ac_out='sensor.151732607639365_outdoor_temperature',
         ac_power='sensor.151732607639365_realtime_power', cam=True,
         groups=[('fixtures', 'Fixtures', 'mdi:ceiling-light'), ('lamps', 'Lamps', 'mdi:lamp')],
         tv='media_player.bedroom_tv', cast='media_player.living_room_tv_2', speaker='media_player.bedroom_display'),
    dict(key='hallway', name='Hallway', short='Hall', icon='mdi:door-open', temp=False, ac=None, cam=False,
         groups=[('fixtures', 'Fixtures', 'mdi:ceiling-light')], tv=None, cast=None, speaker=None),
]
BY_KEY = {r['key']: r for r in ROOMS}
# Bulbs for the Hue-like color screen (same list as the Smart Lighting dashboard, lights.yaml).
BULBS = {'living_room': [('light.living_room_1', 'Living Room')], 'kitchen': [('light.kitchen_1', 'Kitchen 1'), ('light.kitchen_2', 'Kitchen 2')],
         'bathroom': [('light.bathroom_1', 'Bathroom')], 'bedroom': [('light.bedroom_1', 'Bedroom 1'), ('light.bedroom_2', 'Bedroom 2'), ('light.lamp_1', 'Lamp')],
         'hallway': [('light.hallway_1', 'Hallway')]}
WINDOWS = [('morning', 'Morning', 'mdi:weather-sunset-up'), ('day', 'Day', 'mdi:weather-sunny'),
           ('evening', 'Evening', 'mdi:weather-sunset-down'), ('night', 'Night', 'mdi:weather-night')]
WEATHER = 'weather.forecast_home'
TEMP_ROOMS = [r for r in ROOMS if r['temp']]
SPEAKERS = ['media_player.kitchen_display', 'media_player.bedroom_display', 'media_player.bathroom_speaker']
PEOPLE = ['person.alex_merenda', 'person.eirill']


def light(r):
    return f"light.{r['key']}"


def temp(r):
    return f"sensor.{r['key']}_t_1_temperature"


def hum(r):
    return f"sensor.{r['key']}_t_1_humidity"


# --- Actions (one light path) ----------------------------------------------
def act(script, **data):
    a = {'action': 'perform-action', 'perform_action': script}
    if data:
        a['data'] = data
    return a


def room_toggle(r):
    return act('script.sl_room_toggle', room=r['key'])


def room_off(r):
    return act('script.sl_room_off', room=r['key'])


def group_toggle(r, g):
    return act('script.sl_group_toggle', room=r['name'], group=g)


def room_window(r, w):
    return act('script.origami_room_window', room=r['name'], window=w)


def all_window(w):
    return act('script.sl_all_rooms_scene', window=w)


ALL_TOGGLE = act('script.sl_toggle_all')
ALL_OFF = act('script.sl_all_rooms_off')


def nav(path):
    return {'action': 'navigate', 'navigation_path': path}


def thermo(entity, step):
    return act('script.origami_thermostat_step', thermostat=entity, step=step)


NONE = {'action': 'none'}
MORE = {'action': 'more-info'}

# --- JavaScript templates ---------------------------------------------------
# Temperature dot color (Origami rooms/room.yaml), for a JS expression that gives degrees C.
TEMP_COLOR = ("((t => [[12, '#728FA8B3'], [15, '#7C97A9B3'], [17, '#8BA2A8B3'], [18.5, '#9AAEA3B3'], "
              "[22, '#88A37EB3'], [24, '#99A677B3'], [25, '#AEA76FB3'], [26, '#BB9F68B3'], "
              "[27, '#C0935FB3'], [28, '#BF8A5FB3'], [29, '#BB7E5DB3'], [30.5, '#B3735CB3'], "
              "[32, '#AA6A5AB3'], [Infinity, '#9C6056B3']].find(([top]) => t <= top)?.[1] ?? 'transparent')"
              "(hass.config.unit_system.temperature === '°F' ? (state - 32) / 1.8 : parseFloat(state)))")


def js(expr):
    return '${' + expr + '}'


def rooms_on_js():
    ids = ', '.join(f"'{light(r)}'" for r in ROOMS)
    return f"[{ids}].filter((id) => states(id) === 'on').length"


def groups_on_js(r):
    ids = ', '.join(f"'{light(r)}_{g}'" for g, _, _ in r['groups'])
    return f"[{ids}].filter((id) => states(id) === 'on').length"


def avg_temp_js():
    ids = ', '.join(f"'{temp(r)}'" for r in TEMP_ROOMS)
    return (f"(t => t.length ? num(t.reduce((a, b) => a + b, 0) / t.length, 1) + '°' : '–')("
            f"[{ids}].map((id) => parseFloat(states(id))).filter((v) => !isNaN(v)))")


CUR_WINDOW_JS = "(s => s.charAt(0).toUpperCase() + s.slice(1))(states('sensor.sl_current_window'))"


# --- Card builders -----------------------------------------------------------
def bub(card_type, **kw):
    c = {'type': 'custom:bubble-card', 'card_type': card_type}
    c.update(kw)
    return c


def label(code, title, note=None):
    """The label that names each sample, e.g. "D12 · Room card". Origami header (separator)."""
    c = bub('separator', name=f'{code} · {title}', modules=['origami_base', 'origami_header'],
            origami_header={'weight': 'medium', 'value_size': 'var(--ha-font-size-s)', 'value_position': 'above'})
    if note:
        c['sub_button'] = {'main': [{'name': note, 'show_icon': False, 'show_name': True, 'tap_action': NONE,
                                     'origami_header': {'name': note}}]}
    c['grid_options'] = {'columns': 'full'}
    return c


def header(name, values=None, style=None, size=None, weight='medium'):
    oh = {'weight': weight}
    if style:
        oh['value_style'] = style
    if size:
        oh['size'] = size
    c = bub('separator', name=name, modules=['origami_base', 'origami_header'], origami_header=oh)
    if values:
        c['sub_button'] = {'main': values}
    c['grid_options'] = {'columns': 'full'}
    return c


def section(cards, column_span=None):
    s = {'type': 'grid', 'cards': cards}
    if column_span:
        s['column_span'] = column_span
    return s


def open_button(code, hash_, name, icon):
    return bub('button', button_type='name', name=name, icon=icon, modules=['origami_base'],
               origami_base={'tile': True}, button_action={'tap_action': nav(hash_)}, tap_action=nav(hash_),
               sub_button={'main': [{'icon': 'mdi:chevron-right'}]}, grid_options={'columns': 12, 'rows': 1.375})


def popup(hash_, name, cards, values=None, mini=None, extra=None):
    c = bub('pop-up', hash=hash_, name=name, button_type='name', show_icon=False, scrolling_effect=False,
            margin='7px', margin_top_mobile='22px', popup_mode='adaptive-dialog', with_bottom_offset=True,
            modules=['origami_base', 'origami_popup'])
    c['origami_popup'] = {'mini_popups': mini} if mini else {}
    if values:
        c['sub_button'] = {'main': values}
    if extra:
        c.update(extra)
    c['cards'] = [{'type': 'vertical-stack', 'cards': cards}]
    return c


def temp_dot(r):
    return {'entity': temp(r), 'icon': 'mdi:circle', 'origami_base': {'color': js(TEMP_COLOR)}}


def room_card(r, tap, variant='default', hold=None):
    """Origami room card (rooms/room.yaml): vertical tile, temperature dot, values."""
    main_icon = {'icon': 'mdi:chevron-right'}
    tvs = [e for e in (r.get('tv'), r.get('speaker')) if e]
    if r.get('tv'):
        main_icon['origami_base'] = {'icon': js(
            f"!['off', 'standby', 'unavailable', 'unknown'].includes(states('{r['tv']}')) ? 'mdi:television'"
            + (f" : states('{r['speaker']}') === 'playing' ? 'mdi:music-note'" if r.get('speaker') else '')
            + " : 'mdi:chevron-right'")}
    elif r.get('speaker'):
        main_icon['origami_base'] = {'icon': js(f"states('{r['speaker']}') === 'playing' ? 'mdi:music-note' : 'mdi:chevron-right'")}
    elif r.get('tablets'):
        main_icon['origami_base'] = {'icon': js(f"{list(r['tablets'])}.some((e) => states(e) === 'playing') ? 'mdi:play-circle-outline' : 'mdi:chevron-right'")}
    bottom = []
    if r['temp']:
        bottom += [temp_dot(r),
                   {'entity': temp(r), 'show_icon': False, 'origami_base': {'name': js("num(state, 0) + '° |'")}},
                   {'entity': hum(r), 'show_icon': False, 'origami_base': {'name': js("num(state, 0, '%')")}}]
    else:
        bottom += [{'entity': light(r), 'icon': 'mdi:lightbulb-outline', 'show_icon': True,
                    'origami_base': {'name': js(f"state === 'on' ? '{r['name']} on' : 'Off'")}}]
    if variant == 'camera' and r['cam']:
        bottom.append({'entity': f"switch.{r['key']}_privacy_mode", 'icon': 'mdi:cctv',
                       'origami_base': {'icon': {'on': 'mdi:cctv-off'}, 'hidden': js("state === 'on'")}})
    c = bub('button', button_type='name', entity=light(r), name=r['name'], icon=r['icon'], modules=['origami_base'],
            origami_base={'tile': True, 'vertical': True}, grid_options={'columns': 6, 'rows': 'auto'},
            button_action={'tap_action': tap, 'hold_action': hold or room_toggle(r)},
            sub_button={'main': [main_icon], 'bottom': bottom})
    return c


def lights_block(r, mini_scenes=None, show_brightness=True, header_tap=None, groups_key=True):
    """Room lights block (room/living-room.yaml "Lights"), on the SL scripts."""
    hdr_val = {'entity': light(r), 'icon': 'mdi:chevron-right', 'show_name': True, 'content_layout': 'icon-right',
               'show_background': False}
    if len(r['groups']) > 1:
        hdr_val['origami_header'] = {'name': js(f"(n => n ? n + ' of {len(r['groups'])} on' : 'All off')({groups_on_js(r)})")}
    else:
        hdr_val['origami_header'] = {'name': js("state === 'on' ? 'On' : 'Off'")}
    hdr_val['tap_action'] = header_tap or NONE
    hdr = bub('separator', name='Lights', modules=['origami_base', 'origami_header'],
              origami_header={'weight': 'medium', 'icon_size': 'var(--icon-size-s)'}, sub_button={'main': [hdr_val]})
    main = []
    if mini_scenes:
        main.append({'icon': 'mdi:palette-outline', 'tap_action': {'action': 'fire-dom-event', 'mini_popup': mini_scenes}})
    main.append({'entity': light(r), 'icon': 'mdi:power', 'show_background': True, 'tap_action': room_toggle(r)})
    all_card = bub('button', button_type='name', entity=light(r), name='All', icon='mdi:lightbulb-multiple',
                   modules=['origami_base'], button_action={'tap_action': room_toggle(r)},
                   state_content='state', rows='auto', sub_button={'main': main})
    if show_brightness:
        grp = [{'entity': light(r), 'sub_button_type': 'slider', 'always_visible': True, 'read_only_slider': True}]
        if len(r['groups']) > 1 and groups_key:
            grp.append({'icon': 'mdi:chevron-down', 'fill_width': False, 'show_background': True,
                        'tap_action': {'action': 'fire-dom-event', 'mini_popup': f"groups_{r['key']}"}})
        all_card['sub_button'].update({'bottom_layout': 'rows', 'bottom': [{'name': 'Brightness', 'group': grp}]})
    return [hdr, all_card]


def window_buttons(r=None, labels='below', columns=4, segmented=False, scroll=False, chips=False):
    """The 4 time windows as an Origami Button row. Room: origami_room_window; home: sl_all_rooms_scene."""
    ob = {'active': js("states('sensor.sl_current_window')"), 'active_style': 'lamp'}
    if segmented:
        ob = {'segmented': True, 'label_size': 'normal', 'active': js("states('sensor.sl_current_window')")}
    else:
        if scroll:
            ob['scroll'] = True
        else:
            ob['columns'] = columns
        if labels != 'inside':
            ob['labels'] = labels
        if chips:
            ob['chips'] = True
    bottom = []
    for w, n, i in WINDOWS:
        b = {'name': n, 'icon': i, 'show_name': True, 'tap_action': room_window(r, w) if r else all_window(w)}
        if segmented:
            b['show_icon'] = False
        bottom.append(b)
    return bub('sub-buttons', modules=['origami_base', 'origami_button'], origami_button=ob,
               sub_button={'main': [], 'bottom': bottom}, grid_options={'columns': 'full', 'rows': 'auto'})


def groups_list(r, style='list'):
    """The light groups of a room. Tap = script.sl_group_toggle."""
    bottom = []
    for g, n, i in r['groups']:
        bottom.append({'entity': f"{light(r)}_{g}", 'name': n, 'icon': i, 'tap_action': group_toggle(r, g),
                       'origami_tiles': {'sign': 'switch', 'on': js("state === 'on'")}})
    ot = {'layout': 'list'} if style == 'list' else {'columns': 2}
    return bub('sub-buttons', modules=['origami_base', 'origami_tiles'], origami_tiles=ot,
               sub_button={'main': [], 'bottom': bottom}, grid_options={'columns': 'full', 'rows': 'auto'})


def brightness_rows(r):
    """Read-only brightness rows of the groups (Slider module). No light.turn_on."""
    bottom = [{'entity': f"{light(r)}_{g}", 'name': n, 'sub_button_type': 'slider', 'always_visible': True,
               'read_only_slider': True} for g, n, _ in r['groups']]
    return bub('sub-buttons', modules=['origami_slider'], sub_button={'main': [], 'bottom': bottom})


def climate_header(r):
    v = {'entity': temp(r), 'icon': 'mdi:circle', 'show_state': True, 'show_background': False,
         'origami_header': {'name': js(f"num(state, 1) + '° / ' + num(states('{hum(r)}'), 0, '%')"),
                            'color': js(TEMP_COLOR)}}
    return bub('separator', name='Climate', modules=['origami_base', 'origami_header'],
               origami_header={'weight': 'medium', 'icon_size': 'var(--icon-size-2xs)'}, sub_button={'main': [v]})


def temp_graph(r, extra=None, frameless=True):
    ents = [temp(r)] + ([r['ac']] if r.get('ac') else [])
    og = {'entities': ents, 'color': 'temperature', 'grid': True, 'points': 'last'}
    if extra:
        og.update(extra)
    c = bub('button', button_type='name', entity=temp(r), show_icon=False, show_name=False,
            modules=['origami_base', 'origami_graph'], origami_graph=og, tap_action=MORE, button_action={'tap_action': MORE})
    if frameless:
        c['origami_base'] = {'frameless': True}
    return c


def ac_card(r, name='AC', tile=True):
    e = r['ac']
    return bub('button', button_type='switch', entity=e, name=name, icon='mdi:air-conditioner',
               modules=['origami_base', 'origami_climate'], origami_base={'group': True, 'tile': tile},
               origami_climate={'icons': {'cooling': 'mdi:snowflake', 'off': 'mdi:air-conditioner'}},
               button_action={'tap_action': MORE},
               sub_button={'main': [
                   {'icon': 'mdi:minus', 'show_background': True, 'tap_action': thermo(e, -0.5)},
                   {'entity': e, 'css_class': 'readout', 'show_icon': False, 'show_name': False, 'show_background': False,
                    'state_content': 'temperature'},
                   {'icon': 'mdi:plus', 'show_background': True, 'tap_action': thermo(e, 0.5)}]},
               rows=1.375)


def camera_row(r):
    sw = f"switch.{r['key']}_privacy_mode"
    return bub('button', button_type='switch', entity=sw, name='Camera privacy', icon='mdi:cctv-off',
               modules=['origami_base'], origami_base={'compact': True, 'toggle': True, 'tile': True},
               sub_button={'main': [{'icon': 'mdi:circle', 'show_background': True, 'tap_action': {'action': 'toggle'}}]},
               rows=1)


def camera_states(r):
    k = r['key']
    bottom = [{'entity': f'binary_sensor.{k}_{s}', 'name': n, 'icon': i} for s, n, i in
              (('motion', 'Motion', 'mdi:motion-sensor'), ('person', 'Person', 'mdi:account'),
               ('animal', 'Pet', 'mdi:paw'), ('baby_crying', 'Crying', 'mdi:emoticon-cry-outline'))]
    return bub('sub-buttons', modules=['origami_base', 'origami_tiles'], origami_tiles={'columns': 2},
               sub_button={'main': [], 'bottom': bottom}, grid_options={'columns': 'full', 'rows': 'auto'})


def everything_off(r):
    ids = [light(r)] + ([r['tv']] if r.get('tv') else [])
    return bub('sub-buttons', modules=['origami_base', 'origami_button'],
               origami_button={'background': False, 'align': 'center', 'muted': True, 'icon_size': 'var(--icon-size-xs)',
                               'padding': 'var(--ha-space-6) 0 0 0'},
               sub_button={'main': [], 'bottom': [{
                   'name': 'Lights off', 'icon': 'mdi:power', 'show_name': True,
                   'origami_button': {'disabled': js(f"states('{light(r)}') !== 'on'")},
                   'tap_action': room_off(r)}]})


def scenes_mini(r):
    """Mini pop-up: the 4 window keys of the room (origami_room_window)."""
    return {'width': 'fit-content', 'frameless': True, 'cards': [bub(
        'sub-buttons', modules=['origami_base', 'origami_button'],
        origami_button={'columns': 1, 'icon_size': 'var(--icon-size-xs)', 'active': js("states('sensor.sl_current_window')")},
        sub_button={'main': [], 'bottom': [{'name': n, 'icon': i, 'show_name': True, 'tap_action': room_window(r, w)}
                                           for w, n, i in WINDOWS]})]}


def groups_mini(r):
    return [brightness_rows(r), groups_list(r)]


def hue_cards(r):
    return [{'type': 'custom:hue-like-light-card', 'entity': e, 'title': t, 'showSwitch': False, 'scenes': [],
             'slider': 'default', 'onClickAction': 'hue-screen', 'offClickAction': 'hue-screen'}
            for e, t in BULBS[r['key']]]


def media_card(entity, name, icon='mdi:speaker', layout=None, players=None, compact=False, extra_ob=None, cover=None, progress=False):
    """progress (WO-0626): the slider shows how far the title has played, read-only (module dean_media_progress), not the volume."""
    om = {}
    if layout:
        om['layout'] = layout
    if players:
        om['players'] = players
    if cover:
        om['cover'] = cover
    ob = {'group': True}
    if compact:
        ob = {'tile': True, 'compact': True}
    if extra_ob:
        ob.update(extra_ob)
    c = bub('media-player', button_type='state', entity=entity, name=name, icon=icon,
            modules=['origami_base', 'origami_media'] + (['dean_media_progress'] if progress and not compact else []), origami_base=ob,
            hide={'power_button': True, 'previous_button': True, 'next_button': True, 'volume_button': True,
                  'play_pause_button': True},
            sub_button={'main': [
                {'icon': 'mdi:play-pause', 'show_background': True,
                 'origami_base': {'icon': js("state === 'playing' ? 'mdi:pause' : 'mdi:play'")},
                 'tap_action': {'action': 'perform-action', 'perform_action': 'media_player.media_play_pause',
                                'target': {'entity_id': entity}}}]},
            rows=1 if compact else '2.2')
    if om:
        c['origami_media'] = om
    if not compact:
        c['sub_button']['bottom'] = [{'entity': entity, 'sub_button_type': 'slider', 'always_visible': True, **({'read_only_slider': True} if progress else {})}]
    return c


def deep(x):
    return copy.deepcopy(x)
