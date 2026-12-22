# Roborock Q5 Pro Local

Eine unabhängige HACS-Integration für Home Assistant, zugeschnitten auf
den **Roborock Q5 Pro (roborock.vacuum.a72)**, Firmware 02.04.66.
Version **0.1.0 · experimentell**. Die Kommunikation dieser Integration
läuft ausschließlich über das lokale Roborock-1.0-Protokoll (TCP 58867).
Sie enthält weder Cloud-Anmeldung noch MQTT- oder Internet-Fallback.

> Kein Root, kein Flashen. Ein bereits mit WLAN eingerichteter Roborock
> und sein lokaler 16-Byte-Schlüssel sind erforderlich. Der Schlüssel ist
> nicht die Seriennummer und nicht der Mi Home Token.
> Der Betrieb mit dieser Firmware ist noch nicht an einem echten Roboter
> getestet. Bitte die Basisfunktionen zuerst einzeln prüfen.

## Funktionen

| Entität | Funktion |
|---|---|
| Staubsauger | Start, Pause, Stop, Rückkehr zur Station, Ortung, Spot-Reinigung |
| Saugleistung | Quiet, Balanced, Turbo, Max, Max+ |
| Sensoren | Akku, gereinigte Fläche, aktuelle Reinigungsdauer, Fehlercode |
| Wartungsdiagnose | Betriebszeit von Haupt-/Seitenbürste, Filter und Sensoren (falls geliefert) |
| Schalter | Bitte nicht stören, mit vorhandener Zeitplanung (falls unterstützt) |
| Auswahl | Gespeicherte Stockwerkkarte wechseln (falls unterstützt) |
| Diagnose | Lokaler Verbindungszustand und Statuscodes, ohne Schlüssel/IP |
| Automationen | Lokale Standard-HA-Aktionen und ausgewählte Raum-/Zonen-RPCs |

Neue Entitäten erscheinen im normalen Gerätebereich von Home Assistant.
Die offizielle Roborock-Integration wird nicht überschrieben; beide
können zum Test nebeneinander installiert sein. Nicht gleichzeitig
widersprüchliche Befehle senden.

## Installation über HACS

1. HACS in Home Assistant öffnen, oben rechts das Drei-Punkte-Menü öffnen.
2. **Benutzerdefinierte Repositories** wählen.
3. Repository eintragen: `https://github.com/mksp1996/roborock-q5-pro-local`
4. Kategorie **Integration** wählen und hinzufügen.
5. **Roborock Q5 Pro Local** herunterladen, Home Assistant neu starten.
6. Einstellungen → Geräte & Dienste → Integration hinzufügen → **Roborock Q5 Pro Local**.
7. Lokale IPv4-Adresse (z. B. aus dem Router), einen Namen und den lokalen
   Geräteschlüssel eingeben. Die Einrichtung prüft die Verbindung mit
   einem verschlüsselten `get_status`-Aufruf, ohne den Roboter zu bewegen.

Zielversion: Home Assistant ab 2025.10; aktuelle Version empfohlen.
Die Integration nutzt die bereits in Home Assistant vorhandene
`cryptography`-Bibliothek.

### Lokalen Schlüssel erhalten

Die offizielle Roborock-Integration benötigt bereits einen Geräteschlüssel.
Je nach Home-Assistant-Version kann er in einem Roborock-Cache unter
`/config/.storage/` enthalten sein. Der optionale Helfer
[`tools/find_local_key.py`](tools/find_local_key.py) sucht **nur lesend**
in Roborock-Dateien dieses Ordners nach 16-Byte-Geräteschlüsseln.

Die Datei lokal auf deinem Home-Assistant-Host (Terminal mit Zugriff
auf /config, Python 3 erforderlich) oder auf einem privaten Backup
ausführen:

```bash
python3 find_local_key.py --config /config
```

