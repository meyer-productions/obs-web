"""Small Proxmox API helper (reads .env, pins the certificate fingerprint). Usage: import pve; pve.call(...)"""
import hashlib, json, os, re, socket, ssl, time, urllib.error, urllib.parse, urllib.request

_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV = {}
for _line in open(os.path.join(_DIR, '.env'), encoding='utf-8'):
    _m = re.match(r'^\s*([A-Z0-9_]+)\s*=\s*(.*?)\s*$', _line)
    if _m and not _line.lstrip().startswith('#'):
        ENV[_m.group(1)] = _m.group(2).strip('"\'')

HOST, PORT = ENV['PVE_HOST'], int(ENV.get('PVE_PORT') or 8006)
_CTX = ssl.create_default_context()
_CTX.check_hostname = False
_CTX.verify_mode = ssl.CERT_NONE
with socket.create_connection((HOST, PORT), timeout=8) as _s, _CTX.wrap_socket(_s) as _t:
    if hashlib.sha256(_t.getpeercert(True)).hexdigest() != ENV['PVE_FINGERPRINT'].replace(':', '').lower():
        raise SystemExit('Proxmox certificate fingerprint mismatch')
_H = {'Authorization': f"PVEAPIToken={ENV['PVE_TOKEN_ID']}={ENV['PVE_TOKEN_SECRET']}"}


def call(method, path, data=None, timeout=60):
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    req = urllib.request.Request(f'https://{HOST}:{PORT}/api2/json{path}', data=body, headers=_H, method=method)
    try:
        return json.load(urllib.request.urlopen(req, context=_CTX, timeout=timeout)).get('data')
    except urllib.error.HTTPError as e:
        raise RuntimeError(f'{method} {path}: {e.code} {e.read().decode(errors="replace")[:400]}')


def wait(node, upid, timeout=900):
    q = urllib.parse.quote(upid, safe='')
    for _ in range(timeout // 3):
        st = call('GET', f'/nodes/{node}/tasks/{q}/status')
        if st['status'] == 'stopped':
            return st.get('exitstatus')
        time.sleep(3)
    return 'timeout'


def tasklog(node, upid, n=30):
    q = urllib.parse.quote(upid, safe='')
    return [l['t'] for l in call('GET', f'/nodes/{node}/tasks/{q}/log?limit=500')][-n:]
