# OBS-Web manual

[Deutsch](anleitung.md) · [Back to the README](../README.md)

## Everyday use

- Open `https://<container-ip>/` or `https://obs-web.local/`. OBS fits itself to the browser window.
- Several people can be connected at the same time and see the same picture.
- Use full screen (F11) if shortcuts such as Ctrl+W should reach OBS.
- Closing the browser does not stop OBS.

## Users and roles

Sidebar > **Settings**. There are no default users. Protection can be switched on once an administrator exists.

| Role | May |
|---|---|
| **Administrator** | operate OBS, manage users, protection, network and branding, restart OBS |
| **Operator** | operate OBS, restart OBS, change the own password |
| **Viewer** | watch only, change the own password |

- While protection is off, everyone in the network has full rights.
- A session ends after 12 hours without use, or after 30 days with “Stay signed in”.
- A new password signs out all other devices of that user.
- 5 wrong attempts within 5 minutes block sign-in from that device for 60 seconds.

Under **Branding** you set the wordmark, a description and a link for the sign-in page and sidebar.

## Network

Under **Network** you choose DHCP or a static address. After **Apply**, open the new address and click **Keep settings** there. Otherwise the old settings return after 3 minutes, even after a restart.

Choose a static address outside the DHCP range. The setting lives inside the container, so Proxmox keeps showing the value from its own configuration.

## GPU

Without a GPU, OBS renders in software and needs much more CPU. Only `root@pam` may pass a device through, so run this in the shell of the Proxmox node:

```bash
ls -l /dev/dri                                        # renderD128 must exist
pct set <CTID> --dev0 /dev/dri/renderD128,gid=993     # 993: check with "getent group render" in the container
pct reboot <CTID>
```

`obs-web status` then shows the GPU as renderer instead of llvmpipe. To undo: `pct set <CTID> --delete dev0`, then reboot.

## Commands in the container

| Command | Effect |
|---|---|
| `obs-web status` | services, protection, GPU, NDI, versions, addresses |
| `obs-web restart` | restart OBS, browser access stays |
| `obs-web restart-all` | restart OBS, display and Caddy |
| `obs-web logs [n]` | last messages of the OBS service |
| `obs-web update` | back up, then update OBS-Web, Ubuntu, OBS, DistroAV and plugin; **restarts OBS** |
| `obs-web-update` | show installed and latest version |
| `obs-web-update log` | output of the last update |
| `obs-web-update backups` | list the backups made before updates |
| `obs-web-update restore <file>` | bring scenes, profiles and settings back; restarts OBS |
| `obs-web import-scenes <file.json>` | import and activate a scene collection |
| `obs-web-plugin-update [--force]` | update the Planning Center Live plugin only |
| `obs-web-auth` | show protection and users |
| `obs-web-auth user add <name> <role>` | add a user: `admin`, `operator` or `viewer` |
| `obs-web-auth user passwd <name>` | set a new password |
| `obs-web-auth user role <name> <role>` | change the role |
| `obs-web-auth user del <name>` | delete a user |
| `obs-web-auth on` / `off` | protection on or off |
| `obs-web-net` | show the network state |
| `obs-web-net dhcp` | back to DHCP, immediately |
| `obs-web-net static <IP>/24 <gateway> <DNS>` | static address, immediately |
| `obs-web-net confirm` / `revert` | confirm or discard a change from the panel |

OBS log files: `/home/obs/.var/app/com.obsproject.Studio/config/obs-studio/logs/`

## Updates

In the panel under **Updates** (administrators only), or with `obs-web update` in the container. OBS-Web looks for a new release on GitHub, but never installs anything on its own.

An update backs up the OBS scenes, profiles and settings, then updates OBS-Web, Ubuntu, OBS, the NDI plugin and Planning Center Live, and finally restarts OBS. NDI outputs, streams and recordings are interrupted, so do not start it during an event. At least 3 GB of disk space must be free.

The step for OBS and the NDI plugin can take several minutes. Messages like `Cannot change ownership` are expected there. OBS-Web then checks the NDI library itself and restarts OBS only if it is present. If the step hangs for more than 30 minutes, OBS-Web stops it, restarts OBS and reports it. To follow along: `tail -f /var/lib/obs-web/update.log`.

The last five backups are in `/var/lib/obs-web/backups`. They can contain stream keys and are readable by root only. For a way back to the complete previous state, take a Proxmox snapshot or backup of the container first.

**Coming from 1.0.0**, which has no updater yet, or updating by hand: in the folder with the repository `git pull`, then `bash scripts/setup.sh` in the container or `python scripts/provision.py setup` from your computer. OBS restarts only if something relevant changed.

If the shell says `obs-web: command not found` after `pct enter`, use the full path: `/usr/local/sbin/obs-web`.

`python scripts/provision.py recreate --yes` **deletes the container** and builds it again. Export your scene collection first.

## API token

For `provision.py`. Create the pool `obs-web`, a user and a token, and give the token these rights:

| Path | Role |
|---|---|
| `/pool/obs-web` | own role with `VM.Allocate`, `VM.Audit`, `VM.Console`, `VM.PowerMgmt`, `VM.Config.CPU`, `VM.Config.Memory`, `VM.Config.Disk`, `VM.Config.Network`, `VM.Config.Options`, `VM.Snapshot`, `VM.Backup` |
| `/` | `PVEAuditor` |
| storage of the disk | `PVEDatastoreUser` |
| storage of the templates | own role with `Datastore.AllocateTemplate`, `Datastore.Audit` |
| `/sdn/zones/localnetwork` | `PVESDNUser` |

Put time zone and OBS language into `.env` as `OBSWEB_TIMEZONE` and `OBSWEB_LANGUAGE`. For an installation without `provision.py`, write both lines to `/root/obs-web/setup.env` before you run `setup.sh`. The default is UTC and English.

## Troubleshooting

| Symptom | Try |
|---|---|
| Page does not load | `obs-web status`. Did the address change? |
| Black picture in the browser | `obs-web restart-all` |
| OBS is missing | `obs-web logs`, then `obs-web restart` |
| NDI sources are missing | `avahi-browse -tr _ndi._tcp`. Is the sender in the same network? |
| Browser source stays black | OBS > Settings > Advanced: browser hardware acceleration must be off |
| Password forgotten | Proxmox console: `obs-web-auth user passwd <name>` or `obs-web-auth off` |
| Network unreachable | Proxmox console: `obs-web-net dhcp` |
| “Cannot change ownership” for `libndi_licenses.txt` during an update | harmless in an unprivileged container |

## Security

KasmVNC and the panel listen on `127.0.0.1` only, access is always through HTTPS. Passwords are stored as bcrypt hashes. Running `setup.sh` again is safe: scenes, profiles, users and the certificate stay.
