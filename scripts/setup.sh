#!/usr/bin/env bash
# OBS-Web-LXC – container setup (Ubuntu 24.04 LXC, run as root inside the container).
# Idempotent: can be run again at any time (e.g. after changes to this script).
#
#   OBS (Flatpak) + DistroAV (NDI) + Planning Center Live plugin
#   KasmVNC on 127.0.0.1:8444 (display :1) behind Caddy (HTTPS :443, login page with users and roles)
#   systemd user services for the user "obs" (linger), always normal start, restart after crashes
#
# Access: users/roles in /etc/obs-web/access.json – panel "OBS-Web" in the browser or obs-web-auth on the console
set -euo pipefail

# Settings written by provision.py (OBSWEB_TIMEZONE, OBSWEB_LANGUAGE). Without the file the defaults apply.
if [ -f /root/obs-web/setup.env ]; then . /root/obs-web/setup.env; fi
export OBSWEB_LANGUAGE="${OBSWEB_LANGUAGE:-en-US}"

KASMVNC_VERSION="1.5.2"
OBS_USER="obs"
OBS_HOME="/home/${OBS_USER}"
APP="com.obsproject.Studio"
NDI_EXT="com.obsproject.Studio.Plugin.DistroAV"
PCL_REPO="meyer-productions/planning-center-live"
CONF_DIR="/etc/obs-web"
FILES_DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)/files"
export DEBIAN_FRONTEND=noninteractive

log() { printf '\n==> %s\n' "$*"; }
# Package steps show their progress and never wait for an answer: changed configuration files are kept.
pkg() {
  apt-get -y -q -o DPkg::Lock::Timeout=300 -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold "$@" </dev/null
}
as_obs() { runuser -u "${OBS_USER}" -- env XDG_RUNTIME_DIR="/run/user/$(id -u "${OBS_USER}")" "$@"; }

# ---------------------------------------------------------------------------
log "System packages (can take several minutes, please do not interrupt)"
timedatectl set-timezone "${OBSWEB_TIMEZONE:-UTC}" || true
dpkg --force-confdef --force-confold --configure -a </dev/null  # finish an interrupted earlier run
pkg -f install
pkg update
pkg full-upgrade
pkg install --no-install-recommends \
  flatpak avahi-daemon avahi-utils libnss-mdns dbus-user-session \
  openbox pipewire pipewire-pulse wireplumber \
  caddy openssl curl ca-certificates jq unzip xz-utils python3-bcrypt \
  fonts-dejavu-core fonts-noto-core x11-xserver-utils xdg-utils locales
sed -i 's/^# *de_CH.UTF-8/de_CH.UTF-8/; s/^# *en_US.UTF-8/en_US.UTF-8/' /etc/locale.gen
locale-gen >/dev/null
systemctl enable --now avahi-daemon >/dev/null

# ---------------------------------------------------------------------------
log "User ${OBS_USER}"
id "${OBS_USER}" >/dev/null 2>&1 || useradd -m -s /bin/bash -c "OBS Web" "${OBS_USER}"
usermod -aG video,render "${OBS_USER}"

# ---------------------------------------------------------------------------
log "KasmVNC ${KASMVNC_VERSION}"
if [ "$(dpkg-query -W -f='${Version}' kasmvncserver 2>/dev/null || true)" != "${KASMVNC_VERSION}-1" ]; then
  deb="/tmp/kasmvncserver_${KASMVNC_VERSION}.deb"
  curl -fsSL -o "${deb}" "https://github.com/kasmtech/KasmVNC/releases/download/v${KASMVNC_VERSION}/kasmvncserver_ubuntu_noble_${KASMVNC_VERSION}_amd64.deb"
  pkg install "${deb}"
  rm -f "${deb}"
fi
usermod -aG ssl-cert "${OBS_USER}"
loginctl enable-linger "${OBS_USER}"
systemctl start "user@$(id -u "${OBS_USER}")" || true

# ---------------------------------------------------------------------------
log "OBS + DistroAV (Flatpak, can take several minutes)"
flatpak remote-add --if-not-exists --system flathub https://dl.flathub.org/repo/flathub.flatpakrepo
# The DistroAV extension unpacks the NDI SDK as extra data; in an unprivileged LXC tar cannot chown one
# licence file (uid 1000) – the library itself is installed, verified below.
flatpak install -y --system --noninteractive flathub "${APP}" "${NDI_EXT}" </dev/null || \
  echo "Note: an error about the NDI licence file is expected here, the library is checked next."
