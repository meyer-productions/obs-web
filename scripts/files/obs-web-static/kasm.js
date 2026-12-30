/* OBS-Web additions to the KasmVNC client (loaded via /obs-web/kasm.js):
   - sidebar button "Settings" -> OBS-Web dialog (access, users, status, restart OBS)
   - hides "Fullscreen" (fallback for browsers without :has()), meyer.productions brand instead of the Kasm logo
   - tab title "OBS-Web" and own favicon */
(() => {
  'use strict';
  const TITLE = 'OBS-Web';
  const OW = window.OBSWEB || { t: (s) => s, refresh() {} };  // i18n.js
  const T = OW.t;

  function ensureTitle() {
    if (document.title !== TITLE) document.title = TITLE;
  }

  function favicon() {
    document.querySelectorAll('link[rel~="icon"], link[rel="apple-touch-icon"]').forEach((l) => l.remove());
    const l = document.createElement('link');
    l.rel = 'icon'; l.type = 'image/svg+xml'; l.href = '/obs-web/icon.svg';
    document.head.appendChild(l);
  }

  // sidebar text that follows a language change in the settings dialog
  function label(text) {
    const n = document.createTextNode(' ' + T(text));
    window.addEventListener('storage', (e) => {
      if (e.key === 'obsweb_lang') { OW.refresh(); n.data = ' ' + T(text); }
    });
    return n;
  }

  function modal() {
    let m = document.getElementById('obsweb_modal');
    if (m) return m;
    m = document.createElement('div');
    m.id = 'obsweb_modal';
    m.innerHTML = '<div id="obsweb_dialog" role="dialog" aria-modal="true"></div>';
    m.firstElementChild.setAttribute('aria-label', T('OBS-Web settings'));
    document.body.appendChild(m);
    const close = () => {
      m.classList.remove('open');
      const f = m.querySelector('iframe'); if (f) f.remove();
    };
    // close: "×" in the panel header (message from the iframe), Escape, click next to the dialog
    window.addEventListener('message', (e) => {
      if (e.origin === location.origin && e.data && e.data.type === 'obsweb:close') close();
    });
    m.addEventListener('mousedown', (e) => { if (e.target === m) close(); });
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && m.classList.contains('open')) close(); }, true);
    return m;
  }

  function openSettings() {
    const m = modal();
    if (!m.querySelector('iframe')) {
      const f = document.createElement('iframe');
      f.src = '/obs-web/';
      f.title = T('OBS-Web settings');
      m.querySelector('#obsweb_dialog').appendChild(f);
      f.addEventListener('load', () => f.focus());
    }
    m.classList.add('open');
  }

  function brand() {
    document.querySelectorAll('#noVNC_control_bar .noVNC_logo').forEach((h) => {
      if (h.querySelector('.obsweb_brand')) return;
      const a = document.createElement('a');
      a.className = 'obsweb_brand'; a.href = 'https://meyer.productions/'; a.target = '_blank'; a.rel = 'noopener';
      a.title = 'meyer.productions';
      a.textContent = 'meyer.productions';  // wordmark as on meyer.productions (Montserrat 500)
      h.appendChild(a);
      // wordmark / link from the OBS-Web settings ("Branding")
      fetch('/obs-web/api/branding', { cache: 'no-store' })
        .then((r) => (r.ok ? r.json() : null))
        .then((b) => {
          if (!b) return;
          if (b.wordmark) { a.textContent = b.wordmark; a.title = b.description || b.wordmark; }
          if (b.link) a.href = b.link; else { a.removeAttribute('href'); a.style.cursor = 'default'; }
        })
        .catch(() => {});
    });
  }

  // "Sign out" below "Settings" – only while access protection is on
  function addLogout(after) {
    fetch('/obs-web/api/me', { cache: 'no-store', credentials: 'same-origin' })
      .then((r) => (r.ok ? r.json() : null))
      .then((me) => {
        if (!me || !me.protected || document.getElementById('obsweb_logout')) return;
        const div = document.createElement('div');
        div.className = 'noVNC_button_div';
        const btn = document.createElement('input');
        btn.type = 'image'; btn.id = 'obsweb_logout'; btn.className = 'noVNC_button';
        btn.alt = T('Sign out'); btn.title = T('Sign out (' + me.user + ')'); btn.src = '/obs-web/logout.svg';
        btn.style.width = after.querySelector('input').style.width || '';
        btn.style.height = after.querySelector('input').style.height || '';
        const go = async (e) => {
          e.preventDefault(); e.stopPropagation();
          await fetch('/obs-web/api/logout', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-OBS-Web': '1' }, body: '{}' }).catch(() => {});
          location.href = '/obs-web/login';
        };
        btn.addEventListener('click', go);
        div.append(btn, label('Sign out'));
        div.addEventListener('click', (e) => { if (e.target === div) go(e); });
        after.parentNode.insertBefore(div, after.nextSibling);
      })
      .catch(() => {});
  }

  function addButton() {
    if (document.getElementById('obsweb_button')) return true;
    const settings = document.getElementById('noVNC_settings_button');
    if (!settings) return false;
    const anchor = settings.closest('.noVNC_button_div');
    const div = document.createElement('div');
    div.className = 'noVNC_button_div';
    const btn = document.createElement('input');
    btn.type = 'image'; btn.id = 'obsweb_button'; btn.className = 'noVNC_button';
    btn.alt = T('Settings'); btn.title = T('Settings (access, users, status)'); btn.src = '/obs-web/icon.svg';
    const cs = getComputedStyle(settings);
    if (parseFloat(cs.width) > 0) { btn.style.width = cs.width; btn.style.height = cs.height; }
    btn.addEventListener('click', (e) => { e.preventDefault(); e.stopPropagation(); openSettings(); });
    div.append(btn, label('Settings'));
    div.addEventListener('click', (e) => { if (e.target === div) openSettings(); });
    anchor.parentNode.insertBefore(div, anchor);
    addLogout(div);

    // fallback for browsers without :has() – same list as in kasm.css
    ['noVNC_fullscreen_button', 'noVNC_toggle_extra_keys_button', 'noVNC_keyboard_button',
      'noVNC_game_mode_button', 'noVNC_displays_button'].forEach((id) => {
      const el = document.getElementById(id);
      if (el && el.closest('.noVNC_button_div')) el.closest('.noVNC_button_div').style.display = 'none';
    });
    anchor.style.display = 'none';  // Kasm settings
    brand();
    return true;
  }

  function init() {
    favicon();
    ensureTitle();
    const t = document.querySelector('title');
    if (t) new MutationObserver(ensureTitle).observe(t, { childList: true, characterData: true, subtree: true });
    if (!addButton()) {
      const obs = new MutationObserver(() => { if (addButton()) obs.disconnect(); });
      obs.observe(document.body, { childList: true, subtree: true });
    }
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
