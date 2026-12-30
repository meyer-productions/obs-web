<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/banner-dark-1280x320.png">
    <img src="docs/brand/banner-light-1280x320.png" alt="OBS-Web – das volle OBS Studio im Browser" width="100%">
  </picture>
</p>

<p align="center"><a href="README.md">English</a> · <b>Deutsch</b></p>

OBS-Web lässt OBS Studio in einem kleinen Proxmox-Container laufen und zeigt die komplette Oberfläche im Browser. Entstanden ist es als [NDI®](https://ndi.video/)-Router: Quellen rein, Szenen bauen, Programm wieder als NDI raus, ohne eigenen PC und ohne Windows-VM. Wer den Browser schliesst, beendet OBS nicht.

![OBS im Browser mit der Seitenleiste von OBS-Web](docs/screenshots/browser-de.png)
<sub>Das OBS-Fenster in diesem Bild ist eine Zeichnung mit Demodaten. Die Seitenleiste ist echt.</sub>

## Was es kann

- **Das echte OBS.** Docks, Plugins, Studiomodus und Szenensammlungen funktionieren wie am PC, auch für mehrere Personen gleichzeitig.
- **NDI ist dabei.** DistroAV wird installiert und geprüft, Quellen werden über mDNS gefunden.
- **Einblendungen aus Planning Center.** Das OBS-Plugin [Planning Center Live](https://github.com/meyer-productions/planning-center-live) ist vorinstalliert: Countdown, Ablauf und Uhr.
- **Benutzer und Rollen.** Administrator, Bediener und Zuschauer. Zuschauer sehen zu und können weder klicken noch tippen.
- **Netzwerk mit Sicherheitsnetz.** Im Browser von DHCP auf eine feste Adresse wechseln. Ohne Bestätigung gilt nach 3 Minuten wieder die alte.
- **Kommt von selbst zurück.** Nach einem Absturz ist OBS nach rund 5 Sekunden wieder da, ohne Frage nach dem abgesicherten Modus.
- **Updates im Panel.** Zeigt neue Versionen an und installiert sie auf Knopfdruck, mit Sicherung von Szenen und Einstellungen. Nie von selbst.
- **GPU nach Wunsch.** Mit durchgereichtem `/dev/dri/renderD128` rechnen OBS und Anzeige in Hardware.
- **Fernsteuerbar.** obs-websocket auf Port 4455, zum Beispiel für Bitfocus Companion.
- **Deutsch und Englisch**, im Panel umschaltbar, mit eigenem Schriftzug auf der Login-Seite.

| Anmeldung | Benutzer und Zugriff |
|---|---|
| ![Login-Seite](docs/screenshots/login-de.png) | ![Benutzer und Rollen](docs/screenshots/users-de.png) |

![Status und Netzwerk](docs/screenshots/status-de.png)

## Installation

Du brauchst Proxmox VE mit Internetzugang. 4 Kerne, 4 GB RAM und 16 GB Speicher sind ein guter Anfang.

> [!WARNING]
> Direkt nach der Installation ist der Zugriffsschutz **aus**, und obs-websocket hat **kein Passwort**. Installiere OBS-Web nur in einem vertrauenswürdigen Netz und lege zuerst einen Administrator an. Stelle es nie direkt ins Internet.

### In einem bestehenden Container

Lege einen unprivilegierten Container mit Ubuntu 24.04 und `nesting=1` an, öffne die Konsole als root und starte:

```bash
apt update && apt install -y git
git clone https://github.com/meyer-productions/obs-web.git
bash obs-web/scripts/setup.sh
```

### Oder das Skript legt den Container an

Von deinem Computer aus, mit Python 3 und SSH, über die Proxmox-API:

```bash
git clone https://github.com/meyer-productions/obs-web.git && cd obs-web
cp .env.example .env                  # Proxmox-Host, Token, Node, Werte für den Container
python scripts/provision.py check     # nur lesen
python scripts/provision.py create
```

Welche Rechte der API-Token braucht, steht in der [Anleitung](docs/anleitung.md#api-token).

### Erste Schritte

1. `https://<container-ip>/` öffnen und das selbst signierte Zertifikat annehmen.
2. Links die Seitenleiste öffnen, dann **Einstellungen**.
3. Einen Administrator anlegen und den **Zugriffsschutz** einschalten.
4. In OBS unter **Werkzeuge > WebSocket-Servereinstellungen** ein Passwort setzen.

Alles Weitere steht in der **[Anleitung](docs/anleitung.md)**: Rollen, Netzwerk, GPU, Updates, Befehle und Fehlersuche.

## So funktioniert es

```mermaid
flowchart LR
  subgraph IN["NDI-Quellen"]
    direction TB
    A1["Kameras"]
    A2["PC mit Folien und Liedtexten"]
    A3["Weitere NDI-Geräte"]
  end
  subgraph BOX["OBS-Web"]
    direction TB
    S["OBS Studio<br/>Szenen und Layouts"]
    L["Planning Center Live<br/>Countdown, Ablauf, Uhr"]
    L --> S
  end
  subgraph OUT["NDI-Empfänger"]
    direction TB
    Z1["Bildschirme auf Bühne und im Foyer"]
    Z2["Streaming-PC oder Recorder"]
  end
  PC(["Planning Center Services"]) -. API .-> L
  A1 & A2 & A3 == NDI ==> S
  S == "NDI-Programm" ==> Z1 & Z2
  U(["Browser"]) -. "bedienen" .-> BOX
```

1. **NDI rein.** DistroAV findet die NDI-Quellen in deinem Netz. In OBS fügst du sie wie am PC als **NDI-Quelle** hinzu.
2. **Bild bauen.** Kameras, Folien und Einblendungen in Szenen kombinieren und im Browser oder per Fernsteuerung umschalten.
3. **NDI raus.** Das Programm geht als neue NDI-Quelle zurück ins Netz. Jeder Bildschirm, Mischer oder Streaming-PC mit NDI-Empfang kann es verwenden.

Der Container muss im gleichen Netz wie die NDI-Geräte sein, weil Quellen über mDNS gefunden werden.

### Countdown und Ablauf aus Planning Center

Das Setup installiert auch **[Planning Center Live](https://github.com/meyer-productions/planning-center-live)**, unser OBS-Plugin für Planning Center Services LIVE. Es blendet den aktuellen Programmpunkt mit Restzeit, einen grossen Countdown, den Ablauf oder eine Uhr ein. Zusammen mit der NDI-Ausgabe entsteht so zum Beispiel eine Bühnenanzeige ohne zusätzlichen PC.

Dafür trägst du unter **Werkzeuge > Planning Center Live Einstellungen** dein Token ein und fügst einer Szene die Quelle **Planning Center Live** hinzu. Wer Planning Center nicht nutzt, ignoriert das Plugin einfach.

## Panel ohne Container ausprobieren

```bash
pip install bcrypt
python tools/demo_server.py     # http://localhost:8445/  admin / demo-demo
```

## Lizenzen

OBS-Web steht unter der [MIT-Lizenz](LICENSE). Das Setup lädt [OBS Studio](https://obsproject.com/), [DistroAV](https://distroav.org/), [Planning Center Live](https://github.com/meyer-productions/planning-center-live) und [KasmVNC](https://github.com/kasmtech/KasmVNC) (GPL-2.0) sowie [Caddy](https://caddyserver.com/) (Apache-2.0) bei den Herausgebern herunter. Sie sind nicht Teil dieses Repositorys. Die Schrift Montserrat liegt unter der [OFL 1.1](LICENSES/OFL-1.1-Montserrat.txt) bei.

NDI® ist eine eingetragene Marke von Vizrt NDI AB, siehe [ndi.video](https://ndi.video/). Für die NDI-Runtime gelten eigene Lizenzbedingungen. Dieses Projekt steht in keiner Verbindung zu Vizrt NDI AB, dem OBS Project, Kasm Technologies oder Proxmox.

Von [meyer.productions](https://meyer.productions/), AI driven.