ndi_dir="$(flatpak info --system --show-location "${NDI_EXT}")/files/extra/lib"
if ! ls "${ndi_dir}"/libndi.so.6.* >/dev/null 2>&1; then
  echo "ERROR: NDI runtime (libndi) missing in ${ndi_dir}" >&2
  exit 1
fi
echo "NDI runtime: $(basename "$(ls "${ndi_dir}"/libndi.so.6.*.*)")"
# NDI discovery goes through Avahi on the system bus
flatpak override --system --system-talk-name=org.freedesktop.Avahi "${APP}"

# ---------------------------------------------------------------------------
log "Settings ${CONF_DIR}"
install -d -m 0750 "${CONF_DIR}" "${CONF_DIR}/tls"
# users / roles / protection: ${CONF_DIR}/access.json (managed by obs-web-auth and the OBS-Web panel)
[ -f "${CONF_DIR}/obs-web.env" ] && chmod 0600 "${CONF_DIR}/obs-web.env"   # first version, migrated once
# internal KasmVNC credentials (only Caddy talks to KasmVNC; users never see them)
if [ ! -f "${CONF_DIR}/kasm-internal" ]; then
  umask 077
  printf 'kasm:%s\n' "$(openssl rand -hex 24)" > "${CONF_DIR}/kasm-internal"
fi
if [ ! -f "${CONF_DIR}/kasm-internal-view" ]; then
  umask 077
  printf 'kasmview:%s\n' "$(openssl rand -hex 24)" > "${CONF_DIR}/kasm-internal-view"
fi
chmod 0600 "${CONF_DIR}/kasm-internal" "${CONF_DIR}/kasm-internal-view"
kasm_user="$(cut -d: -f1 "${CONF_DIR}/kasm-internal")"
kasm_pass="$(cut -d: -f2- "${CONF_DIR}/kasm-internal")"
kasm_view_user="$(cut -d: -f1 "${CONF_DIR}/kasm-internal-view")"
kasm_view_pass="$(cut -d: -f2- "${CONF_DIR}/kasm-internal-view")"
# self-signed certificate (10 years) for obs-web / obs-web.local / current IPs
if [ ! -f "${CONF_DIR}/tls/cert.pem" ]; then
  sans="DNS:$(hostname),DNS:$(hostname).local,DNS:localhost"
  for ip in $(hostname -I); do sans="${sans},IP:${ip}"; done
  openssl req -x509 -newkey rsa:3072 -sha256 -days 3650 -nodes \
    -keyout "${CONF_DIR}/tls/key.pem" -out "${CONF_DIR}/tls/cert.pem" \
    -subj "/CN=$(hostname)/O=meyer.productions OBS-Web" -addext "subjectAltName=${sans}" >/dev/null 2>&1
fi
# Caddy (user caddy) must be able to traverse /etc/obs-web and read the certificate – not the .env
chgrp caddy "${CONF_DIR}"
chgrp -R caddy "${CONF_DIR}/tls"
chmod 0750 "${CONF_DIR}/tls"
chmod 0640 "${CONF_DIR}/tls/"*.pem

# ---------------------------------------------------------------------------
log "KasmVNC configuration for ${OBS_USER}"
# fingerprint of all managed session files: display/OBS are only restarted when one of them changes
managed_files() {
  cat "${OBS_HOME}/.vnc/kasmvnc.yaml" "${OBS_HOME}/.vnc/xstartup" "${OBS_HOME}/.kasmpasswd" \
      "${OBS_HOME}/.config/openbox/rc.xml" "${OBS_HOME}/.config/pipewire/pipewire.conf.d/10-obs-web-null-sink.conf" \
      "${OBS_HOME}/.config/systemd/user/kasmvnc.service" "${OBS_HOME}/.config/systemd/user/obs.service" \
      /usr/local/lib/obs-web-gpu /usr/local/lib/obs-web-wait-x /usr/local/lib/obs-web-wait-audio 2>/dev/null \
    | grep -v '^kasm' | md5sum
}
managed_before="$(managed_files)"
# hw3d is switched at runtime by obs-web-gpu – write the current state so the file stays stable
if [ -r /dev/dri/renderD128 ]; then kasm_hw3d=true; else kasm_hw3d=false; fi
install -d -o "${OBS_USER}" -g "${OBS_USER}" -m 0700 "${OBS_HOME}/.vnc"
cat > "${OBS_HOME}/.vnc/kasmvnc.yaml" <<'EOF'
# managed by OBS-Web-LXC setup.sh
desktop:
  resolution:
    width: 1920
    height: 1080
  allow_resize: true
  pixel_depth: 24
  gpu:
    hw3d: HW3D_PLACEHOLDER
    drinode: /dev/dri/renderD128
