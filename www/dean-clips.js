/* WO-0618: custom:dean-clips - the photos and clips of the cameras (packages/camera_clips.yaml).
 * mode last:    the newest photo of a kind (human | pet). A tap opens the player.
 * mode gallery: all sets of a source (human | pet | favorites), the newest first. A tap opens the player.
 * mode player:  a subview. URL: ?source=<source>&name=<name>. Without a name: the newest clip of the source.
 * The files are media folders, so each URL is signed for the user who is logged in.
 * Copy: dashboards/origami/generator/generate.py copies this file to /config/www/dean-clips.js.
 * After a change, raise ?v= in configuration.yaml (frontend.extra_module_url): browsers keep /local for 31 days.
 */
const SOURCES = {
  human: { dir: 'camera_clips/human', old: 'intruders', save: true },
  pet: { dir: 'camera_clips/pet', old: 'pets', save: true },
  favorites: { dir: 'favorites' },
  intruders: { dir: 'intruders', save: true },
  pets: { dir: 'pets', save: true },
};
const LAST = {
  human: ['input_text.intruder_image_location', 'input_text.intruder_image_timestamp'],
  pet: ['input_text.event_image_location', 'input_text.event_image_timestamp'],
};
const PLAYER = '/security-dashboard/clip';
const NAME = /^([a-z0-9_]+)_(\d{4})(\d\d)(\d\d)_(\d\d)(\d\d)(\d\d)$/;
const PAGE = 24;

const parse = (name) => {
  const m = NAME.exec(name);
  if (!m) return null;
  return { name, room: m[1].split('_').map((w) => w[0].toUpperCase() + w.slice(1)).join(' '), at: new Date(+m[2], +m[3] - 1, +m[4], +m[5], +m[6], +m[7]) };
};
const time = (d) => {
  const day = new Date().toDateString() === d.toDateString() ? 'Today' : d.toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' });
  return `${day} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
};

// Signed URLs are valid for 24 h; keep them for 12 h. Each card shares them.
const urls = new Map();
const resolve = (hass, path) => {
  const old = urls.get(path);
  if (old && Date.now() - old.t < 432e5) return old.url;
  const url = hass.callWS({ type: 'media_source/resolve_media', media_content_id: `media-source://media_source/${path}` }).then((r) => r.url);
  urls.set(path, { t: Date.now(), url });
  url.catch(() => urls.delete(path));
  return url;
};
const list = async (hass, source) => {
  const read = async (dir, src) => {
    try {
      const r = await hass.callWS({ type: 'media_source/browse_media', media_content_id: `media-source://media_source/${dir}` });
      const sets = new Map();
      for (const c of r.children || []) {
        const m = /^(.+)\.(jpg|mp4)$/.exec(c.title);
        const p = m && parse(m[1]);
        if (!p) continue;
        const s = sets.get(p.name) || { ...p, source: src, dir };
        s[m[2]] = true;
        sets.set(p.name, s);
      }
      return [...sets.values()];
    } catch (e) {
      return [];
    }
  };
  const s = SOURCES[source];
  const all = await Promise.all([read(s.dir, source), ...(s.old ? [read(s.old, s.old)] : [])]);
  return all.flat().sort((a, b) => b.at - a.at);
};

