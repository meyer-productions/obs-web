(() => {
  'use strict';
  const OW = window.OBSWEB;
  const T = OW.t;
  const form = document.getElementById('login');
  const err = document.getElementById('error');
  const btn = document.getElementById('submit');
  const eye = document.getElementById('eye');
  const next = new URLSearchParams(location.search).get('next') || '/';

  const show = (text) => { err.textContent = T(text); err.hidden = !text; };

  OW.apply(document.body);
  OW.switcher(document.getElementById('lang'));

  // wordmark + description from the OBS-Web settings ("Branding")
  fetch('/obs-web/api/branding', { cache: 'no-store' })
    .then((r) => (r.ok ? r.json() : null))
    .then((b) => {
      if (!b) return;
      if (b.wordmark) document.getElementById('brand').textContent = b.wordmark;
      if (b.description) document.getElementById('desc').textContent = b.description;
      document.title = T('OBS-Web – Sign in') + (b.description ? ' · ' + b.description : '');
    })
    .catch(() => {});

  eye.addEventListener('click', () => {
    const on = form.password.type === 'password';
    form.password.type = on ? 'text' : 'password';
    eye.setAttribute('aria-pressed', String(on));
    eye.title = T(on ? 'Hide password' : 'Show password');
    form.password.focus();
  });

  form.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const user = form.user.value.trim();
    const password = form.password.value;
    if (!user || !password) return show('Please enter username and password.');
    show('');
    btn.disabled = true;
    btn.textContent = T('Signing in …');
    try {
      const r = await fetch('/obs-web/api/login', {
        method: 'POST', cache: 'no-store', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-OBS-Web': '1' },
        body: JSON.stringify({ user, password, remember: form.remember.checked, next }),
      });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(d.error || 'Sign-in failed.');
      location.replace(d.next || '/');
    } catch (e) {
      show(e.message);
      form.password.select();
      btn.disabled = false;
      btn.textContent = T('Sign in');
    }
  });
  btn.disabled = false; // only now: a native submit would not sign in
})();
