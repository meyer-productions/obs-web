"""OBS-Web updates: compare with the latest GitHub release, back up, install, report progress.

Used by the panel (section "Updates", administrators) and by the console command obs-web-update.
Nothing is ever installed automatically - an update only starts when somebody asks for it.

The update runs in its own systemd unit, because setup.sh restarts the panel. Progress is kept in
STATE, the output in LOG. The running worker holds LOCK, so an aborted update is recognised.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request

REPO = 'meyer-productions/obs-web'
API = f'https://api.github.com/repos/{REPO}/releases/latest'
VERSION_FILE = '/usr/local/lib/obs-web-admin/VERSION'
VAR = '/var/lib/obs-web'
STATE = VAR + '/update.json'
CHECK = VAR + '/update-check.json'
LOG = VAR + '/update.log'
BACKUPS = VAR + '/backups'
RELEASES = VAR + '/releases'
LOCK = '/run/obs-web-update.lock'
UNIT = 'obs-web-update'
OBS_USER = 'obs'
NDI_EXT = 'com.obsproject.Studio.Plugin.DistroAV'
OBS_CONFIG = '/home/obs/.var/app/com.obsproject.Studio/config/obs-studio'
# scenes, profiles and settings; no logs, browser cache or plugin binaries
BACKUP_ITEMS = ('basic', 'global.ini', 'user.ini', 'plugin_config')
BACKUP_SKIP = 'plugin_config/obs-browser'
KEEP_BACKUPS = 5
MIN_FREE = 3 * 2**30
CHECK_EVERY, RETRY_AFTER = 12 * 3600, 15 * 60
TAG = re.compile(r'v(\d+)\.(\d+)\.(\d+)')


class UpdateError(Exception):
    pass


# =========================================================================== versions

def _read(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _write(path, data):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    tmp = path + '.tmp'
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as f:
        json.dump(data, f)
    os.replace(tmp, path)


def installed():
    try:
        with open(VERSION_FILE, encoding='utf-8') as f:
            return f.read().strip()
    except OSError:
        return ''


def parse(version):
    m = TAG.fullmatch('v' + (version or '').removeprefix('v'))
    return tuple(int(x) for x in m.groups()) if m else (0, 0, 0)


def fetch_latest():
    req = urllib.request.Request(API, headers={'User-Agent': 'obs-web', 'Accept': 'application/vnd.github+json'})
    with urllib.request.urlopen(req, timeout=8) as r:
        tag = str(json.load(r).get('tag_name', ''))
    if not TAG.fullmatch(tag):
        raise UpdateError('unexpected version number')
    return tag[1:]


def check(force=False):
    """Latest release; asks GitHub at most every 12 hours unless forced."""
    c = _read(CHECK)
    age = time.time() - c.get('checked', 0)
    if not force and 0 <= age < (RETRY_AFTER if c.get('error') else CHECK_EVERY):
        return c
    try:
        c = {'latest': fetch_latest(), 'checked': time.time(), 'error': ''}
    except (OSError, ValueError, UpdateError) as e:
        print(f'obs-web-update: version check failed: {e}', file=sys.stderr, flush=True)
        c = {'latest': c.get('latest', ''), 'checked': time.time(), 'error': 'GitHub is not reachable.'}
    _write(CHECK, c)
    return c


# =========================================================================== state

def lock():
    """Open and lock LOCK; None if an update holds it."""
    import fcntl
    f = open(LOCK, 'w')
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return f
    except OSError:
        f.close()
        return None


def busy():
    f = lock()
    if f:
        f.close()
    return f is None


def progress():
    s = _read(STATE)
    if s.get('state') == 'running' and time.time() - s.get('started', 0) > 20 and not busy():
        s = _read(STATE)  # it may have finished in between
        if s.get('state') == 'running':
            s.update(state='failed', error='The update was interrupted.', finished=time.time())
            _write(STATE, s)
    return s


def state(force=False):
    c, cur = check(force), installed()
    latest = c.get('latest', '')
    return {'installed': cur, 'latest': latest, 'newer': parse(latest) > parse(cur),
            'checked': c.get('checked', 0), 'check_error': c.get('error', ''),
            'notes': f'https://github.com/{REPO}/releases/tag/v{latest}' if latest else '',
            'progress': progress()}


# =========================================================================== backup

def backup():
    os.makedirs(BACKUPS, mode=0o700, exist_ok=True)
    path = os.path.join(BACKUPS, time.strftime('obs-%Y%m%d-%H%M%S.tar.gz'))
    skip = lambda t: None if t.name == BACKUP_SKIP or t.name.startswith(BACKUP_SKIP + '/') else t  # noqa: E731
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as f:  # may contain stream keys
        with tarfile.open(fileobj=f, mode='w:gz') as t:
            for item in BACKUP_ITEMS:
                if os.path.exists(os.path.join(OBS_CONFIG, item)):
                    t.add(os.path.join(OBS_CONFIG, item), item, filter=skip)
    for old in backups()[KEEP_BACKUPS:]:
        os.remove(os.path.join(BACKUPS, old))
    return path


def backups():
    """Newest first."""
    try:
        return sorted((n for n in os.listdir(BACKUPS) if re.fullmatch(r'obs-\d{8}-\d{6}\.tar\.gz', n)), reverse=True)
    except OSError:
        return []


def restore(name):
    if name not in backups():
        raise UpdateError(f'No such backup: {name}')
    held = lock()
    if not held:
        raise UpdateError('An update is already running.')
    subprocess.run(['/usr/local/sbin/obs-web', 'stop'], check=False)
    try:
        with tarfile.open(os.path.join(BACKUPS, name)) as t:
            tops = {m.name.split('/')[0] for m in t.getmembers()}
            if 'basic' in tops:  # scenes and profiles exactly as they were
                shutil.rmtree(os.path.join(OBS_CONFIG, 'basic'), ignore_errors=True)
            t.extractall(OBS_CONFIG, filter='data')
        subprocess.run(['chown', '-R', f'{OBS_USER}:{OBS_USER}', OBS_CONFIG], check=True)
    finally:
        subprocess.run(['/usr/local/sbin/obs-web', 'start'], check=False)
        held.close()


# =========================================================================== update

def start():
    """Start the update in its own unit (survives the restart of the panel and a closed console)."""
    if busy() or progress().get('state') == 'running':
        raise UpdateError('An update is already running.')
    _write(STATE, {'state': 'running', 'step': 'Preparing …', 'started': time.time(), 'from': installed()})
    r = subprocess.run(['systemd-run', '--quiet', '--collect', f'--unit={UNIT}', '--setenv=HOME=/root',
                        '--setenv=LANG=C.UTF-8', '/usr/local/sbin/obs-web-update', 'worker'],
                       capture_output=True, text=True)
    if r.returncode:
        print(r.stderr, file=sys.stderr, flush=True)
        _write(STATE, {'state': 'failed', 'error': 'The update could not be started.', 'finished': time.time()})
        raise UpdateError('The update could not be started.')


def unpack(archive, version):
    """GitHub source archive -> RELEASES/<version>; returns the folder."""
    dest = os.path.join(RELEASES, version)
    shutil.rmtree(dest, ignore_errors=True)
    os.makedirs(dest, mode=0o700)
    with tarfile.open(archive) as t:
        t.extractall(dest, filter='data')
    tops = os.listdir(dest)
    root = os.path.join(dest, tops[0]) if len(tops) == 1 else dest
    try:
        with open(os.path.join(root, 'VERSION'), encoding='utf-8') as f:
            found = f.read().strip()
    except OSError:
        found = ''
    if found != version or not os.path.isfile(os.path.join(root, 'scripts', 'setup.sh')):
        raise UpdateError('The downloaded version is incomplete.')
    return root


def download(version):
    os.makedirs(RELEASES, mode=0o700, exist_ok=True)
    archive = os.path.join(RELEASES, 'download.tar.gz')
    try:
        url = f'https://github.com/{REPO}/archive/refs/tags/v{version}.tar.gz'
        with urllib.request.urlopen(url, timeout=60) as r, open(archive, 'wb') as f:
            shutil.copyfileobj(r, f)
        return unpack(archive, version)
    except OSError as e:
        print(e, flush=True)
        raise UpdateError('The download failed.') from e
    finally:
        if os.path.exists(archive):
            os.remove(archive)


# keep changed configuration files instead of asking (nobody could answer), wait for a running apt
APT = ['env', 'DEBIAN_FRONTEND=noninteractive', 'apt-get', '-y', '-q', '-o', 'DPkg::Lock::Timeout=300',
       '-o', 'Dpkg::Options::=--force-confdef', '-o', 'Dpkg::Options::=--force-confold']


FLATPAK_LIMIT = 30 * 60  # seconds


def run(cmd, error):
    print('$ ' + ' '.join(cmd), flush=True)
    code = subprocess.run(cmd, stdin=subprocess.DEVNULL).returncode
    if code and error:
        raise UpdateError(error)
    return code


def ndi_runtime():
    """Name of the installed NDI library, '' if it is missing or empty."""
    p = subprocess.run(['flatpak', 'info', '--system', '--show-location', NDI_EXT],
                       stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if p.returncode or not p.stdout.strip():
        return ''
    files = glob.glob(os.path.join(glob.escape(p.stdout.strip()), 'files', 'extra', 'lib', 'libndi.so.6.*'))
    files = [f for f in files if os.path.isfile(f) and os.path.getsize(f)]
    return os.path.basename(max(files, key=len)) if files else ''


def log_to_file():
    log = os.open(LOG, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.dup2(log, 1)
    os.dup2(log, 2)


def worker():
    held = None
    for _ in range(20):  # the panel may test the lock at this very moment
        held = lock()
        if held:
            break
        time.sleep(0.2)
    if not held:
        raise UpdateError('An update is already running.')
    log_to_file()
    s = {'state': 'running', 'started': time.time(), 'from': installed()}

    def step(text):
        print(f'\n### {text}', flush=True)
        s['step'] = text
        _write(STATE, s)

    touched = False
    try:
        step('Backing up scenes and settings …')
        if shutil.disk_usage('/var/lib').free < MIN_FREE:
            raise UpdateError('Not enough disk space: at least 3 GB must be free.')
        s['backup'] = os.path.basename(backup())
        step('Looking for the latest version …')
        c = check(force=True)
        if c['error']:
            raise UpdateError(c['error'])
        source = None
        if parse(c['latest']) > parse(s['from']):
            step('Downloading OBS-Web …')
            source = download(c['latest'])
        touched = True
        if source:
            step('Installing OBS-Web and system updates …')
            run(['bash', os.path.join(source, 'scripts', 'setup.sh')], 'The installation failed.')
        else:
            step('Installing system updates …')
            run(['env', 'DEBIAN_FRONTEND=noninteractive', 'dpkg', '--force-confdef', '--force-confold',
                 '--configure', '-a'], 'The system updates failed.')
            for args in (['-f', 'install'], ['update'], ['full-upgrade']):
                run(APT + args, 'The system updates failed.')
            run(['/usr/local/sbin/obs-web-plugin-update'], None)
        step('Updating OBS and the NDI plugin …')
        # tar cannot change the owner of the NDI files in unprivileged containers and reports errors,
        # so the exit code says nothing: check the library itself, before the running OBS is touched
        # A stalled connection would block Flatpak forever; timeout returns 124, or 137 if it had to kill.
        code = run(['timeout', '-k', '60', str(FLATPAK_LIMIT),
                    'flatpak', 'update', '-y', '--system', '--noninteractive'], None)
        timed_out = code in (124, 137)
        print('Note: "Cannot change ownership" messages are expected here, the NDI library is checked now.')
        ndi = ndi_runtime()
        if not ndi:
            raise UpdateError('The NDI library is missing after the update. OBS was not restarted.')
        print(f'NDI runtime: {ndi}', flush=True)
        step('Restarting OBS …')
        run(['/usr/local/sbin/obs-web', 'restart-all'], None)
        for unit in ('kasmvnc.service', 'obs.service'):
            run(['runuser', '-u', OBS_USER, '--', 'sh', '-c',
                 f'XDG_RUNTIME_DIR=/run/user/$(id -u) systemctl --user is-active {unit}'],
                'OBS did not start after the update.')
        if timed_out:  # parts may be new already, so OBS was restarted first
            raise UpdateError('Updating OBS took too long and was stopped. OBS is running, please try again later.')
        s.update(state='ok', to=installed())
        for old in os.listdir(RELEASES) if os.path.isdir(RELEASES) else []:
            if old != s['to']:
                shutil.rmtree(os.path.join(RELEASES, old), ignore_errors=True)
    except Exception as e:  # noqa: BLE001 - every failure has to reach the panel
        print(f'FAILED: {e!r}', flush=True)
        s.update(state='failed', error=str(e) if isinstance(e, UpdateError) else 'Unexpected error, see the log.')
        if touched:  # never leave OBS stopped
            run(['/usr/local/sbin/obs-web', 'start'], None)
    s['finished'] = time.time()
    _write(STATE, s)
    held.close()
    return 0 if s['state'] == 'ok' else 1