const CSS = `
  :host { display: block; } [hidden] { display: none !important; }
  button { font: inherit; color: inherit; border: 0; cursor: pointer; }
  button:focus-visible, .tile:focus-visible, .last:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  ha-card { overflow: hidden; }
  .last { position: relative; display: block; width: 100%; padding: 0; background: var(--secondary-background-color); aspect-ratio: 16 / 9; }
  .last img, .tile img, video, .photo { display: block; width: 100%; height: 100%; object-fit: cover; }
  .play { position: absolute; inset: 0; margin: auto; width: 56px; height: 56px; border-radius: 50%; background: rgba(0, 0, 0, .55); display: grid; place-items: center; color: #fff; }
  .line { display: flex; align-items: center; gap: 8px; padding: 10px 14px; min-height: 40px; }
  .line b { font-weight: 600; } .line span { color: var(--secondary-text-color); flex: 1; min-width: 0; }
  .act { display: inline-flex; align-items: center; gap: 6px; padding: 8px 14px; border-radius: 18px; min-height: 36px; background: var(--secondary-background-color); text-decoration: none; color: var(--primary-text-color); }
  .act[disabled] { opacity: .6; cursor: default; }
  .act ha-icon { --mdc-icon-size: 20px; } .on ha-icon { color: var(--amber-color, #ffc107); }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 8px; }
  .tile { position: relative; padding: 0; border-radius: 12px; overflow: hidden; aspect-ratio: 16 / 9; background: var(--secondary-background-color); }
  .tile .cap { position: absolute; inset: auto 0 0; padding: 18px 8px 6px; font-size: 12px; text-align: left; color: #fff; background: linear-gradient(transparent, rgba(0, 0, 0, .75)); }
  .tile ha-icon { position: absolute; top: 6px; right: 6px; color: #fff; --mdc-icon-size: 20px; filter: drop-shadow(0 0 2px #000); }
  .empty { padding: 24px 14px; color: var(--secondary-text-color); }
  .more { display: block; margin: 12px auto 0; }
  .stage { position: relative; background: #000; display: grid; place-items: center; }
  .stage video, .stage .photo { object-fit: contain; max-height: calc(100vh - 210px); max-height: calc(100dvh - 210px); }
  .bar { display: flex; flex-wrap: wrap; gap: 8px; padding: 0 14px 14px; }
`;

class DeanClips extends HTMLElement {
  setConfig(config) {
    if (!['last', 'gallery', 'player'].includes(config.mode)) throw new Error('mode: last, gallery or player');
    if (config.mode !== 'player' && !SOURCES[config.source]) throw new Error('source: human, pet or favorites');
    this.config = config;
    this.shown = PAGE;
    if (!this.shadowRoot) this.attachShadow({ mode: 'open' });
    this.shadowRoot.innerHTML = `<style>${CSS}</style><div id="root"></div>`;
    this.root = this.shadowRoot.getElementById('root');
    this.key = undefined;
    if (this._hass) this.update();
  }

  set hass(hass) {
    this._hass = hass;
    if (this.config) this.update();
  }

  connectedCallback() {
    // A gallery can be old when the user comes back to the page; a player gets a new URL
    if (this.config && this.config.mode !== 'last') this.key = undefined;
    if (this._hass && this.config) this.update();
  }

  getCardSize() { return 5; }

  getGridOptions() { return { columns: 'full', rows: 'auto' }; }

  update() {
    const { mode, source } = this.config;
    let key = 'once';
    if (mode === 'last') key = LAST[source].map((e) => this._hass.states[e]?.state).join('_');
    if (mode === 'player') key = location.search;
    // The newest clip changes the gallery too
    if (mode === 'gallery' && LAST[source]) key = this._hass.states[LAST[source][1]]?.state;
    if (key === this.key) return;
    this.key = key;
    this[mode](key).catch((e) => { this.root.innerHTML = '<ha-card><div class="empty">The pictures cannot load now.</div></ha-card>'; console.error('dean-clips', e); });
  }

  go(source, name) {
    history.pushState(null, '', `${PLAYER}?source=${source}&name=${name}`);
    window.dispatchEvent(new CustomEvent('location-changed', { detail: { replace: false } }));
  }

  toast(text) {
    this.dispatchEvent(new CustomEvent('hass-notification', { detail: { message: text }, bubbles: true, composed: true }));
  }

  async run(script, data) {
    const r = await this._hass.callService('script', script, data, undefined, true, true);
    this.toast(r?.response?.text || 'No answer from Home Assistant.');
    return r?.response?.text || '';
  }

