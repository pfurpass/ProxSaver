<p align="center">
  <img src="templates/cluster.svg" alt="Animierter Server im Mondlicht" width="540">
</p>
<h1 align="center">ProxSaver</h1>
<p align="center">Energiesparregeln für Proxmox VE · Englisches Dashboard · MIT</p>

![Vom Messwert zur Abschaltung](docs/flow.svg)

## Installation auf dem Proxmox-Host

In der Shell des Proxmox-Nodes als root ausführen. Der Befehl lädt das Installationsskript aus dem öffentlichen Branch `main` und führt es mit Root-Rechten aus. Vorab lässt sich [install.sh](install.sh) prüfen.

```bash
curl -fsSL https://raw.githubusercontent.com/pfurpass/ProxSaver/main/install.sh | bash
```

Der Installer benötigt Proxmox VE mit Python ab 3.11, systemd, curl, IPv4 und Internetzugang. Er installiert Python-Abhängigkeiten in einer virtuellen Umgebung, richtet einen separaten Proxmox-API-Token mit Leserechten ein und startet den Dienst `proxsaver`. Git ist auf dem Host nicht erforderlich.

- **Anmeldung** über die ausgegebene HTTPS-Adresse auf Port 8000 mit `root@pam`. Proxmox prüft das Passwort über die Ticket-API. Optional kann ein OTP mitgesendet werden. Mehrstufige Challenges wie WebAuthn werden abgewiesen. Die lokale Sitzung endet nach 30 Minuten oder über **Sign out**.
- **Zertifikat** aus `/etc/pve/local/pveproxy-ssl.{pem,key}` oder `pve-ssl.{pem,key}`. Bei der Proxmox-CA die öffentliche Datei `/etc/pve/pve-root-ca.pem` über einen vertrauenswürdigen Kanal beziehen und prüfen. Das PAM-Passwort nur bei vertrauenswürdigem HTTPS eingeben. Keine privaten Schlüssel übertragen.
- **Konfiguration** in `/root/proxsaver/.env`. Weitere berechtigte PAM-Konten in `PAM_USERS` durch Kommas trennen. Alle zugelassenen Konten bedienen denselben API-Token und erhalten damit dieselben Dashboard-Rechte. Nach Änderungen `systemctl restart proxsaver` ausführen.
- **Updates** mit demselben Einzeiler. Einen bislang manuell gestarteten Prozess vorher beenden. Nur eine Instanz betreiben. Der Installer übernimmt vorhandene `.env` und `data/`, einschließlich eines aktiven Live-Modus. Bei einer älteren Installation für PAM zusätzlich `DASHBOARD_AUTH=pam` und `PAM_USERS=root@pam` setzen. Existiert schon ein Benutzer `proxsaver@pve` ohne lokale Konfiguration, bricht die Einrichtung ab.
- **Diagnose** mit `journalctl -u proxsaver -n 50`. Bei einem benutzerdefinierten Zertifikat muss der lokale Hostname zum Zertifikat passen.

## Schaltrechte für einzelne Gäste

Neue Installationen laufen mit `DRY_RUN=true`. Der Scheduler braucht für das Inventar `Sys.Audit` auf `/nodes` und `VM.Audit` auf `/vms`. Ein HTTP 403 bei einer Schaltaktion weist auf fehlende Rechte hin. Die PAM-Anmeldung ändert die API-Rechte nicht.

Vor der Freigabe den Dry-Run prüfen. Für echte Aktionen die Rolle einmalig anlegen und die beiden ACLs je Gast setzen. **101 durch die gewünschte VMID ersetzen.** Bereits aktive Regeln können nach einer Freigabe automatisch auslösen.

```bash
pveum role add ProxSaverPower -privs VM.PowerMgmt
pveum acl modify /vms/101 -user proxsaver@pve -role ProxSaverPower
pveum acl modify /vms/101 -token 'proxsaver@pve!dashboard' -role ProxSaverPower
```

Erst nach Prüfung der Regeln `DRY_RUN=false` setzen. Der optionale harte Stopp nach `SHUTDOWN_TIMEOUT` Sekunden kann Datenverlust verursachen und ist standardmäßig deaktiviert.

## Messung und Betrieb

### Dashboard

