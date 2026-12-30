"""Updater without container: versions, backup, unpacking and the order of the steps."""
import io
import json
import os
import sys
import tarfile

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts', 'files'))
import obswebupdate as U  # noqa: E402


@pytest.fixture(autouse=True)
def folders(tmp_path, monkeypatch):
    for name in ('STATE', 'CHECK', 'LOG', 'BACKUPS', 'RELEASES', 'VERSION_FILE', 'LOCK'):
        monkeypatch.setattr(U, name, str(tmp_path / name.lower()))
    monkeypatch.setattr(U, 'OBS_CONFIG', str(tmp_path / 'obs'))
    (tmp_path / 'obs' / 'basic' / 'scenes').mkdir(parents=True)
    (tmp_path / 'obs' / 'basic' / 'scenes' / 'show.json').write_text('{}')
    (tmp_path / 'obs' / 'plugin_config' / 'obs-browser').mkdir(parents=True)
    (tmp_path / 'obs' / 'plugin_config' / 'obs-browser' / 'cache').write_text('x')
    (tmp_path / 'version_file').write_text('1.1.0\n')
    return tmp_path


def archive(path, version, extra=None):
    with tarfile.open(path, 'w:gz') as t:
        for name, text in {'obs-web-x/VERSION': version, 'obs-web-x/scripts/setup.sh': '#', **(extra or {})}.items():
            info = tarfile.TarInfo(name)
            info.size = len(text)
            t.addfile(info, io.BytesIO(text.encode()))
    return path


def test_versions():
    assert U.parse('1.10.0') > U.parse('1.9.9')
    assert U.parse('v1.1.0') == U.parse('1.1.0')
    assert U.parse('') == U.parse('nonsense') == (0, 0, 0)


def test_backup_without_browser_cache_and_only_five(monkeypatch):
    stamps = iter(f'obs-20270101-00000{i}.tar.gz' for i in range(7))
    monkeypatch.setattr(U.time, 'strftime', lambda *_: next(stamps))
    for _ in range(7):
        path = U.backup()
    with tarfile.open(path) as t:
        names = t.getnames()
    assert 'basic/scenes/show.json' in names and not any('obs-browser' in n for n in names)
    assert len(U.backups()) == 5 and U.backups()[0].endswith('000006.tar.gz')


def test_unpack_checks_version_and_paths(folders):
    assert U.unpack(archive(folders / 'a.tgz', '1.2.0'), '1.2.0').endswith('obs-web-x')
    with pytest.raises(U.UpdateError):
        U.unpack(archive(folders / 'b.tgz', '1.2.0'), '1.3.0')
    with pytest.raises(tarfile.FilterError):
        U.unpack(archive(folders / 'c.tgz', '1.2.0', {'../../outside': 'x'}), '1.2.0')


def test_restore_only_known_backups():
    with pytest.raises(U.UpdateError):
        U.restore('../../etc/passwd')


def worker(monkeypatch, folders, latest, fail='', ndi='libndi.so.6.4.0', flatpak=0):
    calls = []

    def run(cmd, error):
        calls.append(' '.join(cmd))
        if fail and fail in calls[-1] and error:
            raise U.UpdateError(error)
        if 'setup.sh' in calls[-1]:
            (folders / 'version_file').write_text(latest)
        return flatpak if 'flatpak update' in calls[-1] else 0

    monkeypatch.setattr(U, 'lock', lambda: open(U.LOCK, 'w'))
    monkeypatch.setattr(U, 'log_to_file', lambda: None)
    monkeypatch.setattr(U.shutil, 'disk_usage', lambda _: type('D', (), {'free': 2**40}))
    monkeypatch.setattr(U, 'fetch_latest', lambda: latest)
    monkeypatch.setattr(U, 'download', lambda v: 'src')
    monkeypatch.setattr(U, 'run', run)
    monkeypatch.setattr(U, 'ndi_runtime', lambda: ndi)
    code = U.worker()
    with open(U.STATE, encoding='utf-8') as f:
        return code, json.load(f), calls


def test_new_version_runs_setup_and_restarts_last(monkeypatch, folders):
    code, s, calls = worker(monkeypatch, folders, '1.2.0')
    assert code == 0 and s['state'] == 'ok' and s['to'] == '1.2.0' and s['backup'] in U.backups()
    order = [next(i for i, c in enumerate(calls) if x in c) for x in ('setup.sh', 'flatpak update', 'restart-all', 'is-active')]
    assert order == sorted(order)


def test_without_new_version_only_the_system(monkeypatch, folders):
    code, s, calls = worker(monkeypatch, folders, '1.1.0')
    assert code == 0 and not any('setup.sh' in c for c in calls) and any('force-confold' in c and c.endswith('full-upgrade') for c in calls)


def test_failed_setup_is_reported_and_obs_started_again(monkeypatch, folders):
    code, s, calls = worker(monkeypatch, folders, '1.2.0', fail='setup.sh')
    assert code == 1 and s['state'] == 'failed' and s['error'] == 'The installation failed.'
    assert calls[-1].endswith('obs-web start') and U.installed() == '1.1.0'


def test_missing_ndi_library_is_reported_before_obs_restarts(monkeypatch, folders):
    code, s, calls = worker(monkeypatch, folders, '1.2.0', ndi='')
    assert code == 1 and s['state'] == 'failed' and 'NDI library' in s['error']
    assert not any('restart-all' in c for c in calls)


@pytest.mark.parametrize('code', [124, 137])
def test_stalled_flatpak_restarts_obs_and_is_reported(monkeypatch, folders, code):
    result, s, calls = worker(monkeypatch, folders, '1.2.0', flatpak=code)
    assert any(c.startswith('timeout -k 60 1800 flatpak update') for c in calls)
    assert any('restart-all' in c for c in calls)
    assert result == 1 and s['state'] == 'failed' and 'took too long' in s['error']


def test_other_flatpak_exit_codes_are_no_failure(monkeypatch, folders):
    result, s, _ = worker(monkeypatch, folders, '1.2.0', flatpak=1)
    assert result == 0 and s['state'] == 'ok'


def test_ndi_runtime_needs_a_real_file(monkeypatch, folders):
    lib = folders / 'files' / 'extra' / 'lib'
    lib.mkdir(parents=True)
    result = type('P', (), {'returncode': 0, 'stdout': f'{folders}\n'})
    monkeypatch.setattr(U.subprocess, 'run', lambda *a, **k: result)
    assert U.ndi_runtime() == ''
    (lib / 'libndi.so.6.4.0').write_text('')
    assert U.ndi_runtime() == ''
    (lib / 'libndi.so.6.4.0').write_text('x')
    assert U.ndi_runtime() == 'libndi.so.6.4.0'
    result.returncode = 1
    assert U.ndi_runtime() == ''