  async setSaved(set, save) {
    const text = await this.run(save ? 'camera_clip_save' : 'camera_clip_unsave', save ? { source: set.source, name: set.name } : { name: set.name });
    return save ? text.startsWith('Saved') : !text.startsWith('Removed');
  }

  saveButton(set, saved) {
    const b = document.createElement('button');
    const draw = () => {
      b.className = `act${saved ? ' on' : ''}`;
      b.innerHTML = `<ha-icon icon="mdi:star${saved ? '' : '-outline'}"></ha-icon>${saved ? 'Saved' : 'Save'}`;
      b.setAttribute('aria-pressed', saved);
    };
    b.onclick = async (ev) => {
      ev.stopPropagation();
      b.disabled = true;
      try { saved = await this.setSaved(set, !saved); } catch (e) { this.toast('Not saved: Home Assistant does not answer.'); }
      b.disabled = false;
      draw();
    };
    draw();
    return b;
  }

  async image(img, sets) {
    for (const path of sets) {
      try { img.src = await resolve(this._hass, path); return true; } catch (e) { /* the next folder */ }
    }
    return false;
  }

  async last(key) {
    const { source } = this.config;
    const p = parse(key);
    if (!p) { this.root.innerHTML = '<ha-card><div class="empty">Nothing detected yet.</div></ha-card>'; return; }
    const s = SOURCES[source];
    const [fav, all] = await Promise.all([list(this._hass, 'favorites'), list(this._hass, source)]);
    if (this.key !== key) return;
    const set = all.find((x) => x.name === p.name) || { ...p, source, dir: s.dir };
    this.root.innerHTML = `<ha-card><button class="last" aria-label="Play the clip"><img alt="${p.room}, ${time(p.at)}"><span class="play"><ha-icon icon="mdi:play"></ha-icon></span></button>
      <div class="line"><b>${p.room}</b><span>${time(p.at)}</span></div></ha-card>`;
    this.root.querySelector('.last').onclick = () => this.go(set.source, set.name);
    this.root.querySelector('.line').append(this.saveButton(set, fav.some((x) => x.name === p.name)));
    // The photo comes about 1 s after the detection
    const img = this.root.querySelector('img');
    for (let i = 0; i < 5 && this.key === key; i += 1) {
      if (await this.image(img, [`${s.dir}/${p.name}.jpg`, `${s.old}/${p.name}.jpg`])) return;
      await new Promise((r) => { setTimeout(r, 2000); });
    }
  }

  async gallery() {
    const { source } = this.config;
    const sets = await list(this._hass, source);
    const empty = source === 'favorites' ? 'No favorites yet. Tap Save under a picture.' : 'No clips yet. The cameras record only while nobody is home.';
    if (!sets.length) { this.root.innerHTML = `<ha-card><div class="empty">${empty}</div></ha-card>`; return; }
    const grid = document.createElement('div');
    grid.className = 'grid';
    const seen = new IntersectionObserver((es) => es.forEach((e) => {
      if (!e.isIntersecting) return;
      seen.unobserve(e.target);
      this.image(e.target.querySelector('img'), [e.target.dataset.photo]);
    }), { rootMargin: '300px' });
    const add = (from) => sets.slice(from, this.shown).forEach((s) => {
      const b = document.createElement('button');
      b.className = 'tile';
      b.dataset.photo = `${s.dir}/${s.name}.jpg`;
      b.innerHTML = `<img alt="">${s.mp4 ? '<ha-icon icon="mdi:play-circle"></ha-icon>' : ''}<div class="cap">${s.room} · ${time(s.at)}</div>`;
      b.setAttribute('aria-label', `${s.room}, ${time(s.at)}`);
      b.onclick = () => this.go(s.source, s.name);
      grid.append(b);
      seen.observe(b);
    });
    add(0);
    const more = document.createElement('button');
    more.className = 'act more';
    const label = () => { more.hidden = this.shown >= sets.length; more.textContent = `Show more (${Math.max(sets.length - this.shown, 0)})`; };
    more.onclick = () => { const n = this.shown; this.shown += PAGE; add(n); label(); };
    label();
    this.root.replaceChildren(grid, more);
  }

