<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/banner-dark-1280x320.png">
    <img src="docs/brand/banner-light-1280x320.png" alt="OBS-Web – the full OBS Studio in your browser" width="100%">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/meyer-productions/obs-web/actions/workflows/build.yml"><img src="https://github.com/meyer-productions/obs-web/actions/workflows/build.yml/badge.svg" alt="Build"></a>
  <a href="https://github.com/meyer-productions/obs-web/releases/latest"><img src="https://img.shields.io/github/v/release/meyer-productions/obs-web?color=e4002b" alt="Release"></a>
  <img src="https://img.shields.io/badge/Proxmox%20VE-LXC-e57000" alt="Proxmox VE, LXC">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-3ddc84" alt="MIT license"></a>
</p>

<p align="center"><b>English</b> · <a href="README.de.md">Deutsch</a></p>

OBS-Web runs OBS Studio in a small Proxmox container and shows its complete interface in the browser. It was built as an [NDI®](https://ndi.video/) router: sources in, scenes built, program out as NDI again, without a dedicated PC or a Windows VM. Close the browser and OBS keeps running.

![OBS in the browser with the OBS-Web sidebar](docs/screenshots/browser-en.png)
<sub>The OBS window in this picture is a drawing with demo data. The sidebar is the real one.</sub>

## What you get

- **The real OBS.** Docks, plugins, studio mode, scene collections: everything works as on a desktop, for several people at once.
- **NDI built in.** DistroAV is installed and checked, sources are found through mDNS.
- **Planning Center overlays.** The OBS plugin [Planning Center Live](https://github.com/meyer-productions/planning-center-live) is preinstalled: countdown, run sheet and clock.
- **Users and roles.** Administrator, operator and viewer. Viewers can watch and cannot click or type.
- **Network settings with a safety net.** Change from DHCP to a static address in the browser. Without confirmation the old address returns after 3 minutes.
- **Comes back by itself.** OBS restarts about 5 seconds after a crash, without the safe mode question.
- **Updates in the panel.** Shows new versions and installs them on request, with a backup of scenes and settings first. Never on its own.
- **GPU optional.** With `/dev/dri/renderD128` passed through, OBS and the display render in hardware.
- **Ready for remote control.** obs-websocket on port 4455, for example for Bitfocus Companion.
- **English and German**, switchable in the panel, with your own wordmark on the sign-in page.

| Sign in | Users and access |
|---|---|
| ![Sign-in page](docs/screenshots/login-en.png) | ![Users and roles](docs/screenshots/users-en.png) |
| **Status** | **Network with safety net** |
| ![Status](docs/screenshots/status-en.png) | ![Network change waiting for confirmation](docs/screenshots/network-en.png) |

## Installation

You need Proxmox VE with internet access. 4 cores, 4 GB RAM and 16 GB disk are a good start.

> [!WARNING]
> Right after the installation access protection is **off** and obs-websocket has **no password**. Install OBS-Web in a trusted network only and create an administrator first. Never expose it to the internet directly.

### In an existing container

Create an unprivileged Ubuntu 24.04 container with `nesting=1`, open its console as root and run:

```bash
apt update && apt install -y git
git clone https://github.com/meyer-productions/obs-web.git
bash obs-web/scripts/setup.sh
```

### Or let the script create the container

From your computer, with Python 3 and SSH, through the Proxmox API:

```bash
git clone https://github.com/meyer-productions/obs-web.git && cd obs-web
cp .env.example .env                  # Proxmox host, token, node, container values
python scripts/provision.py check     # read only
python scripts/provision.py create
```

The rights the API token needs are listed in the [manual](docs/manual.md#api-token).

### First steps

1. Open `https://<container-ip>/` and accept the self-signed certificate.
2. Open the sidebar on the left, then **Settings**.
3. Create an administrator and switch **Access protection** on.
4. In OBS, set a password under **Tools > WebSocket Server Settings**.

Everything else is in the **[manual](docs/manual.md)**: roles, network, GPU, updates, commands and troubleshooting.

## How it works

```mermaid
flowchart LR
  subgraph IN["NDI sources"]
    direction TB
    A1["Cameras"]
    A2["Slides and lyrics PC"]
    A3["Other NDI devices"]
  end
  subgraph BOX["OBS-Web"]
    direction TB
    S["OBS Studio<br/>scenes and layouts"]
    L["Planning Center Live<br/>countdown, run sheet, clock"]
    L --> S
  end
  subgraph OUT["NDI receivers"]
    direction TB
    Z1["Stage and foyer screens"]
    Z2["Streaming PC or recorder"]
  end
  PC(["Planning Center Services"]) -. API .-> L
  A1 & A2 & A3 == NDI ==> S
  S == "NDI program" ==> Z1 & Z2
  U(["Browser"]) -. "operate" .-> BOX
```

1. **NDI in.** DistroAV finds the NDI sources on your network. In OBS you add them as **NDI Source**, as on any PC.
2. **Build the picture.** Combine cameras, slides and overlays in scenes, and switch them in the browser or by remote control.
3. **NDI out.** The program goes back onto the network as a new NDI source. Every screen, switcher or streaming PC that receives NDI can use it.

The container has to be in the same network as the NDI devices, because sources are found over mDNS.

### Countdown and run sheet from Planning Center

The setup also installs **[Planning Center Live](https://github.com/meyer-productions/planning-center-live)**, our OBS plugin for Planning Center Services LIVE. It shows the current item with the remaining time, a big countdown, the run sheet or a clock as an overlay. Together with the NDI output you get, for example, a stage display without an extra PC.

To use it, enter your token under **Tools > Planning Center Live settings** and add the source **Planning Center Live** to a scene. If you don't use Planning Center, simply ignore the plugin.

## Try the panel without a container

```bash
pip install bcrypt
python tools/demo_server.py     # http://localhost:8445/  admin / demo-demo
```

## Licenses

OBS-Web is released under the [MIT license](LICENSE). The setup downloads [OBS Studio](https://obsproject.com/), [DistroAV](https://distroav.org/), [Planning Center Live](https://github.com/meyer-productions/planning-center-live) and [KasmVNC](https://github.com/kasmtech/KasmVNC) (GPL-2.0) and [Caddy](https://caddyserver.com/) (Apache-2.0) from their publishers. They are not part of this repository. The Montserrat font is included under the [OFL 1.1](LICENSES/OFL-1.1-Montserrat.txt).

NDI® is a registered trademark of Vizrt NDI AB, see [ndi.video](https://ndi.video/). The NDI runtime comes with its own license terms. This project is not affiliated with Vizrt NDI AB, the OBS Project, Kasm Technologies or Proxmox.

Made by [meyer.productions](https://meyer.productions/), AI driven.