Der Schlüssel bleibt in deinem Terminal und wird nicht hochgeladen.
Wenn kein Cache-Schlüssel gefunden wird, nutze eine vorhandene lokale
Roborock-Konfiguration oder die Werkzeuge aus
[python-roborock](https://github.com/Python-roborock/python-roborock), um
die Gerätedaten deines eigenen Kontos zu erhalten. Das einmalige
Beschaffen des Schlüssels kann eine Cloud-Anmeldung voraussetzen.
Es gibt keinen Cloud-Login in dieser Integration.

**Niemals** einen Local Key, ein vollständiges Storage-Backup, eine
Seriennummer oder Cloud-Zugangsdaten in GitHub-Issues veröffentlichen.

### Manuelle Installation

Alternativ nur den Ordner `custom_components/roborock_q5_local` in
`/config/custom_components/` kopieren. Danach HA neu starten und
die Integration über die Benutzeroberfläche hinzufügen.

## Lokal / offline: Grenzen

* Der Roboter muss von Home Assistant über seine lokale IPv4 und TCP
  58867 erreichbar sein. Eine DHCP-Reservierung ist empfehlenswert.
* Keine Live-Kartengrafik, cloudbasierte Routinen, Geräte-Onboarding
  oder OTA-Updates in diesem Projekt. Die Kartenauswahl wechselt nur
  bereits gespeicherte Karten.
* Einige Roborock-Firmwares benötigen weiterhin eine Cloud-Verbindung,
  um ihren eigenen Netzwerkbetrieb aufrechtzuerhalten; die Integration
  allein ändert daran nichts. Für vollständigen Betrieb des Roboters
  in einem isolierten Netz existiert der separate
  [Roborock Local Server](https://github.com/Python-roborock/local_roborock_server).
  Dort gibt es einen [Kompatibilitätsbericht für Q5 Pro 02.04.66](https://github.com/Python-roborock/local_roborock_server/issues/97).
* Fehlende optionale Daten werden als nicht verfügbar angezeigt.
  Unbekannte Zustände werden nicht als erfolgreiche Reinigung ausgegeben.
* Es werden keine Firmware- oder Geräte-IDs aus Screenshots fest codiert.
  Der Local Key wird wie andere HA-Integrationsgeheimnisse in der
  HA-Konfiguration gespeichert. Sichere Backups entsprechend schützen.

## Automatisierungen

```yaml
action: vacuum.start
target:
  entity_id: vacuum.roborock_q5_pro_local
```

Entity-ID gegebenenfalls an deine Installation anpassen. Für die
optionale Raumreinigung mit bekannter Segment-ID (hier nur Beispiel 16):

```yaml
action: vacuum.send_command
target:
  entity_id: vacuum.roborock_q5_pro_local
data:
  command: app_segment_clean
  params:
    - segments: [16]
      repeat: 1
```

Die Segment-IDs sind gerätespezifisch. Der Client erlaubt über
`send_command` nur die Reinigungs-RPCs `app_segment_clean`,
`app_zoned_clean` und `app_goto_target`.

## Fehlerbehebung

* **Keine Verbindung:** lokale IP, WLAN, VLAN-Firewall und TCP 58867
  prüfen. Nicht über Portweiterleitung ins Internet freigeben.
* **Ungültige Antwort:** Schlüssel und 1.0-Protokoll überprüfen.
* **Neue IP-Adresse:** Integration über das Drei-Punkte-Menü neu
  konfigurieren, denselben Schlüssel erneut eingeben.
* **Keine DND- oder Kartenauswahl:** die Firmware stellt die
  benötigten lokalen RPCs möglicherweise nicht bereit.
* **Nach WLAN-Reset:** Local Key kann sich ändern; dann den Eintrag
  entfernen und neu anlegen.

## Entwicklung & Status

Der Paketcodec und LAN-Client werden offline mit Python-Unittests und
einem simulierten TCP-Roboter getestet. Diese Tests ersetzen keine
Prüfung auf realer Hardware oder in einer laufenden HA-Installation.

```bash
python3 -m pip install cryptography
python3 -m unittest discover -s tests -v
```

Protokollreferenzen:
[python-roborock (Apache-2.0)](https://github.com/Python-roborock/python-roborock),
[Roborock 1.0 Protokoll](https://sources.debian.org/src/python-roborock/2.16.1-1/roborock/protocol.py/),
[Q5-Pro-Statusbeispiel](https://github.com/home-assistant/core/issues/145859).
Dieses Projekt nutzt eine eigene schlanke Implementierung des LAN-Clients
und ist kein offizielles Produkt von Roborock oder Home Assistant.

**Lizenz:** MIT.