  async player() {
    const q = new URLSearchParams(location.search);
    const source = SOURCES[q.get('source')] ? q.get('source') : 'pet';
    // An old photo is in the same list as the new ones of its kind
    const kind = { pets: 'pet', intruders: 'human' }[source] || source;
    const [sets, fav] = await Promise.all([list(this._hass, kind), list(this._hass, 'favorites')]);
    const start = q.get('name') ? sets.findIndex((s) => s.name === q.get('name')) : 0;
    if (!sets.length || start < 0) { this.root.innerHTML = '<ha-card><div class="empty">This clip does not exist any more.</div></ha-card>'; return; }
    await this.show(sets, start, new Set(fav.map((f) => f.name)), kind);
  }

  async show(sets, i, fav, kind) {
    const s = sets[i];
    const turn = this.turn = (this.turn || 0) + 1;
    const get = (ext) => resolve(this._hass, `${s.dir}/${s.name}.${ext}`).catch(() => null);
    const [photo, clip] = await Promise.all([s.jpg ? get('jpg') : null, s.mp4 ? get('mp4') : null]);
    if (turn !== this.turn) return;
    const card = document.createElement('ha-card');
    card.innerHTML = `<div class="stage"></div><div class="line"><b>${s.room}</b><span>${time(s.at)}</span></div><div class="bar"></div>`;
    const stage = card.querySelector('.stage');
    if (clip) {
      const v = document.createElement('video');
      Object.assign(v, { src: clip, controls: true, autoplay: true, muted: true, playsInline: true });
      if (photo) v.poster = photo;
      stage.append(v);
    } else {
      const img = document.createElement('img');
      Object.assign(img, { className: 'photo', alt: `${s.room}, ${time(s.at)}` });
      if (photo) img.src = photo;
      stage.append(img);
      // The clip is ready about 20 s after the detection
      const fresh = s.source === kind && Date.now() - s.at < 120000;
      card.querySelector('span').textContent += fresh ? ' · The clip is ready in a moment' : ' · Photo only, no clip';
      if (fresh) setTimeout(() => { if (turn === this.turn && this.isConnected) { this.key = undefined; this.update(); } }, 5000);
    }
    const bar = card.querySelector('.bar');
    const act = (icon, text, run, off) => {
      const b = document.createElement('button');
      b.className = 'act';
      b.innerHTML = `<ha-icon icon="${icon}"></ha-icon>${text}`;
      b.disabled = off;
      b.onclick = run;
      bar.append(b);
    };
    act('mdi:chevron-left', 'Older', () => this.show(sets, i + 1, fav, kind), i + 1 >= sets.length);
    act('mdi:chevron-right', 'Newer', () => this.show(sets, i - 1, fav, kind), i === 0);
    if (kind === 'favorites') {
      act('mdi:star-off-outline', 'Remove', async () => {
        if (!window.confirm('Remove this from Favorites?')) return;
        if (await this.setSaved(s, false)) return;
        sets.splice(i, 1);
        if (sets.length) this.show(sets, Math.min(i, sets.length - 1), fav, kind); else history.back();
      }, false);
    } else bar.append(this.saveButton(s, fav.has(s.name)));
    if (clip || photo) {
      const a = document.createElement('a');
      a.className = 'act';
      a.href = clip || photo;
      a.download = `${s.name}.${clip ? 'mp4' : 'jpg'}`;
      a.innerHTML = '<ha-icon icon="mdi:download"></ha-icon>Download';
      bar.append(a);
    }
    this.root.replaceChildren(card);
  }
}

if (!customElements.get('dean-clips')) customElements.define('dean-clips', DeanClips);
