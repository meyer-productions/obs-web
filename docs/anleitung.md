# Anleitung OBS-Web

[English](manual.md) · [Zurück zum README](../README.de.md)

## Im Alltag

- `https://<container-ip>/` oder `https://obs-web.local/` öffnen. OBS passt sich dem Browserfenster an.
- Mehrere Personen können gleichzeitig verbunden sein und sehen dasselbe Bild.
- Im Vollbild (F11) kommen auch Tastenkürzel wie Ctrl+W bei OBS an.
- Den Browser zu schliessen beendet OBS nicht.

## Benutzer und Rollen

Seitenleiste > **Einstellungen**. Es gibt keine Standardbenutzer. Der Schutz lässt sich einschalten, sobald ein Administrator existiert.

| Rolle | Darf |
|---|---|
| **Administrator** | OBS bedienen, Benutzer, Schutz, Netzwerk und Branding verwalten, OBS neu starten |
| **Bediener** | OBS bedienen, OBS neu starten, eigenes Passwort ändern |
| **Zuschauer** | nur zusehen, eigenes Passwort ändern |

- Solange der Schutz aus ist, haben alle im Netzwerk volle Rechte.
- Eine Sitzung endet nach 12 Stunden ohne Nutzung, mit «Angemeldet bleiben» nach 30 Tagen.
- Ein neues Passwort meldet alle anderen Geräte dieses Benutzers ab.
- 5 falsche Versuche innert 5 Minuten sperren die Anmeldung von diesem Gerät für 60 Sekunden.

Unter **Branding** setzt du Schriftzug, Beschreibung und Link für Login-Seite und Seitenleiste.

## Netzwerk

Unter **Netzwerk** wählst du DHCP oder eine feste Adresse. Öffne nach **Übernehmen** die neue Adresse und klicke dort auf **Einstellungen behalten**. Sonst gelten nach 3 Minuten wieder die alten Einstellungen, auch nach einem Neustart.

Wähle eine feste Adresse ausserhalb des DHCP-Bereichs. Die Einstellung gilt im Container, Proxmox zeigt deshalb weiterhin den Wert aus der eigenen Konfiguration.

## GPU

Ohne GPU rechnet OBS in Software und braucht deutlich mehr CPU. Durchreichen darf nur `root@pam`, darum in der Shell des Proxmox-Nodes:

```bash
ls -l /dev/dri                                        # renderD128 muss vorhanden sein
pct set <CTID> --dev0 /dev/dri/renderD128,gid=993     # 993: im Container mit "getent group render" prüfen
pct reboot <CTID>
```

`obs-web status` zeigt danach die GPU als Renderer statt llvmpipe. Rückgängig: `pct set <CTID> --delete dev0`, dann neu starten.

## Befehle im Container

| Befehl | Wirkung |
|---|---|
| `obs-web status` | Dienste, Schutz, GPU, NDI, Versionen, Adressen |
| `obs-web restart` | OBS neu starten, der Browserzugang bleibt |
| `obs-web restart-all` | OBS, Anzeige und Caddy neu starten |
| `obs-web logs [n]` | letzte Meldungen des OBS-Dienstes |
| `obs-web update` | sichern, dann OBS-Web, Ubuntu, OBS, DistroAV und Plugin aktualisieren; **startet OBS neu** |
| `obs-web-update` | installierte und neueste Version anzeigen |
| `obs-web-update log` | Ausgabe des letzten Updates |
| `obs-web-update backups` | Sicherungen vor den Updates auflisten |
| `obs-web-update restore <Datei>` | Szenen, Profile und Einstellungen zurückholen; startet OBS neu |
| `obs-web import-scenes <datei.json>` | Szenensammlung importieren und aktivieren |
| `obs-web-plugin-update [--force]` | nur das Plugin Planning Center Live aktualisieren |
| `obs-web-auth` | Schutz und Benutzer anzeigen |
| `obs-web-auth user add <name> <rolle>` | Benutzer anlegen: `admin`, `operator` oder `viewer` |
| `obs-web-auth user passwd <name>` | neues Passwort setzen |
| `obs-web-auth user role <name> <rolle>` | Rolle ändern |
| `obs-web-auth user del <name>` | Benutzer löschen |
| `obs-web-auth on` / `off` | Schutz ein oder aus |
| `obs-web-net` | Netzwerkzustand anzeigen |
| `obs-web-net dhcp` | zurück auf DHCP, sofort |
| `obs-web-net static <IP>/24 <Gateway> <DNS>` | feste Adresse, sofort |
| `obs-web-net confirm` / `revert` | Änderung aus dem Panel bestätigen oder verwerfen |

