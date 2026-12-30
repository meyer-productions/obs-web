"""OBS-Web access control: users, roles, Caddy configuration.

Config: /etc/obs-web/access.json (root, 0600)
    {"enabled": false, "users": [{"name": "...", "role": "admin|operator|viewer", "hash": "<bcrypt>"}]}

Roles
    admin     operate OBS, manage users and access protection, restart OBS
    operator  operate OBS, restart OBS, change own password
    viewer    view only (read-only KasmVNC connection), change own password

There are no default users. Protection can only be enabled with at least one admin.
Login: own login page + session cookie (panel backend), Caddy asks the backend for every request
(forward_auth). View-only users are proxied to KasmVNC with a read-only internal account.
"""
import base64
import json
import os
import re
import subprocess
import tempfile

import bcrypt

CONF_DIR = '/etc/obs-web'
ACCESS = os.path.join(CONF_DIR, 'access.json')
LEGACY_ENV = os.path.join(CONF_DIR, 'obs-web.env')
CADDYFILE = '/etc/caddy/Caddyfile'
KASM_RW = os.path.join(CONF_DIR, 'kasm-internal')       # user:password with write access
KASM_RO = os.path.join(CONF_DIR, 'kasm-internal-view')  # user:password, view only

ROLES = {
    'admin': 'Administrator',
    'operator': 'Operator',
    'viewer': 'Viewer',
}
NAME_RE = re.compile(r'^[A-Za-z0-9._-]{1,32}$')
MIN_PW, MAX_PW = 8, 128
_DUMMY = None


class AccessError(ValueError):
    """Invalid input or a rule violation – message is shown to the user (German)."""


# --------------------------------------------------------------------------- storage

def _legacy():
    """Migration from the first version (single user in obs-web.env)."""
    env = {}
    try:
        for line in open(LEGACY_ENV, encoding='utf-8'):
            m = re.match(r'^\s*([A-Z0-9_]+)\s*=\s*(.*?)\s*$', line)
            if m and not line.lstrip().startswith('#'):
                env[m.group(1)] = m.group(2).strip('\'"')
    except OSError:
        return {'enabled': False, 'users': []}
    users = []
    h = env.get('OBSWEB_PASSWORD_HASH', '')
    if h and NAME_RE.match(env.get('OBSWEB_USER', '')):
        try:  # Caddy 2.6 hashes are base64-encoded bcrypt
            h = base64.b64decode(h).decode() if not h.startswith('$2') else h
        except ValueError:
            h = ''
        if h.startswith('$2'):
            users.append({'name': env['OBSWEB_USER'], 'role': 'admin', 'hash': h})
    return {'enabled': env.get('OBSWEB_AUTH') == 'basic' and bool(users), 'users': users}


def load():
    if not os.path.exists(ACCESS):
        cfg = _legacy()
        save(cfg)
        return cfg
    with open(ACCESS, encoding='utf-8') as f:
        cfg = json.load(f)
    cfg.setdefault('enabled', False)
    cfg.setdefault('users', [])
    return cfg


def save(cfg):
    os.makedirs(CONF_DIR, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=CONF_DIR, prefix='.access-')
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    os.chmod(tmp, 0o600)
    os.replace(tmp, ACCESS)


# --------------------------------------------------------------------------- queries

def find(cfg, name):
    return next((u for u in cfg['users'] if u['name'].lower() == (name or '').lower()), None)


def role_of(cfg, name):
    """Role of the requesting user. Without protection everybody acts as admin."""
    if not cfg['enabled']:
        return 'admin'
    u = find(cfg, name)
    return u['role'] if u else None


def public_users(cfg):
    return [{'name': u['name'], 'role': u['role'], 'role_label': ROLES[u['role']]} for u in cfg['users']]


def _admins(cfg, exclude=None):
    return [u for u in cfg['users'] if u['role'] == 'admin' and u['name'] != exclude]


# --------------------------------------------------------------------------- changes

def _check_name(name):
    if not NAME_RE.match(name or ''):
        raise AccessError('Username: 1–32 characters, only letters, digits, dot, hyphen, underscore.')


def _check_role(role):
    if role not in ROLES:
        raise AccessError('Unknown role.')


def _hash(password):
    if not isinstance(password, str) or not (MIN_PW <= len(password) <= MAX_PW) or '\n' in password:
        raise AccessError(f'Password: {MIN_PW} to {MAX_PW} characters.')
    # bcrypt uses the first 72 bytes – cut explicitly so hashing and checking always agree
    return bcrypt.hashpw(password.encode('utf-8')[:72], bcrypt.gensalt(rounds=12)).decode()


def add_user(cfg, name, role, password):
    _check_name(name)
    _check_role(role)
    if find(cfg, name):
        raise AccessError(f'User “{name}” already exists.')
    cfg['users'].append({'name': name, 'role': role, 'hash': _hash(password)})


def set_password(cfg, name, password):
    u = find(cfg, name)
    if not u:
        raise AccessError('User not found.')
    u['hash'] = _hash(password)


def set_role(cfg, name, role):
    _check_role(role)
    u = find(cfg, name)
    if not u:
        raise AccessError('User not found.')
    if u['role'] == 'admin' and role != 'admin' and cfg['enabled'] and not _admins(cfg, exclude=u['name']):
        raise AccessError('The last administrator cannot be downgraded while access protection is on.')
    u['role'] = role