- **Overview** zeigt die Gäste des ausgewählten Nodes. Das räumliche Rack lässt sich mit Maus, Touch oder Pfeiltasten drehen, sofern reduzierte Bewegung im Betriebssystem ausgeschaltet ist. Die drei Einschübe sind eine Illustration. Der Ring daneben zeigt den Anteil laufender Gäste. Die vier Statuszeilen filtern die Tabelle. Mit `/` springst du in die Suche.
- **CPU und RAM** beziehen sich auf laufende Gäste mit Messwerten. CPU ist ihr ungewichteter Durchschnitt, RAM die Summe des belegten Speichers im Verhältnis zur Summe ihres zugewiesenen Speichers.
- **Netzwerk** summiert die verfügbaren Raten der laufenden Gäste. Der Verlauf entsteht beim Betrachten pro Node-Auswahl im Browsertab. Er enthält bis zu sechs Stunden und bleibt beim Neuladen im selben Tab erhalten, sofern Sitzungsspeicher verfügbar ist. Längere Messlücken bleiben frei. Maus oder Pfeiltasten zeigen einzelne Werte.
- **Schedules** zeigt pro Gast das tägliche Zeitfenster in der konfigurierten Zeitzone. Eine orange Spur über den ganzen Tag steht für eine aktive Regel ohne Zeitbeschränkung. Über „Rules“ öffnest du den Editor.
- **Log** zeigt die Ereignisse aller Nodes. Die Zeitstempel im Protokoll und Netzwerkdiagramm verwenden die lokale Browserzeit.

### Betriebsarten

| Dashboard | Bedeutung |
| --- | --- |
| DRY-RUN | Manuelle und automatische Aktionen werden simuliert. |
| LIVE | Bestätigte Aktionen werden an Proxmox gesendet. |
| Monitored | Die Regel ist aktiv und passt zum aktuellen Gastnamen. |
| Disabled | Der Gast bleibt sichtbar. Keine automatische Abschaltung. |
| Measuring / grace period | Die Messdauer oder die Mindestlaufzeit ist noch nicht erreicht. |

- CHECK_SECONDS bestimmt die Abfragefrequenz (Standard 60, mindestens 5). Die Oberfläche aktualisiert sich alle fünf Sekunden. Der Countdown gibt den frühesten Zeitpunkt an. Die Aktion erfolgt erst bei einer erfolgreichen Prüfung.
- CPU ist der zeitgewichtete Mittelwert der API-Stichproben. Traffic ist die Änderung von netin + netout in KiB je Sekunde. Alle aktivierten Grenzwerte müssen unterschritten sein. Überschreitet bereits das bisherige Teilfenster eine Schwelle, beginnt die Messung erneut. Ein erreichbarer Arbeitsplatz setzt sie ebenfalls zurück. Mindestens eine Prüfung ist erforderlich.
- Eine IP ohne Port nutzt ICMP, mit Port einen TCP-Verbindungsversuch vom ProxSaver-Host. Timeout oder abgelehnter Verbindungsaufbau zählen als unerreichbar. Firewalls und Netzstörungen können das Ergebnis verfälschen. Ping im Container vor dem Live-Betrieb testen. Ausführungsfehler blockieren die Aktion.
- TZ bestimmt das tägliche Fenster, auch über Mitternacht. Messungen laufen außerhalb weiter. Die Karenz richtet sich nach der Gast-Uptime. API-Ausfälle, Messlücken, Zählerrückgänge und Neustarts setzen die Messreihe zurück. Letzte Aktivität und Messwerte liegen im Arbeitsspeicher. SQLite speichert Regeln, Aufträge, Morgenstarts und die letzten 50.000 Logeinträge.
- Der Morgenstart setzt eine erfolgreiche automatische Aktion im Zeitfenster voraus. Er wird beim nächsten Check außerhalb des Fensters nachgeholt. Speichern einer Regel oder ein manueller Eingriff über ProxSaver löscht den vorgemerkten Start. Bei umbenannten Gästen muss die Regel neu bestätigt werden. Vor Wiederverwendung einer VMID die Regel deaktivieren.
- Suspend pausiert im RAM. Start setzt pausierte Gäste fort. Manche LXC-Versionen melden eingefrorene Container weiterhin als laufend. ProxSaver merkt sich eigene bestätigte Pausen anhand des Gastnamens und der Startzeit. Externe Änderungen können die Anzeige verfälschen. Für extern pausierte LXC steht „Resume“ bereit.
- Optional WEBHOOK_URL und WEBHOOK_KIND setzen. json sendet ein message-Feld, discord ein content-Feld und telegram die Felder chat_id und text. Für Telegram die vollständige sendMessage-URL mit Bot-Token und TELEGRAM_CHAT_ID eintragen. Versand nach erfolgreichem shutdown oder suspend. Keine Auslieferungsgarantie.
- Tests mit simulierten Gästen laufen nach Installation der Abhängigkeiten über `python3 -m unittest discover -s tests -v`.
