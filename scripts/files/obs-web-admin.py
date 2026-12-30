#!/usr/bin/env python3
"""OBS-Web panel backend (127.0.0.1:8445, reached through Caddy at /obs-web/).

  /obs-web/login              own login page (instead of the browser's Basic-Auth dialog)
  /obs-web/api/auth-check     asked by Caddy (forward_auth) for every request while protection is on
  /obs-web/                   panel inside the KasmVNC client (sidebar button "Settings")

Panel functions by role
  - everybody:  status, own password, log out
  - operator:   + restart OBS
  - admin:      + access protection on/off, users and roles, branding, network (DHCP / static IPv4),
                updates (only on request, never automatic)

Security
  - listens on localhost only
  - sessions: random token in an HttpOnly/Secure/SameSite cookie, only its SHA-256 is stored
    (/var/lib/obs-web/sessions.json, survives restarts); 12 h idle timeout, 30 days with "stay logged in";
    a session is bound to the user's current password hash: new password or re-created account (panel or
    console) = all older sessions of that user are invalid
  - login brute-force protection: 5 failures within 5 minutes -> 60 s lock (per client IP)
  - the panel resolves the user from its own session cookie (no trust in forwarded headers)
  - state-changing requests need "X-OBS-Web: 1" and a same-origin Origin (CSRF protection)
"""
import hashlib
import json
import os
import secrets
import subprocess
import sys
import threading
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import obswebauth as A  # noqa: E402
import obswebnet as N  # noqa: E402
import obswebupdate as U  # noqa: E402

LISTEN = ('127.0.0.1', 8445)
STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'obs-web-static')
SESSIONS_FILE = '/var/lib/obs-web/sessions.json'
BRANDING_FILE = '/etc/obs-web/branding.json'
BRANDING_DEFAULT = {'wordmark': 'meyer.productions', 'description': '', 'link': 'https://meyer.productions/'}
COOKIE = 'obsweb_session'
TTL_IDLE = 12 * 3600
TTL_REMEMBER = 30 * 24 * 3600
LOCK = threading.Lock()
TYPES = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
         '.css': 'text/css; charset=utf-8', '.svg': 'image/svg+xml', '.woff2': 'font/woff2'}
CAN = {'restart': {'admin', 'operator'}, 'manage': {'admin'}}


# =========================================================================== sessions

def pw_mark(user):
    """Short fingerprint of the user's password hash: a session is only valid for exactly this
    password – changed password or re-created account (also via the console) = session invalid."""
    return hashlib.sha256(user['hash'].encode()).hexdigest()[:16]


class Sessions:
    """token hash -> {user, mark, created, seen, ttl}. Persisted (0600) so restarts keep people logged in."""

    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        self.data = {}
        self.dirty_at = 0.0
        try:
            with open(path, encoding='utf-8') as f:
                self.data = json.load(f)
        except (OSError, ValueError):
            self.data = {}

    @staticmethod
    def _h(token):
        return hashlib.sha256(token.encode()).hexdigest()

    def _save(self):
        os.makedirs(os.path.dirname(self.path), mode=0o700, exist_ok=True)
        tmp = self.path + '.tmp'
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as f:
            json.dump(self.data, f)
        os.replace(tmp, self.path)
        self.dirty_at = time.time()

    def create(self, user, mark, remember):
        token = secrets.token_urlsafe(32)
        now = time.time()
        with self.lock:
            self._purge(now)
            self.data[self._h(token)] = {'user': user, 'mark': mark, 'created': now, 'seen': now,
                                         'ttl': TTL_REMEMBER if remember else TTL_IDLE}
            self._save()
        return token, (TTL_REMEMBER if remember else None)

    def get(self, token):
        """Valid session -> (user name, password mark) with sliding expiry, else None."""
        if not token:
            return None
        now = time.time()
        with self.lock:
            s = self.data.get(self._h(token))
            if not s:
                return None
            if now - s['seen'] > s['ttl']:
                del self.data[self._h(token)]
                self._save()
                return None
            s['seen'] = now
            if now - self.dirty_at > 300:  # persist "seen" at most every 5 minutes
                self._save()
            return s['user'], s.get('mark')

    def remark(self, token, mark):
        """Own password changed: keep the current session valid for the new password."""
        with self.lock:
            s = self.data.get(self._h(token or ''))
            if s:
                s['mark'] = mark
                self._save()

    def prune(self, cfg):
        """Remove sessions of deleted users / old passwords (housekeeping, validity is checked anyway)."""
        marks = {u['name'].lower(): pw_mark(u) for u in cfg['users']}
        with self.lock:
            before = len(self.data)
            self.data = {k: v for k, v in self.data.items()
                         if v.get('mark') and marks.get(v['user'].lower()) == v['mark']}
            if len(self.data) != before:
                self._save()

    def drop(self, token):
        with self.lock:
            if self.data.pop(self._h(token or ''), None) is not None:
                self._save()

    def _purge(self, now):
        self.data = {k: v for k, v in self.data.items() if now - v['seen'] <= v['ttl']}


