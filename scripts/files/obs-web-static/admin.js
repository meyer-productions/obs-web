(() => {
  'use strict';
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const OW = window.OBSWEB;
  const T = OW.t;  // texts are written in English here, i18n.js translates them
  const ask = (s) => window.confirm(T(s));
  let me = null;

  OW.apply(document.body);
  OW.switcher($('#lang'));

  const api = async (path, body) => {
    const r = await fetch('/obs-web/api/' + path, body === undefined ? { cache: 'no-store' } : {
      method: 'POST', cache: 'no-store',
      headers: { 'Content-Type': 'application/json', 'X-OBS-Web': '1' },
      body: JSON.stringify(body),
    });
    const data = await r.json().catch(() => ({}));
    if (r.status === 401) {  // session expired -> login page (whole window, not only the dialog)
      window.top.location.href = '/obs-web/login?next=' + encodeURIComponent('/');
      throw new Error('Not signed in');
    }
    if (!r.ok) throw new Error(data.error || ('HTTP ' + r.status));
    return data;
  };
  const msg = (el, text, cls) => { el.textContent = T(text); el.className = 'msg ' + (cls || ''); };
  const reloadSoon = (ms = 2500) => setTimeout(() => window.top.location.reload(), ms);
  const pwCheck = (a, b) => {
    if (a.length < 8) return 'The password needs at least 8 characters.';
    if (a !== b) return 'The passwords do not match.';
    return '';
  };
  const roleOptions = (sel, current) => {
    sel.textContent = '';
    for (const [k, label] of Object.entries(me.roles)) {
      const o = document.createElement('option'); o.value = k; o.textContent = T(label);
      if (k === current) o.selected = true;
      sel.append(o);
    }
  };

  // ------------------------------------------------------------------ who am I
  async function loadMe() {
    me = await api('me');
    $('#who').textContent = T(me.protected
      ? `Signed in as ${me.user} · ${me.role_label}`
      : 'Protection off – everybody on the network has full rights');
    $$('[data-role]').forEach((s) => { s.hidden = !s.dataset.role.split(' ').includes(me.role); });
    $('[data-self]').hidden = !me.protected;
    $('#logout').hidden = !me.protected;
    if (me.role === 'admin') {
      roleOptions($('#addForm select[name=role]'), 'admin');
      await loadUsers();
      await loadNetwork();
      await loadBranding();
      loadUpdate();
    }
  }

  // ------------------------------------------------------------------ protection + users (admin)
  function renderProtection(prot, users) {
    $$('input[name=prot]').forEach((r) => { r.checked = (r.value === 'on') === prot; });
    const admins = users.filter((u) => u.role === 'admin').length;
    $('#protHint').textContent = T(prot
      ? 'On: sign-in through the login page, rights according to the role.'
      : (admins ? 'Off: everybody on the network can operate OBS without signing in.'
        : 'Off. Create an administrator first to switch it on.'));
    $('input[name=prot][value=on]').disabled = !admins && !prot;
  }

  function renderUsers(data) {
    const tb = $('#users tbody');
    tb.textContent = '';
    $('#noUsers').hidden = data.users.length > 0;
    $('#users').hidden = data.users.length === 0;
    if (!data.users.length) $('#addBox').open = true;
    const nameField = $('#addForm').elements.namedItem('name');
    if (!data.users.length && !nameField.value) nameField.value = 'admin';
    for (const u of data.users) {
      const tr = $('#userRow').content.firstElementChild.cloneNode(true);
      $('.name', tr).textContent = u.name + (me.protected && u.name === me.user ? T(' (you)') : '');
      const sel = $('.role', tr);
      roleOptions(sel, u.role);
      sel.addEventListener('change', () => change({ action: 'role', name: u.name, role: sel.value }, () => { sel.value = u.role; }));
      $('.pw', tr).addEventListener('click', () => {
        const a = prompt(T(`New password for ${u.name} (at least 8 characters):`));
        if (a === null) return;
        const b = prompt(T('Repeat the password:'));
        if (b === null) return;
        const err = pwCheck(a, b);
        if (err) { alert(T(err)); return; }
        change({ action: 'password', name: u.name, password: a });
      });
      const del = $('.del', tr);
      if (me.protected && u.name === me.user) del.disabled = true;
      del.addEventListener('click', () => {
        if (ask(`Delete user “${u.name}”?`)) change({ action: 'delete', name: u.name });
      });
      tb.append(tr);
    }
    renderProtection(data.protected, data.users);
  }

  async function loadUsers() { renderUsers(await api('users')); }

  async function change(body, onError) {
    try {
      const d = await api('users', body);
      renderUsers(d);
      if (body.action === 'password' && me.protected && body.name === me.user) alert(T('Password changed. Other devices using this account were signed out.'));
    } catch (e) {
      alert(T(e.message));
      if (onError) onError();
    }
  }

  $$('input[name=prot]').forEach((r) => r.addEventListener('change', async () => {
    const enabled = r.value === 'on';
    const out = $('#protMsg');
    if (enabled && !ask('Switch access protection on? The login page appears afterwards.')) {
      return loadUsers();
    }
    try {
      await api('protection', { enabled });
      msg(out, enabled ? 'Switched on – please sign in …' : 'Switched off.', 'ok');
      reloadSoon();
    } catch (e) {
      msg(out, e.message, 'err');
      loadUsers();
    }
  }));

  $('#addForm').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const f = ev.target; const out = $('#addMsg');
    const err = pwCheck(f.password.value, f.password2.value);
    if (err) return msg(out, err, 'err');
    try {
      const d = await api('users', { action: 'add', name: f.elements.namedItem('name').value.trim(), role: f.role.value, password: f.password.value });
      f.reset(); roleOptions(f.role, 'operator');
      msg(out, 'User created.', 'ok');
      renderUsers(d);
    } catch (e) { msg(out, e.message, 'err'); }
  });

  // ------------------------------------------------------------------ branding (admin)
  const BRAND_DEFAULT = { wordmark: 'meyer.productions', description: '', link: 'https://meyer.productions/' };
  const brandForm = $('#brandForm');
  const fillBrand = (b) => {
    brandForm.wordmark.value = b.wordmark || '';
    brandForm.description.value = b.description || '';
    brandForm.link.value = b.link || '';
  };
  async function loadBranding() { fillBrand(await api('branding')); }

  brandForm.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const out = $('#brandMsg');
    try {
      const d = await api('branding', {
        wordmark: brandForm.wordmark.value, description: brandForm.description.value, link: brandForm.link.value,
      });
      fillBrand(d.branding);
      msg(out, 'Saved. Sidebar and login page show it on the next load.', 'ok');
      // update the wordmark in the sidebar right away
      try {
        const a = window.top.document.querySelector('.obsweb_brand');
        if (a) { a.textContent = d.branding.wordmark; if (d.branding.link) a.href = d.branding.link; else a.removeAttribute('href'); }
      } catch (e) { /* different origin – not the case here */ }
    } catch (e) { msg(out, e.message, 'err'); }
  });
  $('#brandReset').addEventListener('click', () => { fillBrand(BRAND_DEFAULT); msg($('#brandMsg'), 'Defaults filled in – press “Save” to apply them.', 'info'); });

  // ------------------------------------------------------------------ network (admin)
  const netForm = $('#netForm');
  let netFilled = false; let netDeadline = 0; let netWasPending = false; let netTimer = null;
  const mmss = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
  const netMode = () => (netForm.querySelector('input[name=mode]:checked') || {}).value;
  const netToggle = () => { $('#netStatic').hidden = netMode() !== 'static'; };
  netForm.querySelectorAll('input[name=mode]').forEach((r) => r.addEventListener('change', netToggle));

  function fillNet(n) {
    const c = n.configured;
    const lv = n.live.addresses[0] || '';
    netForm.querySelector(`input[name=mode][value=${c.mode}]`).checked = true;
    const [lip, lpre] = lv.split('/');
    const pre = c.mode === 'static' ? c.prefix : Number(lpre || 24);
    netForm.address.value = c.address || lip || '';
    netForm.prefix.value = n.masks[pre] || pre;
    netForm.gateway.value = c.gateway || n.live.gateway || '';
    netForm.dns1.value = c.dns[0] || '';
    netForm.dns2.value = c.dns[1] || '';
    netForm.search.value = c.search || '';
    netToggle();
  }

  function renderNet(n) {
    const c = n.configured;
    const rows = [
      ['Address assignment', c.mode === 'static' ? 'static (OBS-Web)' : 'DHCP'],
      ['Address', n.live.addresses.join(', ') || '–'],
      ['Gateway', n.live.gateway || '–'],
      ['DNS', c.dns.join(', ') || '–'],
      ['MAC', n.live.mac || '–'],
    ];
    const tb = $('#netLive tbody'); tb.textContent = '';
    for (const [k, v] of rows) {
      const tr = document.createElement('tr');
      const a = document.createElement('td'); a.textContent = T(k);
      const b = document.createElement('td'); b.textContent = T(v);
      tr.append(a, b); tb.append(tr);
    }
    if (!netFilled) { fillNet(n); netFilled = true; }

    const p = n.pending; const box = $('#netPending');
    box.hidden = !p;
    netForm.querySelector('button[type=submit]').disabled = !!p;
    if (!p) {
      if (netWasPending) { msg($('#netMsg'), 'No pending change any more (confirmed or reverted).', 'info'); netFilled = false; fillNet(n); netFilled = true; }
      netWasPending = false; netDeadline = 0;
      return;
    }
    netWasPending = true;
    netDeadline = Date.now() + p.remaining * 1000;
    $('#netConfirm').hidden = !p.here;
    const t = $('#netPendingText'); t.textContent = '';
    if (p.here) {
      t.append(T('You are connected through the new address – it works. Finish with “Keep settings”. '));
    } else if (p.targets.length) {
      t.append(T('Open the new address and confirm there (accept the certificate warning, sign in if asked): '));
      p.targets.forEach((ip, i) => {
        const a = document.createElement('a'); a.href = `https://${ip}/obs-web/`; a.target = '_top'; a.rel = 'noopener';
        a.textContent = `https://${ip}/`; if (i) t.append(', '); t.append(a);
      });
      t.append('. ');
    } else {
      t.append(T(p.new.mode === 'dhcp' ? 'Waiting for an address from the DHCP server … ' : 'Setting up the new address … '));
    }
    const cd = document.createElement('span'); cd.id = 'netCountdown'; t.append(cd);
    tickNet();
  }

  function tickNet() {
    const cd = $('#netCountdown');
    if (!cd || !netDeadline) return;
    const s = Math.max(0, Math.round((netDeadline - Date.now()) / 1000));
    cd.textContent = T(s ? `Automatic return to the previous settings in ${mmss(s)}.` : 'Restoring the previous settings …');
  }
  setInterval(tickNet, 1000);

  async function loadNetwork() {
    try {
      renderNet(await api('network'));
    } catch (e) {
      const tb = $('#netLive tbody'); tb.textContent = '';
      const tr = document.createElement('tr'); const td = document.createElement('td');
      td.className = 'bad'; td.textContent = T('Network not available: ' + e.message); tr.append(td); tb.append(tr);
    }
    clearTimeout(netTimer);
    netTimer = setTimeout(loadNetwork, netWasPending ? 3000 : 15000);
  }

  netForm.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const out = $('#netMsg');
    const body = netMode() === 'static'
      ? { mode: 'static', address: netForm.address.value, prefix: netForm.prefix.value, gateway: netForm.gateway.value,
        dns: [netForm.dns1.value, netForm.dns2.value], search: netForm.search.value }
      : { mode: 'dhcp' };
    const text = body.mode === 'static'
      ? `Switch the network to ${body.address}?\n\nThe previous address stays active for another 3 minutes. Without confirmation through the new address the old settings are restored automatically.`
      : 'Switch the network to DHCP?\n\nThe DHCP server assigns the new address. The previous address stays active for another 3 minutes.';
    if (!ask(text)) return;
    try {
      msg(out, 'Checking and applying …', 'info');
      const d = await api('network', body);
      msg(out, '', '');
      renderNet(d.network);
      clearTimeout(netTimer); netTimer = setTimeout(loadNetwork, 3000);
    } catch (e) { msg(out, e.message, 'err'); }
  });

  $('#netConfirm').addEventListener('click', async () => {
    try {
      const d = await api('network-confirm', {});
      netWasPending = false; renderNet(d.network);
      msg($('#netMsg'), 'New network settings saved.', 'ok');
    } catch (e) { msg($('#netPendingMsg'), e.message, 'err'); }
  });
  $('#netRevert').addEventListener('click', async () => {
    if (!ask('Restore the previous network settings now?')) return;
    try {
      const d = await api('network-revert', {});
      netWasPending = false; netFilled = false; renderNet(d.network);
      msg($('#netMsg'), 'Previous settings restored.', 'ok');
    } catch (e) { msg($('#netPendingMsg'), e.message, 'err'); }
  });

  // ------------------------------------------------------------------ updates (admin)
  let updRunning = false; let updTimer = null;
  function renderUpdate(u) {
    const p = u.progress; const was = updRunning;
    updRunning = p.state === 'running';
    const tb = $('#updInfo tbody'); tb.textContent = '';
    const latest = u.check_error || (u.latest + (u.newer ? '' : ' · up to date'));
    for (const [k, v, cls] of [
      ['Installed version', u.installed || 'unknown'],
      ['Latest version', latest, u.check_error ? 'bad' : (u.newer ? 'new' : 'good')],
      ...(p.finished ? [['Last update', new Date(p.finished * 1000).toLocaleString(OW.lang === 'de' ? 'de-CH' : 'en-GB', { dateStyle: 'medium', timeStyle: 'short' })]] : []),
    ]) {
      const tr = document.createElement('tr');
      const a = document.createElement('td'); a.textContent = T(k);
      const b = document.createElement('td'); b.textContent = T(v); if (cls) b.className = cls;
      tr.append(a, b); tb.append(tr);
    }
    $('#updBox').hidden = !updRunning;
    $('#updStep').textContent = updRunning ? T(p.step) : '';
    $('#updRun').disabled = updRunning;
    $('#updRun').classList.toggle('primary', u.newer);
    $('#updCheck').disabled = updRunning;
    const notes = $('#updNotes'); notes.hidden = !u.notes; if (u.notes) notes.href = u.notes;
    if (p.state === 'failed') msg($('#updMsg'), 'Update failed: ' + p.error, 'err');
    else if (was && p.state === 'ok') {
      msg($('#updMsg'), 'Update finished, the page reloads …', 'ok');
      reloadSoon(4000);
    } else if (updRunning) msg($('#updMsg'), '', '');
    clearTimeout(updTimer);
    if (updRunning) updTimer = setTimeout(loadUpdate, 2000);
  }
  async function loadUpdate() {
    try { renderUpdate(await api('update')); } catch (e) {
      // during an update the panel itself restarts: keep asking
      if (updRunning) { clearTimeout(updTimer); updTimer = setTimeout(loadUpdate, 2000); } else msg($('#updMsg'), e.message, 'err');
    }
  }
  $('#updCheck').addEventListener('click', async () => {
    msg($('#updMsg'), 'Checking …', 'info');
    try { const u = await api('update-check', {}); msg($('#updMsg'), '', ''); renderUpdate(u); } catch (e) { msg($('#updMsg'), e.message, 'err'); }
  });
  $('#updRun').addEventListener('click', async () => {
    if (!ask('Update now?\n\nOBS restarts: NDI outputs, streams and recordings are interrupted. Do not do this during an event.')) return;
    $('#updRun').disabled = true;
    try { renderUpdate(await api('update', {})); } catch (e) { msg($('#updMsg'), e.message, 'err'); $('#updRun').disabled = false; }
  });

  // ------------------------------------------------------------------ own password
  $('#myForm').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const f = ev.target; const out = $('#myMsg');
    const err = pwCheck(f.password.value, f.password2.value);
    if (err) return msg(out, err, 'err');
    try {
      await api('my-password', { password: f.password.value });
      f.reset();
      msg(out, 'Password changed. Other devices using this account were signed out.', 'ok');
    } catch (e) { msg(out, e.message, 'err'); }
  });

  // ------------------------------------------------------------------ status
  function renderStatus(s) {
    const tb = $('#status tbody');
    tb.textContent = '';
    for (const [k, v] of s.rows) {
      const tr = document.createElement('tr');
      const a = document.createElement('td'); a.textContent = T(k);
      const label = { active: 'running', inactive: 'stopped', failed: 'error', activating: 'starting …', deactivating: 'stopping …' }[v] || v;
      const b = document.createElement('td'); b.textContent = T(label);
      if (/^(active|loaded)/.test(v)) b.className = 'good';
      else if (/^(inactive|failed|NOT)/.test(v)) b.className = 'bad';
      tr.append(a, b); tb.append(tr);
    }
    $('#urls').textContent = s.urls.length ? T('Reachable at: ' + s.urls.join('  ·  ')) : '';
  }
  const loadStatus = () => api('status').then(renderStatus).catch((e) => {
    const tb = $('#status tbody'); tb.textContent = '';
    const tr = document.createElement('tr'); const td = document.createElement('td');
    td.className = 'bad'; td.textContent = T('Status not available: ' + e.message); tr.append(td); tb.append(tr);
  });

  // ------------------------------------------------------------------ OBS
  $('#restart').addEventListener('click', async () => {
    if (!ask('Restart OBS now?')) return;
    const out = $('#obsMsg'); $('#restart').disabled = true;
    try {
      await api('restart-obs', {});
      msg(out, 'OBS is restarting …', 'info');
      setTimeout(() => { msg(out, '', ''); $('#restart').disabled = false; loadStatus(); }, 9000);
    } catch (e) { msg(out, e.message, 'err'); $('#restart').disabled = false; }
  });

  // close button / Escape: only inside the dialog of the KasmVNC page
  const embedded = window.parent !== window;
  const closeDialog = () => window.parent.postMessage({ type: 'obsweb:close' }, location.origin);
  $('#close').hidden = !embedded;
  $('#close').addEventListener('click', closeDialog);
  document.addEventListener('keydown', (e) => { if (embedded && e.key === 'Escape') closeDialog(); });

  $('#logout').addEventListener('click', async () => {
    await api('logout', {}).catch(() => {});
    window.top.location.href = '/obs-web/login';
  });

  loadMe().catch((e) => { $('#who').textContent = T('Error: ' + e.message); });
  loadStatus();
  setInterval(loadStatus, 15000);
})();
