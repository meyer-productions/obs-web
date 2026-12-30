#!/usr/bin/env python3
"""Runs the real OBS-Web panel on this computer with invented data - no container, OBS or Proxmox needed.

  pip install bcrypt
  python tools/demo_server.py            ->  http://localhost:8445/   (user "admin", password "demo-demo")
  python tools/demo_server.py --open     ->  same, access protection off

The page behind the panel is a drawing; login, users, roles, branding and the network form are the
original code. Nothing is applied to this computer, all changes are gone when the demo ends.
"""
import importlib.util
import os
import sys
import tempfile
import time
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
FILES = os.path.join(HERE, '..', 'scripts', 'files')
sys.path.insert(0, FILES)
import obswebauth as A  # noqa: E402
import obswebnet as N  # noqa: E402
import obswebupdate as U  # noqa: E402

spec = importlib.util.spec_from_file_location('obs_web_admin', os.path.join(FILES, 'obs-web-admin.py'))
W = importlib.util.module_from_spec(spec)

TMP = tempfile.TemporaryDirectory(prefix='obs-web-demo-')
A.CONF_DIR = TMP.name
A.ACCESS = os.path.join(TMP.name, 'access.json')
A.LEGACY_ENV = os.path.join(TMP.name, 'none.env')
A.apply = lambda cfg: None

# ---- network: kept in memory instead of systemd-networkd
NET = {'cfg': {'mode': 'dhcp', 'address': '', 'prefix': 24, 'gateway': '', 'dns': ['192.168.1.1'], 'search': ''},
       'pending': None}


def net_live():
    cfg = NET['cfg']
    if cfg['mode'] == 'static':
        return {'addresses': [f"{cfg['address']}/{cfg['prefix']}"], 'dynamic': [], 'gateway': cfg['gateway'],
                'mac': '02:00:00:00:00:50'}
    return {'addresses': ['192.168.1.50/24'], 'dynamic': ['192.168.1.50'], 'gateway': '192.168.1.1',
            'mac': '02:00:00:00:00:50'}


def net_start(new, _host):
    if NET['pending']:
        raise N.NetError('A change is already waiting for confirmation.')
    if N.same(new, NET['cfg']):
        raise N.NetError('No change compared to the current settings.')
    keep = net_live()['addresses'][0]
    NET['pending'] = {'deadline': time.time() + N.CONFIRM_SECONDS, 'new': new, 'keep': keep, 'started': time.time()}
    return keep


def net_pending():
    p = NET['pending']
    if p and time.time() > p['deadline']:
        NET['pending'] = p = None
    return p


def net_confirm(_host):
    raise N.NetError('Please confirm through the new address – that proves it works.')


def net_revert(_reason=''):
    had, NET['pending'] = bool(NET['pending']), None
    return had


N.live, N.configured, N.pending = net_live, lambda: dict(NET['cfg']), net_pending
N.start_change, N.confirm, N.revert, N.activate = net_start, net_confirm, net_revert, lambda: None

# ---- updates: nothing is downloaded, the steps only pass by
UPD = {'installed': '1.1.0', 'latest': '1.2.0', 'started': 0, 'finished': 0}
STEPS = ('Backing up scenes and settings …', 'Downloading OBS-Web …', 'Installing OBS-Web and system updates …',
         'Updating OBS and the NDI plugin …', 'Restarting OBS …')
STEP_SECONDS = float(os.environ.get('DEMO_STEP', '3'))


def upd_state(force=False):
    p = {}
    if UPD['started']:
        n = int((time.time() - UPD['started']) / STEP_SECONDS)
        if n < len(STEPS):
            p = {'state': 'running', 'step': STEPS[n], 'started': UPD['started']}
        else:
            UPD.update(installed=UPD['latest'], finished=time.time(), started=0)
    if not p and UPD['finished']:
        p = {'state': 'ok', 'to': UPD['installed'], 'finished': UPD['finished']}
    return {'installed': UPD['installed'], 'latest': UPD['latest'], 'checked': time.time(), 'check_error': '',
            'newer': U.parse(UPD['latest']) > U.parse(UPD['installed']),
            'notes': f'https://github.com/{U.REPO}/releases', 'progress': p}


def upd_start():
    if UPD['started']:
        raise U.UpdateError('An update is already running.')
    UPD['started'] = time.time()


U.state, U.start = upd_state, upd_start

spec.loader.exec_module(W)
W.SESSIONS.path = os.path.join(TMP.name, 'sessions.json')
W.SESSIONS.data = {}
W.BRANDING_FILE = os.path.join(TMP.name, 'branding.json')

ROWS = [['KasmVNC', 'active'], ['OBS', 'active'], ['Caddy', 'active'], ['Admin panel', 'active'], ['Avahi', 'active'],
        ['GPU', '/dev/dri/renderD128'], ['Renderer', 'Intel UHD Graphics 630'], ['OBS-Web version', '1.1.0'],
        ['NDI plugin', 'loaded (full NDI features)'],
        ['NDI output', 'OBS-WEB (Program)'], ['NDI sources', '4 on the network'], ['Network', 'DHCP']]
W.later = lambda *a, **k: None  # no OBS restart, no network change on this computer
W.status = lambda: {'rows': ROWS, 'urls': ['https://192.168.1.50/', 'https://obs-web.local/']}


class Demo(W.Handler):
    def do_GET(self):
        path = self.path.split('?', 1)[0]
        if path in ('/', '/studio.css'):
            if path == '/' and self._who()[2] is None:
                return self._redirect('/obs-web/login?next=%2F')
            name = 'studio.html' if path == '/' else 'studio.css'
            with open(os.path.join(HERE, 'demo', name), 'rb') as f:
                return self._send(200, f.read(), W.TYPES[os.path.splitext(name)[1]])
        return super().do_GET()


def main():
    cfg = A.load()
    for name, role in (('admin', 'admin'), ('studio', 'operator'), ('stage', 'viewer')):
        A.add_user(cfg, name, role, 'demo-demo')
    A.set_enabled(cfg, '--open' not in sys.argv)
    A.save(cfg)
    port = int(os.environ.get('PORT', '8445'))
    print(f'OBS-Web demo: http://localhost:{port}/  (user admin, password demo-demo)', flush=True)
    ThreadingHTTPServer(('127.0.0.1', port), Demo).serve_forever()


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        pass
