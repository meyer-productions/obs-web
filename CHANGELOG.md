# Changelog

## 1.1.0 (pre-release)

- Updates in the panel (administrators) and with `obs-web update`: OBS-Web itself, Ubuntu, OBS, NDI plugin and Planning Center Live
- Backup of scenes, profiles and settings before every update, `obs-web-update restore` brings them back
- Nothing is installed automatically; the panel only shows that a new version exists
- `obs-web update` now restarts OBS at the end

Coming from 1.0.0: run `git pull` and the setup once, see the manual.

## 1.0.0

First public release.

- OBS Studio with NDI® (DistroAV) in an unprivileged Proxmox container, operated in the browser
- Users and roles, own sign-in page, sessions
- Network settings with automatic return to the previous address
- Status, branding and OBS restart in the panel
- Interface and documentation in English and German
