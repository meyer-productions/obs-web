/* OBS-Web translations. English is the source language; {} stands for a value.
   window.OBSWEB: lang ("en" | "de"), t(text), setLang(lang), apply(root), switcher(element)
   Language: own choice (localStorage), otherwise the browser language. To add a language, add a dictionary. */
(() => {
  'use strict';
  const DICT = { de: {
    "Settings": "Einstellungen",
    "OBS-Web settings": "OBS-Web Einstellungen",
    "Sign out": "Abmelden",
    "Sign in": "Anmelden",
    "Signing in …": "Anmelden …",
    "OBS-Web – Sign in": "OBS-Web – Anmelden",
    "Please sign in": "Bitte anmelden",
    "Close (Esc)": "Schliessen (Esc)",
    "Close": "Schliessen",
    "Access protection": "Zugriffsschutz",
    "Off": "Aus",
    "On": "Ein",
    "Users": "Benutzer",
    "No users yet. Create an administrator first.": "Noch keine Benutzer. Lege zuerst einen Administrator an.",
    "Add user": "Benutzer hinzufügen",
    "Username": "Benutzername",
    "Role": "Rolle",
    "Password": "Passwort",
    "Repeat": "Wiederholen",
    "Add": "Hinzufügen",
    "Operator": "Bediener",
    "Viewer": "Zuschauer",
    "Operate OBS, manage users, access protection, network, updates and branding, restart OBS": "OBS bedienen, Benutzer, Zugriffsschutz, Netzwerk, Updates und Branding verwalten, OBS neu starten",
    "Operate OBS, restart OBS": "OBS bedienen, OBS neu starten",
    "Watch OBS only (no mouse or keyboard input)": "OBS nur ansehen (keine Maus- und Tastatureingaben)",
    "My password": "Mein Passwort",
    "New password": "Neues Passwort",
    "Change password": "Passwort ändern",
    "loading …": "wird geladen …",
    "Restart OBS": "OBS neu starten",
    "The browser connection stays open, OBS is back after a few seconds.": "Die Verbindung im Browser bleibt bestehen, OBS ist nach wenigen Sekunden wieder da.",
    "Updates": "Updates",
    "Please leave the container running. This takes a few minutes, the picture disappears briefly at the end.": "Bitte den Container laufen lassen. Das dauert einige Minuten, am Schluss ist das Bild kurz weg.",
    "Update now": "Jetzt aktualisieren",
    "Check again": "Erneut prüfen",
    "What is new": "Was ist neu",
    "Updates OBS-Web, Ubuntu, OBS, the NDI plugin and Planning Center Live, and restarts OBS. Scenes, profiles and settings are backed up first. Nothing is installed automatically.": "Aktualisiert OBS-Web, Ubuntu, OBS, das NDI-Plugin und Planning Center Live und startet OBS neu. Szenen, Profile und Einstellungen werden vorher gesichert. Automatisch wird nichts installiert.",
    "Installed version": "Installierte Version",
    "Latest version": "Neueste Version",
    "Last update": "Letztes Update",
    "unknown": "unbekannt",
    "{} · up to date": "{} · aktuell",
    "GitHub is not reachable.": "GitHub ist nicht erreichbar.",
    "Checking …": "Wird geprüft …",
    "Update finished, the page reloads …": "Update fertig, die Seite lädt neu …",
    "Update failed: {}": "Update fehlgeschlagen: {}",
    "Update now?\n\nOBS restarts: NDI outputs, streams and recordings are interrupted. Do not do this during an event.": "Jetzt aktualisieren?\n\nOBS startet neu: NDI-Ausgaben, Streams und Aufnahmen werden unterbrochen. Nicht während eines Anlasses ausführen.",
    "Preparing …": "Wird vorbereitet …",
    "Backing up scenes and settings …": "Szenen und Einstellungen werden gesichert …",
    "Looking for the latest version …": "Neueste Version wird gesucht …",
    "Downloading OBS-Web …": "OBS-Web wird heruntergeladen …",
    "Installing OBS-Web and system updates …": "OBS-Web und System-Updates werden installiert …",
    "Installing system updates …": "System-Updates werden installiert …",
    "Updating OBS and the NDI plugin …": "OBS und das NDI-Plugin werden aktualisiert …",
    "Restarting OBS …": "OBS wird neu gestartet …",
    "An update is already running.": "Es läuft bereits ein Update.",
    "The update could not be started.": "Das Update konnte nicht gestartet werden.",
    "The update was interrupted.": "Das Update wurde unterbrochen.",
    "The downloaded version is incomplete.": "Die heruntergeladene Version ist unvollständig.",
    "The download failed.": "Der Download ist fehlgeschlagen.",
    "Not enough disk space: at least 3 GB must be free.": "Zu wenig Speicherplatz: Mindestens 3 GB müssen frei sein.",
    "The installation failed.": "Die Installation ist fehlgeschlagen.",
    "The system updates failed.": "Die System-Updates sind fehlgeschlagen.",
    "The NDI library is missing after the update. OBS was not restarted.": "Die NDI-Bibliothek fehlt nach dem Update. OBS wurde nicht neu gestartet.",
    "Updating OBS took too long and was stopped. OBS is running, please try again later.": "Die Aktualisierung von OBS dauerte zu lange und wurde abgebrochen. OBS läuft, bitte später nochmals versuchen.",
    "OBS did not start after the update.": "OBS ist nach dem Update nicht gestartet.",
    "Unexpected error, see the log.": "Unerwarteter Fehler, siehe Protokoll.",
    "OBS-Web version": "OBS-Web-Version",
    "Network": "Netzwerk",
    "New network settings active – confirmation required": "Neue Netzwerkeinstellungen aktiv – Bestätigung nötig",
    "Keep settings": "Einstellungen behalten",
    "Revert now": "Jetzt zurücksetzen",
    "DHCP (automatic)": "DHCP (automatisch)",
    "Static": "Statisch",
    "IP address": "IP-Adresse",
    "Subnet mask": "Subnetzmaske",
    "Search domain": "Suchdomäne",
    "DNS server 1": "DNS-Server 1",
    "DNS server 2": "DNS-Server 2",
    "Apply": "Übernehmen",
    "Safety net: after “Apply” the previous address stays reachable for another 3 minutes. Open the new address in the browser and confirm there – otherwise OBS-Web restores the old settings automatically. Choose a static address outside the DHCP range. The setting applies inside the container; Proxmox keeps showing “DHCP”.": "Sicherheitsnetz: Nach «Übernehmen» bleibt die bisherige Adresse 3 Minuten zusätzlich erreichbar. Die neue Adresse im Browser öffnen und dort bestätigen – sonst stellt OBS-Web die alten Einstellungen automatisch wieder her. Eine statische Adresse ausserhalb des DHCP-Bereichs wählen. Die Einstellung gilt im Container; in Proxmox steht weiterhin «DHCP».",
    "Wordmark": "Schriftzug",
    "(login page and sidebar)": "(Login-Seite und Seitenleiste)",
    "Description": "Beschreibung",
    "(on the login page below “OBS-Web”, e.g. company / purpose)": "(auf der Login-Seite unter «OBS-Web», z. B. Firma / Zweck)",
    "Wordmark link": "Link des Schriftzugs",
    "(empty = no link)": "(leer = kein Link)",
    "Save": "Speichern",
    "Default": "Standard",
    "· Display:": "· Anzeige:",
    "NDI® is a registered trademark of Vizrt NDI AB ·": "NDI® ist eine eingetragene Marke von Vizrt NDI AB ·",
    "Delete": "Löschen",
    "Address assignment": "Adressvergabe",
    "e.g. 192.168.1.50": "z. B. 192.168.1.50",
    "e.g. 192.168.1.1": "z. B. 192.168.1.1",
    "e.g. company name · OBS control": "z. B. Firmenname · OBS-Steuerung",
    "Show password": "Passwort anzeigen",
    "Hide password": "Passwort verbergen",
    "Stay signed in (30 days)": "Angemeldet bleiben (30 Tage)",
    "Please enter username and password.": "Bitte Benutzername und Passwort eingeben.",
    "Sign-in failed.": "Anmeldung fehlgeschlagen.",
    "Not signed in": "Nicht angemeldet",
    "Signed in as {} · {}": "Angemeldet als {} · {}",
    "The password needs at least 8 characters.": "Das Passwort braucht mindestens 8 Zeichen.",
    "The passwords do not match.": "Die Passwörter stimmen nicht überein.",
    "Protection off – everybody on the network has full rights": "Zugriffsschutz aus – jede Person im Netzwerk hat volle Rechte",
    "On: sign-in through the login page, rights according to the role.": "Ein: Anmeldung über die Login-Seite, Rechte gemäss Rolle.",
    "Off: everybody on the network can operate OBS without signing in.": "Aus: Jede Person im Netzwerk kann OBS ohne Anmeldung bedienen.",
    "Off. Create an administrator first to switch it on.": "Aus. Zum Einschalten zuerst einen Administrator anlegen.",
    "(you)": "(du)",
    "New password for {} (at least 8 characters):": "Neues Passwort für {} (mindestens 8 Zeichen):",
    "Repeat the password:": "Passwort wiederholen:",
    "Delete user “{}”?": "Benutzer «{}» löschen?",
    "Password changed. Other devices using this account were signed out.": "Passwort geändert. Andere Geräte mit diesem Konto wurden abgemeldet.",
    "Switch access protection on? The login page appears afterwards.": "Zugriffsschutz einschalten? Anschliessend erscheint die Login-Seite.",
    "Switched on – please sign in …": "Eingeschaltet – Anmeldung folgt …",
    "Switched off.": "Ausgeschaltet.",
    "User created.": "Benutzer angelegt.",
    "Saved. Sidebar and login page show it on the next load.": "Gespeichert. Seitenleiste und Login-Seite zeigen es beim nächsten Laden.",
    "Defaults filled in – press “Save” to apply them.": "Standardwerte eingesetzt – mit «Speichern» übernehmen.",
    "static (OBS-Web)": "statisch (OBS-Web)",
    "Address": "Adresse",
    "No pending change any more (confirmed or reverted).": "Keine offene Änderung mehr (bestätigt oder zurückgesetzt).",
    "You are connected through the new address – it works. Finish with “Keep settings”.": "Du bist über die neue Adresse verbunden – sie funktioniert. Mit «Einstellungen behalten» abschliessen.",
    "Open the new address and confirm there (accept the certificate warning, sign in if asked):": "Neue Adresse öffnen und dort bestätigen (Zertifikatswarnung annehmen, ggf. anmelden):",
    "Waiting for an address from the DHCP server …": "Warte auf eine Adresse vom DHCP-Server …",
    "Setting up the new address …": "Neue Adresse wird eingerichtet …",
    "Automatic return to the previous settings in {}.": "Automatische Rückkehr zu den bisherigen Einstellungen in {}.",
    "Restoring the previous settings …": "Bisherige Einstellungen werden wiederhergestellt …",
    "Network not available: {}": "Netzwerk nicht verfügbar: {}",
    "Switch the network to {}?\n\nThe previous address stays active for another 3 minutes. Without confirmation through the new address the old settings are restored automatically.": "Netzwerk auf {} umstellen?\n\nDie bisherige Adresse bleibt 3 Minuten zusätzlich aktiv. Ohne Bestätigung über die neue Adresse werden die alten Einstellungen automatisch wiederhergestellt.",
    "Switch the network to DHCP?\n\nThe DHCP server assigns the new address. The previous address stays active for another 3 minutes.": "Netzwerk auf DHCP umstellen?\n\nDie neue Adresse vergibt der DHCP-Server. Die bisherige Adresse bleibt 3 Minuten zusätzlich aktiv.",
    "Checking and applying …": "Wird geprüft und angewendet …",
    "New network settings saved.": "Neue Netzwerkeinstellungen gespeichert.",
    "Restore the previous network settings now?": "Bisherige Netzwerkeinstellungen sofort wiederherstellen?",
    "Previous settings restored.": "Bisherige Einstellungen wiederhergestellt.",
    "running": "läuft",
    "stopped": "gestoppt",
    "error": "Fehler",
    "starting …": "startet …",
    "stopping …": "stoppt …",
    "Reachable at: {}": "Erreichbar unter: {}",
    "Status not available: {}": "Status nicht verfügbar: {}",
    "Restart OBS now?": "OBS jetzt neu starten?",
    "OBS is restarting …": "OBS startet neu …",
    "Error: {}": "Fehler: {}",
    "Administrators only": "Nur für Administratoren",
    "Invalid request": "Ungültige Anfrage",
    "Too many failed attempts – please wait a minute.": "Zu viele Fehlversuche – bitte eine Minute warten.",
    "Username or password is wrong.": "Benutzername oder Passwort ist falsch.",
    "No permission": "Keine Berechtigung",
    "Without access protection there is no own password.": "Ohne Zugriffsschutz gibt es kein eigenes Passwort.",
    "You cannot delete your own account.": "Das eigene Konto kann nicht gelöscht werden.",
    "Unknown action": "Unbekannte Aktion",
    "Please use a single line.": "Bitte ohne Zeilenumbruch.",
    "The link must start with https:// or http:// (or stay empty).": "Der Link muss mit https:// oder http:// beginnen (oder leer bleiben).",
    "Username: 1–32 characters, only letters, digits, dot, hyphen, underscore.": "Benutzername: 1–32 Zeichen, nur Buchstaben, Ziffern, Punkt, Bindestrich, Unterstrich.",
    "Unknown role.": "Unbekannte Rolle.",
    "Password: {} to {} characters.": "Passwort: {} bis {} Zeichen.",
    "User “{}” already exists.": "Benutzer «{}» existiert bereits.",
    "User not found.": "Benutzer nicht gefunden.",
    "The last administrator cannot be downgraded while access protection is on.": "Der letzte Administrator kann nicht herabgestuft werden, solange der Zugriffsschutz aktiv ist.",
    "The last administrator cannot be deleted while access protection is on.": "Der letzte Administrator kann nicht gelöscht werden, solange der Zugriffsschutz aktiv ist.",
    "Create an administrator first – only then can access protection be switched on.": "Zuerst einen Administrator anlegen – erst dann lässt sich der Zugriffsschutz einschalten.",
    "{}: not a valid IPv4 address.": "{}: keine gültige IPv4-Adresse.",
    "{}: this address is not allowed.": "{}: diese Adresse ist nicht zulässig.",
    "Subnet mask: e.g. 255.255.255.0 or 24.": "Subnetzmaske: z. B. 255.255.255.0 oder 24.",
    "Subnet mask: /8 to /30 are allowed (255.0.0.0 to 255.255.255.252).": "Subnetzmaske: erlaubt sind /8 bis /30 (255.0.0.0 bis 255.255.255.252).",
    "Unknown mode.": "Unbekannter Modus.",
    "IP address: the network or broadcast address is not possible.": "IP-Adresse: Netz- bzw. Broadcast-Adresse ist nicht möglich.",
    "Gateway {} is not in the network {}.": "Gateway {} liegt nicht im Netz {}.",
    "Gateway and IP address must not be the same.": "Gateway und IP-Adresse dürfen nicht gleich sein.",
    "At least one DNS server is required (often the gateway).": "Mindestens ein DNS-Server ist nötig (oft das Gateway).",
    "Search domain: only letters, digits, dot and hyphen.": "Suchdomäne: nur Buchstaben, Ziffern, Punkt und Bindestrich.",
    "A change is already waiting for confirmation.": "Es wartet bereits eine Änderung auf Bestätigung.",
    "No change compared to the current settings.": "Keine Änderung gegenüber den aktuellen Einstellungen.",
    "The address {} is already in use on the network.": "Die Adresse {} wird im Netzwerk bereits verwendet.",
    "There is no pending change.": "Es gibt keine offene Änderung.",
    "Please confirm through the new address – that proves it works.": "Bitte über die neue Adresse bestätigen – so ist sicher, dass sie funktioniert.",
    "DNS server": "DNS-Server",
    "Settings (access, users, status)": "Einstellungen (Zugriff, Benutzer, Status)",
    "Sign out ({})": "Abmelden ({})",
    "Admin panel": "Admin-Panel",
    "NDI plugin": "NDI-Plugin",
    "OBS version": "OBS-Version",
    "NDI output": "NDI-Ausgabe",
    "NDI sources": "NDI-Quellen",
    "on, {} users": "ein, {} Benutzer",
    "off, {} users": "aus, {} Benutzer",
    "none (software)": "keine (Software)",
    "loaded (full NDI features)": "geladen (alle NDI-Funktionen)",
    "starting …": "wird gestartet …",
    "NOT loaded – see: obs-web logs": "NICHT geladen – siehe: obs-web logs",
    "off": "aus",
    "{} on the network": "{} im Netz",
    "static (obs-web-net)": "statisch (obs-web-net)",
  } };
  const LANGS = ['en', ...Object.keys(DICT)];
  const KEY = 'obsweb_lang';
  const detect = () => {
    let l = null;
    try { l = localStorage.getItem(KEY); } catch (e) { /* storage blocked */ }
    if (LANGS.includes(l)) return l;
    const b = (navigator.language || 'en').slice(0, 2).toLowerCase();
    return LANGS.includes(b) ? b : 'en';
  };
  let lang = detect();
  let patterns = [];
  const prepare = () => {
    const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    patterns = Object.entries(DICT[lang] || {}).filter(([k]) => k.includes('{}'))
      .map(([k, v]) => [new RegExp('^' + k.split('{}').map(esc).join('([\\s\\S]+?)') + '$'), v]);
  };
  prepare();

  const t = (text) => {
    const d = DICT[lang];
    const s = String(text);
    const key = s.trim();
    if (!d || !key) return s;
    const wrap = (r) => s.replace(key, () => r);
    if (Object.hasOwn(d, key)) return wrap(d[key]);
    for (const [re, v] of patterns) {
      const m = re.exec(key);
      if (m) { let i = 1; return wrap(v.replace(/\{\}/g, () => t(m[i++]))); }
    }
    return s;
  };

  // translates the static HTML (text nodes and attributes); elements with data-notranslate are skipped
  const apply = (root) => {
    document.documentElement.lang = lang;
    document.title = t(document.title);
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let n = w.nextNode(); n; n = w.nextNode()) {
      if (!n.parentElement?.closest('script,style,[data-notranslate]')) {
        const key = n.data.replace(/\s+/g, ' ');
        const r = t(key);
        if (r !== key) n.data = r;
      }
    }
    root.querySelectorAll('[title],[aria-label],[placeholder]').forEach((el) => {
      for (const a of ['title', 'aria-label', 'placeholder']) if (el.hasAttribute(a)) el.setAttribute(a, t(el.getAttribute(a)));
    });
    root.querySelectorAll('template').forEach((x) => apply(x.content));
  };

  const setLang = (l) => { try { localStorage.setItem(KEY, l); } catch (e) { /* storage blocked */ } };

  const switcher = (el) => {
    for (const l of LANGS) {
      const b = document.createElement('button');
      b.type = 'button'; b.textContent = l.toUpperCase(); b.lang = l;
      b.setAttribute('aria-pressed', String(l === lang));
      b.addEventListener('click', () => { if (l !== lang) { setLang(l); location.reload(); } });
      el.append(b);
    }
  };

  window.OBSWEB = {
    get lang() { return lang; }, t, apply, setLang, switcher,
    refresh() { lang = detect(); prepare(); },
  };
})();