def delete_user(cfg, name):
    u = find(cfg, name)
    if not u:
        raise AccessError('User not found.')
    if u['role'] == 'admin' and cfg['enabled'] and not _admins(cfg, exclude=u['name']):
        raise AccessError('The last administrator cannot be deleted while access protection is on.')
    cfg['users'].remove(u)


def set_enabled(cfg, enabled):
    if enabled and not _admins(cfg):
        raise AccessError('Create an administrator first – only then can access protection be switched on.')
    cfg['enabled'] = bool(enabled)


# --------------------------------------------------------------------------- Caddy

def _kasm_header(path):
    with open(path, encoding='utf-8') as f:
        return base64.b64encode(f.read().strip().encode()).decode()


# files of the login page – reachable without a session
PUBLIC_PATHS = ['/obs-web/login', '/obs-web/api/login', '/obs-web/api/branding', '/obs-web/login.css', '/obs-web/login.js',
                '/obs-web/i18n.js',
                '/obs-web/icon.svg', '/obs-web/montserrat-latin-500-normal.woff2']


def caddyfile(cfg):
    """Caddy configuration.

    Protection on:  every request is checked by the panel backend (forward_auth, session cookie).
                    Without a valid session HTML requests are redirected to /obs-web/login.
                    The backend returns X-OBS-Web-User / X-OBS-Web-Role; viewers get the read-only
                    KasmVNC account. Header values sent by the client are removed first.
    Protection off: no login, everybody gets the full KasmVNC account.
    """
    rw = _kasm_header(KASM_RW)
    ro = _kasm_header(KASM_RO)
    t = '\t'
    lines = [
        '# managed by obs-web-auth – change users/roles in the OBS-Web panel or with obs-web-auth',
        '{', '\tadmin localhost:2019', '\tauto_https off', '}', '',
        ':443 {',
        '\ttls /etc/obs-web/tls/cert.pem /etc/obs-web/tls/key.pem',
        '\tencode zstd gzip',
        '\t# identity headers are only ever set by OBS-Web itself',
        '\trequest_header -X-OBS-Web-User',
        '\trequest_header -X-OBS-Web-Role',
        f"\t@public path {' '.join(PUBLIC_PATHS)}",
        '\thandle @public {',
        '\t\treverse_proxy 127.0.0.1:8445',
        '\t}',
        '\thandle /obs-web {',
        '\t\tredir /obs-web/ permanent',
        '\t}',
        '\thandle {',
    ]
    inner = []
    if cfg['enabled']:
        inner += [
            'forward_auth 127.0.0.1:8445 {',
            '\turi /obs-web/api/auth-check',
            '\tcopy_headers X-OBS-Web-User X-OBS-Web-Role',
            '}',
        ]
    inner += [
        'handle /obs-web/* {',
        '\treverse_proxy 127.0.0.1:8445',
        '}',
    ]
    if cfg['enabled'] and any(u['role'] == 'viewer' for u in cfg['users']):
        inner += [
            '@viewer header X-OBS-Web-Role viewer',
            'handle @viewer {',
            '\treverse_proxy 127.0.0.1:8444 {',
            f'\t\theader_up Authorization "Basic {ro}"',
            '\t}',
            '}',
        ]
    inner += [
        'handle {',
        '\treverse_proxy 127.0.0.1:8444 {',
        f'\t\theader_up Authorization "Basic {rw}"',
        '\t}',
        '}',
    ]
    lines += [t * 2 + l for l in inner]
    lines += [
        '\t}',
        '}', '',
        ':80 {', '\tredir https://{host}{uri} permanent', '}', '',
    ]
    return '\n'.join(lines)


def check_password(cfg, name, password):
    """Constant-time check; returns the user dict or None."""
    global _DUMMY
    u = find(cfg, name)
    if _DUMMY is None:  # real hash with the same cost -> unknown users take as long as known ones
        _DUMMY = bcrypt.hashpw(b'obs-web-dummy', bcrypt.gensalt(rounds=12)).decode()
    try:
        ok = bcrypt.checkpw((password or '').encode('utf-8')[:72], (u['hash'] if u else _DUMMY).encode())
    except ValueError:
        ok = False
    return u if (u and ok) else None


def apply(cfg):
    """Write the Caddyfile, validate it as user caddy and reload Caddy (graceful)."""
    content = caddyfile(cfg)
    fd, tmp = tempfile.mkstemp(dir='/etc/caddy', prefix='.Caddyfile-')
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        f.write(content)
    os.chmod(tmp, 0o640)
    subprocess.run(['chgrp', 'caddy', tmp], check=True)
    r = subprocess.run(['runuser', '-u', 'caddy', '--', 'caddy', 'validate', '--config', tmp, '--adapter', 'caddyfile'],
                       capture_output=True, text=True)
    if r.returncode != 0:
        os.unlink(tmp)
        raise RuntimeError('Caddy configuration invalid: ' + (r.stderr or r.stdout).strip()[-400:])
    os.replace(tmp, CADDYFILE)
    active = subprocess.run(['systemctl', 'is-active', '--quiet', 'caddy']).returncode == 0
    if not (active and subprocess.run(['systemctl', 'reload', 'caddy'], capture_output=True).returncode == 0):
        subprocess.run(['systemctl', 'restart', 'caddy'], check=True)