network:
  protocol: http
  interface: 127.0.0.1
  websocket_port: 8444
  ssl:
    require_ssl: false
  udp:
    public_ip: 127.0.0.1
user_session:
  session_type: shared
  new_session_disconnects_existing_exclusive_session: false
  concurrent_connections_prompt: false
  idle_timeout: never
encoding:
  max_frame_rate: 30
command_line:
  prompt: false
logging:
  log_writer_name: all
  log_dest: logfile
  level: 30
EOF
sed -i "s/HW3D_PLACEHOLDER/${kasm_hw3d}/" "${OBS_HOME}/.vnc/kasmvnc.yaml"
cat > "${OBS_HOME}/.vnc/xstartup" <<'EOF'
#!/bin/sh
# managed by OBS-Web-LXC setup.sh – OBS itself runs as systemd user service (obs.service)
unset SESSION_MANAGER DBUS_SESSION_BUS_ADDRESS
xsetroot -solid "#16181d" 2>/dev/null
exec openbox-session
EOF
chmod 0755 "${OBS_HOME}/.vnc/xstartup"
touch "${OBS_HOME}/.vnc/.de-was-selected"
# KasmVNC user with write access (-w); password from the internal credentials
printf '%s\n%s\n' "${kasm_pass}" "${kasm_pass}" | runuser -u "${OBS_USER}" -- kasmvncpasswd -u "${kasm_user}" -rw "${OBS_HOME}/.kasmpasswd" >/dev/null
# view-only account for the role "viewer" (Caddy proxies viewers with it)
printf '%s\n%s\n' "${kasm_view_pass}" "${kasm_view_pass}" | runuser -u "${OBS_USER}" -- kasmvncpasswd -u "${kasm_view_user}" -r "${OBS_HOME}/.kasmpasswd" >/dev/null
chmod 0600 "${OBS_HOME}/.kasmpasswd"
chown -R "${OBS_USER}:${OBS_USER}" "${OBS_HOME}/.vnc" "${OBS_HOME}/.kasmpasswd"

# Openbox: OBS without window decoration, maximised
install -d -o "${OBS_USER}" -g "${OBS_USER}" "${OBS_HOME}/.config/openbox"
cat > "${OBS_HOME}/.config/openbox/rc.xml" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!-- managed by OBS-Web-LXC setup.sh -->
<openbox_config xmlns="http://openbox.org/3.4/rc">
  <focus><focusNew>yes</focusNew><followMouse>no</followMouse></focus>
  <placement><policy>Smart</policy><center>yes</center></placement>
  <desktops><number>1</number></desktops>
  <applications>
    <application class="obs" type="normal">
      <decor>no</decor>
      <maximized>yes</maximized>
    </application>
  </applications>
</openbox_config>
EOF

# PipeWire: virtual audio device (no sound card in the container) for OBS / NDI audio
install -d "${OBS_HOME}/.config/pipewire/pipewire.conf.d"
cat > "${OBS_HOME}/.config/pipewire/pipewire.conf.d/10-obs-web-null-sink.conf" <<'EOF'
# managed by OBS-Web-LXC setup.sh
context.objects = [
  { factory = adapter
    args = {
      factory.name     = support.null-audio-sink
      node.name        = "obs-web-out"
      node.description = "OBS-Web virtual output"
      media.class      = Audio/Sink
      audio.position   = [ FL FR ]
      priority.session = 1000
    }
  }
]
EOF
chown -R "${OBS_USER}:${OBS_USER}" "${OBS_HOME}/.config"

# ---------------------------------------------------------------------------
log "Helper scripts"
cat > /usr/local/lib/obs-web-gpu <<'EOF'
#!/bin/sh
# Enables KasmVNC hardware 3D (DRI3) when the host GPU is passed into the container.
cfg="$HOME/.vnc/kasmvnc.yaml"
if [ -r /dev/dri/renderD128 ] && [ -w /dev/dri/renderD128 ]; then
  sed -i 's/^    hw3d: .*/    hw3d: true/' "$cfg"; echo "GPU: /dev/dri/renderD128 -> hw3d on"
else
  sed -i 's/^    hw3d: .*/    hw3d: false/' "$cfg"; echo "GPU: none -> software rendering"
