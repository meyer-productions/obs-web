# Changelog

## 1.1.3

- The updater stops the OBS and NDI step after 30 minutes if it hangs, restarts OBS and reports it instead of waiting forever
- `obs-web restart-all` waits until OBS has loaded the NDI plugin, and the status shows "starting" instead of "NOT loaded" right after a restart

## 1.1.2

- The updater checks that the NDI library is still there before it restarts OBS, and reports a missing one instead of success

## 1.1.1

- Setup shows the progress of package and Flatpak steps instead of staying silent for minutes
- Setup and updater keep changed configuration files and never wait for an invisible question
- An interrupted package installation is finished on the next run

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