OBS-Logdateien: `/home/obs/.var/app/com.obsproject.Studio/config/obs-studio/logs/`

## Updates

Im Panel unter **Updates** (nur Administratoren) oder mit `obs-web update` im Container. OBS-Web sucht auf GitHub nach einer neuen Version, installiert aber nie etwas von selbst.

Ein Update sichert zuerst Szenen, Profile und Einstellungen von OBS, aktualisiert dann OBS-Web, Ubuntu, OBS, das NDI-Plugin und Planning Center Live und startet am Schluss OBS neu. NDI-Ausgaben, Streams und Aufnahmen werden dabei unterbrochen, also nicht während eines Anlasses starten. Mindestens 3 GB Speicherplatz müssen frei sein.

Der Schritt für OBS und das NDI-Plugin kann mehrere Minuten dauern. Meldungen wie `Cannot change ownership` sind dort normal. OBS-Web prüft danach die NDI-Bibliothek selbst und startet OBS nur neu, wenn sie vorhanden ist. Hängt der Schritt länger als 30 Minuten, bricht OBS-Web ihn ab, startet OBS neu und meldet es. Mitlesen: `tail -f /var/lib/obs-web/update.log`.

Die letzten fünf Sicherungen liegen in `/var/lib/obs-web/backups`. Sie können Stream-Schlüssel enthalten und sind nur für root lesbar. Wer ganz zum vorherigen Stand zurück können will, macht vorher in Proxmox einen Snapshot oder ein Backup des Containers.

**Von 1.0.0 aus**, das noch keinen Updater hat, oder von Hand: Im Ordner des Repositorys `git pull`, danach im Container `bash scripts/setup.sh` oder vom Computer aus `python scripts/provision.py setup`. OBS startet nur neu, wenn sich etwas Wesentliches geändert hat.

Meldet die Shell nach `pct enter` «obs-web: command not found», hilft der ganze Pfad: `/usr/local/sbin/obs-web`.

`python scripts/provision.py recreate --yes` **löscht den Container** und baut ihn neu auf. Exportiere vorher deine Szenensammlung.

## API-Token

Für `provision.py`. Lege den Pool `obs-web`, einen Benutzer und einen Token an und gib dem Token diese Rechte:

| Pfad | Rolle |
|---|---|
| `/pool/obs-web` | eigene Rolle mit `VM.Allocate`, `VM.Audit`, `VM.Console`, `VM.PowerMgmt`, `VM.Config.CPU`, `VM.Config.Memory`, `VM.Config.Disk`, `VM.Config.Network`, `VM.Config.Options`, `VM.Snapshot`, `VM.Backup` |
| `/` | `PVEAuditor` |
| Speicher der Disk | `PVEDatastoreUser` |
| Speicher der Templates | eigene Rolle mit `Datastore.AllocateTemplate`, `Datastore.Audit` |
| `/sdn/zones/localnetwork` | `PVESDNUser` |

Zeitzone und OBS-Sprache stehen in `.env` als `OBSWEB_TIMEZONE` und `OBSWEB_LANGUAGE`. Bei einer Installation ohne `provision.py` schreibst du beide Zeilen vor `setup.sh` nach `/root/obs-web/setup.env`. Ohne Angabe gelten UTC und Englisch.

## Fehlersuche

| Symptom | Versuchen |
|---|---|
| Seite lädt nicht | `obs-web status`. Hat die Adresse gewechselt? |
| Schwarzes Bild im Browser | `obs-web restart-all` |
| OBS fehlt | `obs-web logs`, dann `obs-web restart` |
| NDI-Quellen fehlen | `avahi-browse -tr _ndi._tcp`. Ist der Sender im gleichen Netz? |
| Browser-Quelle bleibt schwarz | OBS > Einstellungen > Erweitert: Browser-Hardwarebeschleunigung muss aus sein |
| Passwort vergessen | Proxmox-Konsole: `obs-web-auth user passwd <name>` oder `obs-web-auth off` |
| Netzwerk nicht erreichbar | Proxmox-Konsole: `obs-web-net dhcp` |
| «Cannot change ownership» zu `libndi_licenses.txt` beim Update | im unprivilegierten Container harmlos |

## Sicherheit

KasmVNC und das Panel sind nur auf `127.0.0.1` erreichbar, der Zugriff läuft immer über HTTPS. Passwörter werden als bcrypt-Hash gespeichert. `setup.sh` kann man gefahrlos nochmals ausführen: Szenen, Profile, Benutzer und Zertifikat bleiben erhalten.