fi
EOF
cat > /usr/local/lib/obs-web-wait-x <<'EOF'
#!/bin/sh
# waits up to 60 s for the X display of KasmVNC
for i in $(seq 1 120); do [ -S /tmp/.X11-unix/X1 ] && exit 0; sleep 0.5; done
echo "X display :1 not available" >&2; exit 1
EOF
cat > /usr/local/lib/obs-web-wait-audio <<'EOF'
#!/bin/sh
# waits up to 30 s for the PulseAudio socket of PipeWire – otherwise OBS creates a
# new scene collection without "Desktop Audio"
for i in $(seq 1 60); do [ -S "${XDG_RUNTIME_DIR}/pulse/native" ] && exit 0; sleep 0.5; done
echo "PipeWire pulse socket not available – starting OBS anyway" >&2; exit 0
EOF
cat > /usr/local/lib/obs-web-ndi-names <<'EOF'
#!/usr/bin/env python3
# decodes avahi service names (\032 = space, ...) and prints each NDI name once
import re, sys
names = {re.sub(r'\\(\d{3})', lambda m: chr(int(m.group(1))), l.strip()) for l in sys.stdin if l.strip()}
print('\n'.join(sorted(names)))
EOF
chmod 0755 /usr/local/lib/obs-web-gpu /usr/local/lib/obs-web-wait-x /usr/local/lib/obs-web-wait-audio /usr/local/lib/obs-web-ndi-names

# users / roles / protection (shared module, console command, panel)
install -d /usr/local/lib/obs-web-admin
install -m 0644 "${FILES_DIR}/obswebauth.py" /usr/local/lib/obs-web-admin/obswebauth.py
install -m 0750 "${FILES_DIR}/obs-web-auth" /usr/local/sbin/obs-web-auth
# network settings (DHCP / static IPv4 via .pve-ignore markers; panel section "Netzwerk")
install -m 0644 "${FILES_DIR}/obswebnet.py" /usr/local/lib/obs-web-admin/obswebnet.py
install -m 0750 "${FILES_DIR}/obs-web-net" /usr/local/sbin/obs-web-net
# updates (panel section "Updates", obs-web-update on the console)
install -m 0644 "${FILES_DIR}/obswebupdate.py" /usr/local/lib/obs-web-admin/obswebupdate.py
install -m 0750 "${FILES_DIR}/obs-web-update" /usr/local/sbin/obs-web-update

cat > /usr/local/sbin/obs-web-plugin-update <<EOF
#!/usr/bin/env bash
# Installs the latest Planning Center Live release into the Flatpak OBS (restart OBS afterwards).
set -euo pipefail

# Settings written by provision.py (OBSWEB_TIMEZONE, OBSWEB_LANGUAGE). Without the file the defaults apply.
if [ -f /root/obs-web/setup.env ]; then . /root/obs-web/setup.env; fi
export OBSWEB_LANGUAGE="${OBSWEB_LANGUAGE:-en-US}"
repo="${PCL_REPO}"
dest="${OBS_HOME}/.var/app/${APP}/config/obs-studio/plugins/planning-center-live"
tag="\$(curl -fsSL "https://api.github.com/repos/\${repo}/releases/latest" | jq -r .tag_name)"
cur="\$(cat "\${dest}/VERSION" 2>/dev/null || echo none)"
if [ "\${tag}" = "\${cur}" ] && [ "\${1:-}" != "--force" ]; then echo "Planning Center Live \${cur}: up to date"; exit 0; fi
tmp="\$(mktemp -d)"
curl -fsSL -o "\${tmp}/pcl.deb" "https://github.com/\${repo}/releases/download/\${tag}/planning-center-live-\${tag}-x86_64-linux-gnu.deb"
dpkg-deb -x "\${tmp}/pcl.deb" "\${tmp}/x"
install -d "\${dest}/bin/64bit" "\${dest}/data"
install -m 0755 "\${tmp}/x/usr/lib/x86_64-linux-gnu/obs-plugins/planning-center-live.so" "\${dest}/bin/64bit/"
cp -r "\${tmp}/x/usr/share/obs/obs-plugins/planning-center-live/." "\${dest}/data/"
echo "\${tag}" > "\${dest}/VERSION"
chown -R ${OBS_USER}:${OBS_USER} "${OBS_HOME}/.var"
rm -rf "\${tmp}"
echo "Planning Center Live \${cur} -> \${tag} (restart OBS: obs-web restart)"
EOF
chmod 0755 /usr/local/sbin/obs-web-plugin-update

