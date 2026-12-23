#!/usr/bin/env python3
"""WO-0607: who watches what on Jellyfin, for the Dean Home tab (sensor.jellyfin_now_playing).

Prints one JSON object: {"playing": <count>, "sessions": [{"id", "user", "device_id", "device",
"title", "paused"}]} with only the sessions that play something. The HA Jellyfin integration
does not show the user of a session; the Dean generator matches each Jellyfin player to its
session by the session ID in the player's unique ID (<server id>-<session id>).
Jellyfin 12 accepts the API key only in the header Authorization: MediaBrowser Token="<key>"
(rest_command cannot build that header from an env var). The key is env JELLYFIN_API_KEY.
A failure prints playing 0 and an error name, with exit code 0 (HA logs an error for any other code).
"""
import json
import os
import urllib.request

URL = os.environ.get('JELLYFIN_URL', 'https://media.amer.dev')
KEY = os.environ.get('JELLYFIN_API_KEY', '')


def main():
    try:
        req = urllib.request.Request(URL + '/Sessions?activeWithinSeconds=900',
                                     headers={'Authorization': f'MediaBrowser Token="{KEY}"'})
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.load(r)
    except Exception as e:  # the sensor shows nothing instead of a stale list
        print(json.dumps({'playing': 0, 'sessions': [], 'error': type(e).__name__}))
        return
    out = []
    for s in data:
        item = s.get('NowPlayingItem')
        if not item:
            continue
        title = item.get('Name') or ''
        if item.get('SeriesName'):
            title = f"{item['SeriesName']} · {title}"
        out.append({'id': s.get('Id'), 'user': s.get('UserName') or '', 'device_id': s.get('DeviceId'),
                    'device': s.get('DeviceName') or '', 'title': title,
                    'paused': bool((s.get('PlayState') or {}).get('IsPaused'))})
    print(json.dumps({'playing': len(out), 'sessions': out}, ensure_ascii=False))


if __name__ == '__main__':
    main()
