#!/usr/bin/env python3
"""OBS defaults for headless operation in the container.

    obs-web-defaults.py <obs-config-dir> check   exit 1 if a key has to change (OBS must be stopped first)
    obs-web-defaults.py <obs-config-dir> apply   set the keys (only while OBS is not running)

Only these keys are touched – scenes, profiles and all other settings stay as they are.
"""
import configparser
import os
import sys

WANT = {
    'global.ini': {'General': {
        'BrowserHWAccel': 'false',      # CEF without GPU acceleration (black browser sources otherwise)
        'EnableAutoUpdates': 'false',   # updates via flatpak / obs-web update
    }},
    'user.ini': {'General': {
        'FirstRun': 'true',             # no auto-configuration wizard
        'Language': os.environ.get('OBSWEB_LANGUAGE') or 'en-US',
        'ConfirmOnExit': 'false',       # systemd must be able to stop OBS without a dialog
    }, 'BasicWindow': {
        'SysTrayEnabled': 'false',
    }},
}


def main(cfg, mode):
    missing = False
    for name, sections in WANT.items():
        path = os.path.join(cfg, name)
        cp = configparser.RawConfigParser(strict=False)
        cp.optionxform = str  # OBS keys are case-sensitive
        if os.path.exists(path):
            cp.read(path, encoding='utf-8-sig')
        changed = False
        for section, kv in sections.items():
            if not cp.has_section(section):
                cp.add_section(section)
            for k, v in kv.items():
                if cp.get(section, k, fallback=None) != v:
                    cp.set(section, k, v)
                    changed = True
        if changed:
            missing = True
            if mode == 'apply':
                with open(path, 'w', encoding='utf-8') as f:
                    cp.write(f, space_around_delimiters=False)
    return 1 if (mode == 'check' and missing) else 0


if __name__ == '__main__':
    if len(sys.argv) != 3 or sys.argv[2] not in ('check', 'apply'):
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1], sys.argv[2]))