cat > /usr/local/sbin/obs-web <<'EOF'
#!/usr/bin/env bash
# OBS-Web-LXC control: obs-web status|restart|stop|start|restart-all|logs|update|import-scenes
set -uo pipefail
u=obs; uid="$(id -u "$u")"
uctl() { runuser -u "$u" -- env XDG_RUNTIME_DIR="/run/user/$uid" systemctl --user "$@"; }
logdir="/home/$u/.var/app/com.obsproject.Studio/config/obs-studio/logs"
newest_log() { ls -t "$logdir" 2>/dev/null | head -1; }
# seconds since OBS was started; a large number if unknown
obs_age() {
  local t; t="$(uctl show --timestamp=unix -p ActiveEnterTimestamp --value obs.service 2>/dev/null)"; t="${t#@}"
  case "$t" in ''|*[!0-9]*) echo 999999 ;; *) echo $(( $(date +%s) - t )) ;; esac
}
# OBS writes a new log on every start: wait up to 45 s until it reports the NDI plugin
wait_ndi() {
  local old="$1" new
  for _ in $(seq 45); do
    new="$(newest_log)"
    [ -n "$new" ] && [ "$new" != "$old" ] && grep -q 'plugin loaded (full NDI features)' "$logdir/$new" && { sleep 3; return; }
    sleep 1
  done
}
case "${1:-status}" in
  status)
    printf '%-19s %s\n' "KasmVNC:" "$(uctl is-active kasmvnc.service)"
    printf '%-19s %s\n' "OBS:" "$(uctl is-active obs.service)"
    printf '%-19s %s\n' "Caddy:" "$(systemctl is-active caddy)"
    printf '%-19s %s\n' "Admin panel:" "$(systemctl is-active obs-web-admin)"
    printf '%-19s %s\n' "Avahi:" "$(systemctl is-active avahi-daemon)"
    printf '%-19s %s\n' "Access protection:" "$(python3 -c 'import json; c=json.load(open("/etc/obs-web/access.json")); print(("on" if c.get("enabled") else "off") + ", %d users" % len(c.get("users", [])))' 2>/dev/null || echo off)"
    printf '%-19s %s\n' "GPU:" "$([ -e /dev/dri/renderD128 ] && echo /dev/dri/renderD128 || echo 'none (software)')"
    lastlog="$logdir/$(newest_log)"
    printf '%-19s %s\n' "Renderer:" "$(grep -m1 -o 'OpenGL on adapter .*' "$lastlog" 2>/dev/null | sed 's/OpenGL on adapter //')"
    printf '%-19s %s\n' "NDI plugin:" "$(grep -q 'plugin loaded (full NDI features)' "$lastlog" 2>/dev/null && echo 'loaded (full NDI features)' || { [ "$(obs_age)" -lt 60 ] && echo 'starting …' || echo 'NOT loaded – see: obs-web logs'; })"
    printf '%-19s %s\n' "OBS-Web version:" "$(cat /usr/local/lib/obs-web-admin/VERSION 2>/dev/null || echo -)"
    printf '%-19s %s\n' "OBS version:" "$(flatpak info --system com.obsproject.Studio 2>/dev/null | awk -F': ' '/Version/{print $2; exit}')"
    printf '%-19s %s\n' "DistroAV:" "$(flatpak info --system com.obsproject.Studio.Plugin.DistroAV 2>/dev/null | awk -F': ' '/Version/{print $2; exit}')"
    printf '%-19s %s\n' "PCO Live:" "$(cat /home/$u/.var/app/com.obsproject.Studio/config/obs-studio/plugins/planning-center-live/VERSION 2>/dev/null || echo -)"
    ndi="$(timeout 4 avahi-browse -tpr _ndi._tcp 2>/dev/null | awk -F';' '/^=/{print $4}' | /usr/local/lib/obs-web-ndi-names)"
    own_prefix="$(hostname | tr '[:lower:]' '[:upper:]') ("
    own="$(printf '%s\n' "$ndi" | grep -F "$own_prefix" | paste -sd ',' - | sed 's/,/, /g')"
    others="$(printf '%s\n' "$ndi" | grep -v -F "$own_prefix" | grep -c . || true)"
    printf '%-19s %s\n' "NDI output:" "${own:-off}"
    printf '%-19s %s\n' "NDI sources:" "${others} on the network"
    printf '%-19s %s\n' "Network:" "$([ -f /etc/systemd/network/.pve-ignore.eth0.network ] && echo 'static (obs-web-net)' || echo 'DHCP')"
    for ip in $(hostname -I); do printf '%-19s %s\n' "URL:" "https://$ip/"; done
    printf '%-19s %s\n' "" "https://$(hostname).local/"
    ;;
  restart|stop|start) uctl "$1" obs.service; [ "$1" != stop ] && sleep 2; uctl is-active obs.service ;;
  restart-all)
    before="$(newest_log)"
    uctl restart kasmvnc.service obs.service; systemctl restart caddy
    wait_ndi "$before"; "$0" status ;;
  logs) journalctl _SYSTEMD_USER_UNIT=obs.service -n "${2:-80}" --no-pager ;;
  update)
    # OBS-Web, Ubuntu, OBS, DistroAV and plugin; makes a backup first and restarts OBS at the end
    exec /usr/local/sbin/obs-web-update run
    ;;
  import-scenes)
    # obs-web import-scenes <collection.json>  – OBS scene collection export (File: Scene Collection > Export)
    src="${2:-}"; [ -f "$src" ] || { echo "usage: obs-web import-scenes <file.json>"; exit 2; }
    jq -e '.name and .sources' "$src" >/dev/null || { echo "Not an OBS scene collection: $src"; exit 1; }
    dir=/home/$u/.var/app/com.obsproject.Studio/config/obs-studio/basic/scenes
    name="$(jq -r .name "$src")"; file="$(echo "$name" | tr -c 'A-Za-z0-9_-' '_' | sed 's/_*$//').json"
    uctl stop obs.service
    install -o "$u" -g "$u" -m 0644 "$src" "$dir/$file"
    python3 - "/home/$u/.var/app/com.obsproject.Studio/config/obs-studio/user.ini" "$name" "${file%.json}" <<'PY'
