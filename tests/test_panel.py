"""Tests against the real panel code, started through tools/demo_server.py."""
import json
import os
import pathlib
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts' / 'files'))
import obswebnet as N  # noqa: E402

PORT = '8455'
URL = f'http://127.0.0.1:{PORT}'


@pytest.fixture(scope='module', autouse=True)
def server():
    p = subprocess.Popen([sys.executable, str(ROOT / 'tools' / 'demo_server.py')], env=dict(os.environ, PORT=PORT))
    for _ in range(100):
        try:
            urllib.request.urlopen(URL + '/obs-web/login', timeout=1)
            break
        except OSError:
            time.sleep(0.1)
    yield
    p.terminate()


def call(path, body=None, cookie='', header=True):
    h = {'Content-Type': 'application/json', 'Cookie': cookie}
    if header:
        h['X-OBS-Web'] = '1'
    r = urllib.request.Request(URL + '/obs-web/api/' + path, headers=h,
                               data=None if body is None else json.dumps(body).encode())
    try:
        with urllib.request.urlopen(r, timeout=5) as a:
            return a.status, json.loads(a.read()), a.headers.get('Set-Cookie', '')
    except urllib.error.HTTPError as e:
        return e.code, {}, ''


def login(user, password='demo-demo'):
    code, _, cookie = call('login', {'user': user, 'password': password})
    assert code == 200
    assert 'HttpOnly' in cookie and 'Secure' in cookie
    return cookie.split(';')[0]


def test_protected_without_session():
    assert call('network')[0] == 401
    assert call('login', {'user': 'admin', 'password': 'wrong'})[0] == 401


def test_foreign_page_cannot_post():
    assert call('protection', {'enabled': False}, login('admin'), header=False)[0] in (400, 403)


@pytest.mark.parametrize('user,code', [('admin', 200), ('studio', 403), ('stage', 403)])
def test_only_administrators_change_branding(user, code):
    assert call('branding', {'wordmark': 'Test', 'description': '', 'link': ''}, login(user))[0] == code


@pytest.mark.parametrize('user,code', [('admin', 200), ('studio', 200), ('stage', 403)])
def test_viewer_cannot_restart_obs(user, code):
    assert call('restart-obs', {}, login(user))[0] == code


@pytest.mark.parametrize('change,ok', [
    ({}, True), ({'gateway': '10.0.0.1'}, False), ({'address': '192.168.1.255'}, False),
    ({'dns': []}, False), ({'gateway': '192.168.1.60'}, False), ({'address': 'abc'}, False)])
def test_static_address_validation(change, ok):
    data = {'mode': 'static', 'address': '192.168.1.60', 'prefix': '24', 'gateway': '192.168.1.1',
            'dns': ['192.168.1.1'], **change}
    if ok:
        assert N.validate(data)['address'] == '192.168.1.60'
    else:
        with pytest.raises(N.NetError):
            N.validate(data)


def test_password_never_ends_up_in_the_address():
    # a click before login.js has loaded must not send the form as GET
    html = (ROOT / 'scripts/files/obs-web-static/login.html').read_text(encoding='utf-8')
    assert '<form method="post"' in html
    assert re.search(r'<button[^>]*id="submit"[^>]* disabled>', html)


@pytest.mark.parametrize('user,code', [('admin', 200), ('studio', 403), ('stage', 403)])
def test_only_administrators_update(user, code):
    cookie = login(user)
    assert call('update', cookie=cookie)[0] == code
    assert call('update-check', {}, cookie=cookie)[0] == code
    assert call('update', {}, cookie=cookie)[0] == code
    if user == 'admin':  # a second start while the first one runs
        assert call('update', {}, cookie=cookie)[0] == 400