SESSIONS = Sessions(SESSIONS_FILE)
try:
    SESSIONS.prune(A.load())  # on start: drop sessions of users deleted/changed on the console
except Exception:  # noqa: BLE001
    pass


class Throttle:
    """5 failed logins within 5 minutes -> locked for 60 s (per client IP)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.fails = {}

    def locked(self, ip):
        with self.lock:
            f = [t for t in self.fails.get(ip, []) if time.time() - t < 300]
            self.fails[ip] = f
            return len(f) >= 5 and time.time() - f[-1] < 60

    def fail(self, ip):
        with self.lock:
            self.fails.setdefault(ip, []).append(time.time())

    def ok(self, ip):
        with self.lock:
            self.fails.pop(ip, None)


THROTTLE = Throttle()


# =========================================================================== branding

def load_branding():
    b = dict(BRANDING_DEFAULT)
    try:
        with open(BRANDING_FILE, encoding='utf-8') as f:
            b.update({k: v for k, v in json.load(f).items() if k in BRANDING_DEFAULT and isinstance(v, str)})
    except (OSError, ValueError):
        pass
    return b


def save_branding(data):
    b = {
        'wordmark': str(data.get('wordmark', '')).strip()[:40] or BRANDING_DEFAULT['wordmark'],
        'description': str(data.get('description', '')).strip()[:120],
        'link': str(data.get('link', '')).strip()[:200],
    }
    if any(c in b['wordmark'] + b['description'] for c in ('\r', '\n')):
        raise A.AccessError('Please use a single line.')
    if b['link'] and not (b['link'].startswith('https://') or b['link'].startswith('http://')):
        raise A.AccessError('The link must start with https:// or http:// (or stay empty).')
    tmp = BRANDING_FILE + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(b, f, ensure_ascii=False, indent=2)
    os.chmod(tmp, 0o644)
    os.replace(tmp, BRANDING_FILE)
    return b


# =========================================================================== helpers

def status():
    out = subprocess.run(['/usr/local/sbin/obs-web', 'status'], capture_output=True, text=True, timeout=20).stdout
    rows, urls = [], []
    for line in out.splitlines():
        if ':' not in line[:20]:
            if line.strip().startswith('https://'):
                urls.append(line.strip())
            continue
        key, val = line[:20].strip().rstrip(':'), line[20:].strip()
        if key == 'URL':
            urls.append(val)
        elif key != 'Access protection':
            rows.append([key, val])
    return {'rows': rows, 'urls': urls}


def later(fn, delay=0.8):
    """Run after the HTTP response was sent (Caddy reloads while it proxies this request)."""
    def worker():
        time.sleep(delay)
        try:
            fn()
        except Exception as e:  # noqa: BLE001 – logged to the journal
            print(f'obs-web-admin: {e}', file=sys.stderr, flush=True)
    threading.Thread(target=worker, daemon=True).start()


def safe_next(target):
    """Only relative paths on this host (no open redirect)."""
    if not target or not target.startswith('/') or target.startswith('//') or target.startswith('/obs-web/login'):
        return '/'
    return target


class Handler(BaseHTTPRequestHandler):
    server_version = 'obs-web-admin'

    def log_message(self, fmt, *args):
        pass

    # ------------------------------------------------------------------ responses
    def _headers(self, code, ctype, length, extra=None):
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(length))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'same-origin')
        # the KasmVNC page uses COEP require-corp: the embedded panel and its files must opt in
        self.send_header('Cross-Origin-Embedder-Policy', 'require-corp')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.send_header('Content-Security-Policy',
                         "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'self'")
        for k, v in (extra or []):
            self.send_header(k, v)
        self.end_headers()

    def _send(self, code, body, ctype='application/json; charset=utf-8', extra=None):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode('utf-8')
        self._headers(code, ctype, len(data), extra)
        if self.command != 'HEAD':
            self.wfile.write(data)

    def _redirect(self, location, extra=None):
        self._headers(302, 'text/plain; charset=utf-8', 0, [('Location', location)] + (extra or []))

    def _static(self, name):
        ext = os.path.splitext(name)[1]
        f = os.path.join(STATIC, os.path.basename(name))
        if ext in TYPES and os.path.isfile(f):
            with open(f, 'rb') as fh:
                return self._send(200, fh.read(), TYPES[ext])
        return self._send(404, {'error': 'not found'})

    # ------------------------------------------------------------------ identity
    def _path(self):
        p = self.path.split('?', 1)[0]
        return p[len('/obs-web'):] if p.startswith('/obs-web') else p

    def _token(self):
        c = SimpleCookie()
        try:
            c.load(self.headers.get('Cookie', ''))
        except Exception:  # noqa: BLE001 – broken cookie header = no session
            return None
        return c[COOKIE].value if COOKIE in c else None

    def _host(self):
        """Address the browser connected to (Caddy keeps the Host header), without port."""
        h = (self.headers.get('X-Forwarded-Host') or self.headers.get('Host', '')).strip()
        return h.rsplit(':', 1)[0] if h.count(':') == 1 else h

    def _client_ip(self):
        return (self.headers.get('X-Forwarded-For', '') or self.client_address[0]).split(',')[0].strip()

    def _who(self):
        """(cfg, user, role). Without protection everybody is admin; role None = not allowed."""
        cfg = A.load()
        if not cfg['enabled']:
            return cfg, '', 'admin'
        sess = SESSIONS.get(self._token())
        u = A.find(cfg, sess[0]) if sess else None
        if u and sess[1] != pw_mark(u):  # password changed / account re-created since login
            u = None
        return cfg, (u['name'] if u else ''), (u['role'] if u else None)

    def _cookie(self, token, max_age):
        attrs = f'{COOKIE}={token}; Path=/; HttpOnly; Secure; SameSite=Lax'
        if max_age is not None:
            attrs += f'; Max-Age={max_age}'
        return ('Set-Cookie', attrs)

    # ------------------------------------------------------------------ GET
    def do_GET(self):
        p = self._path()

        if p == '/api/auth-check':  # forward_auth from Caddy
            cfg, user, role = self._who()
            if role:
                return self._send(200, {'ok': True}, extra=[('X-OBS-Web-User', user), ('X-OBS-Web-Role', role)])
            method = self.headers.get('X-Forwarded-Method', 'GET')
            uri = self.headers.get('X-Forwarded-Uri', '/')
            if method == 'GET' and 'text/html' in self.headers.get('Accept', ''):
                return self._redirect('/obs-web/login?next=' + quote(safe_next(uri), safe=''))
            return self._send(401, {'error': 'Not signed in', 'login': '/obs-web/login'})

        if p == '/api/branding':  # public (login page, sidebar), read only
            return self._send(200, load_branding())

        if p == '/login':
            if not A.load()['enabled']:
                return self._redirect('/')
            return self._static('login.html')

        if p in ('', '/'):
            return self._static('index.html')

        if p.startswith('/api/'):
            cfg, user, role = self._who()
            if role is None:
                return self._send(401, {'error': 'Not signed in', 'login': '/obs-web/login'})
            if p == '/api/me':
                return self._send(200, {'user': user, 'role': role, 'role_label': A.ROLES[role],
                                        'protected': cfg['enabled'], 'roles': A.ROLES})
            if p == '/api/status':
                return self._send(200, status())
            if p == '/api/users':
                if role not in CAN['manage']:
                    return self._send(403, {'error': 'Administrators only'})
                return self._send(200, {'protected': cfg['enabled'], 'users': A.public_users(cfg)})
            if p == '/api/network':
                if role not in CAN['manage']:
                    return self._send(403, {'error': 'Administrators only'})
                return self._send(200, N.state(self._host()))
            if p == '/api/update':
                if role not in CAN['manage']:
                    return self._send(403, {'error': 'Administrators only'})
                return self._send(200, U.state())
            return self._send(404, {'error': 'not found'})

        return self._static(p.lstrip('/'))

    def do_HEAD(self):
        self.do_GET()

    # ------------------------------------------------------------------ POST
    def do_POST(self):
        origin = self.headers.get('Origin', '')
        host = self.headers.get('X-Forwarded-Host') or self.headers.get('Host', '')
        if self.headers.get('X-OBS-Web') != '1' or (origin and origin.split('://', 1)[-1] != host):
            return self._send(403, {'error': 'forbidden'})
        try:
            length = min(int(self.headers.get('Content-Length', 0)), 8192)
            data = json.loads(self.rfile.read(length) or b'{}')
        except (ValueError, json.JSONDecodeError):
            return self._send(400, {'error': 'Invalid request'})
        p = self._path()

        if p == '/api/login':
            ip = self._client_ip()
            if THROTTLE.locked(ip):
                return self._send(429, {'error': 'Too many failed attempts – please wait a minute.'})
            cfg = A.load()
            if not cfg['enabled']:
                return self._send(200, {'ok': True, 'next': '/'})
            u = A.check_password(cfg, str(data.get('user', '')).strip(), str(data.get('password', '')))
            if not u:
                THROTTLE.fail(ip)
                time.sleep(0.4)
                return self._send(401, {'error': 'Username or password is wrong.'})
            THROTTLE.ok(ip)
            token, max_age = SESSIONS.create(u['name'], pw_mark(u), bool(data.get('remember')))
            return self._send(200, {'ok': True, 'next': safe_next(str(data.get('next', '/')))},
                              extra=[self._cookie(token, max_age)])

        if p == '/api/logout':
            SESSIONS.drop(self._token())
            return self._send(200, {'ok': True}, extra=[self._cookie('', 0)])

        with LOCK:
            cfg, user, role = self._who()
            if role is None:
                return self._send(401, {'error': 'Not signed in', 'login': '/obs-web/login'})
            try:
                if p == '/api/restart-obs':
                    if role not in CAN['restart']:
                        return self._send(403, {'error': 'No permission'})
                    later(lambda: subprocess.run(['/usr/local/sbin/obs-web', 'restart'], capture_output=True), 0.2)
                    return self._send(200, {'ok': True})

                if p == '/api/my-password':
                    if not cfg['enabled'] or not user:
                        return self._send(400, {'error': 'Without access protection there is no own password.'})
                    A.set_password(cfg, user, data.get('password'))
                    A.save(cfg)
                    SESSIONS.remark(self._token(), pw_mark(A.find(cfg, user)))  # this device stays logged in
                    SESSIONS.prune(cfg)                                          # other devices log out
                    return self._send(200, {'ok': True})

                if role not in CAN['manage']:
                    return self._send(403, {'error': 'Administrators only'})

                if p == '/api/branding':
                    return self._send(200, {'ok': True, 'branding': save_branding(data)})

                if p == '/api/update-check':
                    return self._send(200, U.state(force=True))
                if p == '/api/update':
                    U.start()
                    return self._send(200, U.state())

                if p == '/api/network':
                    N.start_change(N.validate(data), self._host())
                    later(N.activate)  # after the response: the connection may drop briefly
                    return self._send(200, {'ok': True, 'network': N.state(self._host())})
                if p == '/api/network-confirm':
                    N.confirm(self._host())
                    return self._send(200, {'ok': True, 'network': N.state(self._host())})
                if p == '/api/network-revert':
                    N.revert('reverted in the panel')
                    return self._send(200, {'ok': True, 'network': N.state(self._host())})

                if p == '/api/protection':
                    A.set_enabled(cfg, bool(data.get('enabled')))
                elif p == '/api/users':
                    action, target = data.get('action'), (data.get('name') or '').strip()
                    if action == 'add':
                        A.add_user(cfg, target, data.get('role'), data.get('password'))
                    elif action == 'password':
                        A.set_password(cfg, target, data.get('password'))
                        if target.lower() == user.lower():
                            SESSIONS.remark(self._token(), pw_mark(A.find(cfg, target)))
                    elif action == 'role':
                        A.set_role(cfg, target, data.get('role'))
                    elif action == 'delete':
                        if cfg['enabled'] and target.lower() == user.lower():
                            raise A.AccessError('You cannot delete your own account.')
                        A.delete_user(cfg, target)
                    else:
                        return self._send(400, {'error': 'Unknown action'})
                else:
                    return self._send(404, {'error': 'not found'})
            except (A.AccessError, N.NetError, U.UpdateError) as e:
                return self._send(400, {'error': str(e)})
            A.save(cfg)
            SESSIONS.prune(cfg)
            later(lambda: A.apply(A.load()))
            return self._send(200, {'ok': True, 'protected': cfg['enabled'], 'users': A.public_users(cfg)})


if __name__ == '__main__':
    N.watchdog()  # unconfirmed network change -> previous settings (also right after a restart)
    ThreadingHTTPServer(LISTEN, Handler).serve_forever()