import configparser, sys
path, name, fname = sys.argv[1:]
cp = configparser.RawConfigParser(strict=False); cp.optionxform = str
cp.read(path, encoding='utf-8-sig')
if not cp.has_section('Basic'): cp.add_section('Basic')
cp.set('Basic', 'SceneCollection', name); cp.set('Basic', 'SceneCollectionFile', fname)
with open(path, 'w', encoding='utf-8') as f: cp.write(f, space_around_delimiters=False)
PY
    chown "$u:$u" "/home/$u/.var/app/com.obsproject.Studio/config/obs-studio/user.ini"
    uctl start obs.service
    echo "Scene collection '$name' imported and active ($file)."
    ;;
  *) echo "usage: obs-web status|restart|start|stop|restart-all|logs [n]|update|import-scenes <file.json>"; exit 2 ;;
esac
EOF
chmod 0755 /usr/local/sbin/obs-web

# ---------------------------------------------------------------------------
log "systemd user services"
udir="${OBS_HOME}/.config/systemd/user"
install -d "${udir}"
cat > "${udir}/kasmvnc.service" <<'EOF'
# managed by OBS-Web-LXC setup.sh
[Unit]
Description=KasmVNC display :1 for OBS (browser access via Caddy)

[Service]
Type=simple
ExecStartPre=-/usr/bin/vncserver -kill :1
ExecStartPre=-/bin/sh -c 'rm -f /tmp/.X1-lock /tmp/.X11-unix/X1'
ExecStartPre=/usr/local/lib/obs-web-gpu
ExecStart=/usr/bin/vncserver :1 -fg -autokill
ExecStop=-/usr/bin/vncserver -kill :1
Restart=always
RestartSec=3

[Install]
WantedBy=default.target
EOF
cat > "${udir}/obs.service" <<'EOF'
# managed by OBS-Web-LXC setup.sh
[Unit]
Description=OBS Studio (Flatpak) on display :1
After=kasmvnc.service pipewire.service wireplumber.service pipewire-pulse.service pipewire-pulse.socket
Requires=kasmvnc.service
Wants=pipewire.service wireplumber.service pipewire-pulse.service

[Service]
Type=simple
Environment=DISPLAY=:1
Environment=QT_QPA_PLATFORM=xcb
ExecStartPre=/usr/local/lib/obs-web-wait-x
ExecStartPre=/usr/local/lib/obs-web-wait-audio
# always start normally: remove the unclean-shutdown marker (OBS >= 32 has no flag for this)
ExecStartPre=/bin/rm -rf %h/.var/app/com.obsproject.Studio/config/obs-studio/.sentinel
ExecStart=/usr/bin/flatpak run com.obsproject.Studio
# flatpak moves OBS into its own scope (app-flatpak-…); stop it together with the service
ExecStopPost=-/bin/sh -c 'systemctl --user stop "app-flatpak-com.obsproject.Studio-*.scope"'
Restart=always
RestartSec=5
TimeoutStopSec=20

[Install]
WantedBy=default.target
EOF
chown -R "${OBS_USER}:${OBS_USER}" "${OBS_HOME}/.config"

# ---------------------------------------------------------------------------
log "Planning Center Live plugin"
/usr/local/sbin/obs-web-plugin-update || echo "WARN: plugin download failed (retry: obs-web-plugin-update)"

# ---------------------------------------------------------------------------
log "OBS-Web admin panel + Kasm client additions"
install -d /usr/local/lib/obs-web-admin/obs-web-static
install -m 0755 "${FILES_DIR}/obs-web-admin.py" /usr/local/lib/obs-web-admin/obs-web-admin.py
rm -f /usr/local/lib/obs-web-admin/obs-web-static/*
install -m 0644 "${FILES_DIR}"/obs-web-static/* /usr/local/lib/obs-web-admin/obs-web-static/
cat > /etc/systemd/system/obs-web-admin.service <<'EOF'
# managed by OBS-Web-LXC setup.sh
[Unit]
Description=OBS-Web admin panel (127.0.0.1:8445, via Caddy /obs-web/)
After=network.target

[Service]
ExecStart=/usr/bin/python3 /usr/local/lib/obs-web-admin/obs-web-admin.py
Restart=always
RestartSec=2
PrivateTmp=true

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable obs-web-admin.service >/dev/null 2>&1
systemctl restart obs-web-admin.service

cat > /usr/local/lib/obs-web-kasm-patch <<'EOF'
#!/bin/sh
# Loads the OBS-Web additions (brand, settings button, no fullscreen) into the KasmVNC web client.
# Re-applied automatically after kasmvncserver package updates (apt hook).
f=/usr/share/kasmvnc/www/index.html
[ -f "$f" ] || exit 0
grep -q '/obs-web/i18n.js' "$f" && exit 0
sed -i 's#<link rel="stylesheet" href="/obs-web/kasm.css"><script src="/obs-web/kasm.js" defer></script>##' "$f"  # version without i18n.js
sed -i 's#</head>#<link rel="stylesheet" href="/obs-web/kasm.css"><script src="/obs-web/i18n.js" defer></script><script src="/obs-web/kasm.js" defer></script></head>#' "$f"
EOF
chmod 0755 /usr/local/lib/obs-web-kasm-patch
/usr/local/lib/obs-web-kasm-patch
cat > /etc/apt/apt.conf.d/99obs-web-kasm <<'EOF'
// managed by OBS-Web-LXC setup.sh - keep the OBS-Web additions in the KasmVNC client after updates
DPkg::Post-Invoke { "[ -x /usr/local/lib/obs-web-kasm-patch ] && /usr/local/lib/obs-web-kasm-patch || true"; };
EOF
grep -q '/obs-web/kasm.js' /usr/share/kasmvnc/www/index.html && echo "Kasm client: OBS-Web additions active"

# ---------------------------------------------------------------------------
log "Browser access (Caddy)"
/usr/local/sbin/obs-web-auth apply

# ---------------------------------------------------------------------------
log "OBS defaults for headless operation"
# Only these keys are set – everything else (scenes, profiles, own settings) stays untouched.
# OBS is stopped only if something actually has to change (setup can run during operation).
obs_cfg="${OBS_HOME}/.var/app/${APP}/config/obs-studio"
install -m 0644 "${FILES_DIR}/obs-web-defaults.py" /usr/local/lib/obs-web-defaults.py
obs_config_needed=0
python3 /usr/local/lib/obs-web-defaults.py "${obs_cfg}" check || obs_config_needed=1
ls "${obs_cfg}/basic/scenes/"*.json >/dev/null 2>&1 || obs_config_needed=1
[ -f "${CONF_DIR}/.websocket-initialized" ] || obs_config_needed=1
obs_stopped=0
if [ "${obs_config_needed}" = 1 ]; then
  as_obs systemctl --user daemon-reload
  as_obs systemctl --user stop obs.service 2>/dev/null || true
  as_obs systemctl --user stop "app-flatpak-com.obsproject.Studio-*.scope" 2>/dev/null || true
  # OBS writes its config on exit – wait until it is really gone before patching
  for _ in $(seq 1 60); do pgrep -u "${OBS_USER}" -x obs >/dev/null || break; sleep 0.5; done
  if pgrep -u "${OBS_USER}" -x obs >/dev/null; then pkill -KILL -u "${OBS_USER}" -x obs; sleep 1; fi
  obs_stopped=1
  echo "OBS configuration updated (OBS was stopped for it)"
else
  echo "OBS configuration up to date (OBS keeps running)"
fi
install -d -o "${OBS_USER}" -g "${OBS_USER}" "${obs_cfg}" "${obs_cfg}/plugin_config/obs-websocket"
python3 /usr/local/lib/obs-web-defaults.py "${obs_cfg}" apply
# Default scene collection (only if none exists yet). OBS creates "Desktop Audio" only on its very first
# start – which we skip (FirstRun) to avoid the wizard – so the collection is written here.
install -d -o "${OBS_USER}" -g "${OBS_USER}" "${obs_cfg}/basic/scenes"
if ! ls "${obs_cfg}/basic/scenes/"*.json >/dev/null 2>&1; then
  python3 - "${obs_cfg}" <<'PY'
import configparser, json, os, sys, uuid
cfg = sys.argv[1]
coll = {
    "name": "OBS-Web",
    "current_scene": "Scene", "current_program_scene": "Scene",
    "scene_order": [{"name": "Scene"}],
    "sources": [{
        "id": "scene", "versioned_id": "scene", "name": "Scene", "uuid": str(uuid.uuid4()),
        "settings": {"items": [], "id_counter": 0, "custom_size": False},
        "enabled": True, "flags": 0, "mixers": 0, "volume": 1.0, "muted": False,
    }],
    "DesktopAudioDevice1": {
        "id": "pulse_output_capture", "versioned_id": "pulse_output_capture", "name": "Desktop Audio",
        "uuid": str(uuid.uuid4()), "settings": {"device_id": "default"},
        "enabled": True, "flags": 0, "mixers": 255, "volume": 1.0, "muted": False,
        "monitoring_type": 0, "sync": 0, "balance": 0.5,
    },
}
with open(os.path.join(cfg, "basic", "scenes", "OBS-Web.json"), "w", encoding="utf-8") as f:
    json.dump(coll, f, indent=4, ensure_ascii=False)
path = os.path.join(cfg, "user.ini")
cp = configparser.RawConfigParser(strict=False); cp.optionxform = str
cp.read(path, encoding="utf-8-sig")
if not cp.has_section("Basic"):
    cp.add_section("Basic")
cp.set("Basic", "SceneCollection", "OBS-Web")
cp.set("Basic", "SceneCollectionFile", "OBS-Web")
with open(path, "w", encoding="utf-8") as f:
    cp.write(f, space_around_delimiters=False)
PY
  echo "Default scene collection 'OBS-Web' created (scene + desktop audio)"
fi

# obs-websocket: enable once (port 4455, no password) – later changes in OBS (e.g. a password) are kept
ws="${obs_cfg}/plugin_config/obs-websocket/config.json"
if [ ! -f "${CONF_DIR}/.websocket-initialized" ]; then
  [ -f "${ws}" ] || echo '{}' > "${ws}"
  tmp="$(mktemp)"
  jq '.server_enabled = true | .server_port = 4455 | .auth_required = false | .alerts_enabled = false | .first_load = false'     "${ws}" > "${tmp}" && mv "${tmp}" "${ws}"
  touch "${CONF_DIR}/.websocket-initialized"
fi
chown -R "${OBS_USER}:${OBS_USER}" "${OBS_HOME}/.var"

# ---------------------------------------------------------------------------
log "Start services"
as_obs systemctl --user daemon-reload
as_obs systemctl --user enable kasmvnc.service obs.service >/dev/null 2>&1
if [ "${managed_before}" != "$(managed_files)" ]; then
  echo "Session configuration changed – restarting display and OBS"
  as_obs systemctl --user restart pipewire.service wireplumber.service pipewire-pulse.service 2>/dev/null || true
  as_obs systemctl --user restart kasmvnc.service
  as_obs systemctl --user restart obs.service
else
  as_obs systemctl --user is-active --quiet kasmvnc.service || as_obs systemctl --user start kasmvnc.service
  if [ "${obs_stopped}" = 1 ] || ! as_obs systemctl --user is-active --quiet obs.service; then
    as_obs systemctl --user start obs.service
  else
    echo "Display and OBS unchanged – no restart"
  fi
fi
# last step: the version counts as installed only after everything above has worked
for f in "${FILES_DIR}/../../VERSION" "${FILES_DIR}/../VERSION"; do
  if [ -f "${f}" ]; then install -m 0644 "${f}" /usr/local/lib/obs-web-admin/VERSION; break; fi
done
sleep 5
/usr/local/sbin/obs-web status
