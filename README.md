# Sungrow-Steuerung für WT32-ETH01 (ESP32, ESP-IDF 5.5.x)

Vollständige Firmware: Weboberfläche im Heimnetz per **WLAN** (DHCP), Modbus-TCP zum Sungrow-SH-RT über den
**LAN-Anschluss direkt am Wechselrichter**, Wallbox (Modbus und OCPP 1.6-J), Verlauf, OTA-Update, Einstellungen im Flash.

## Netzkonzept

| Anschluss | Aufgabe | Adresse |
|---|---|---|
| LAN-Kabel (WT32) | direkt zum Wechselrichter; der ESP32 ist dort DHCP-Server | ESP 192.168.200.1, Wechselrichter bekommt 192.168.200.2 |
| WLAN (Station) | Heimnetz: Weboberfläche, Wallbox (Modbus/OCPP), Zeit | per DHCP vom Router |
| WLAN-Hotspot `SG-Steuer-<MAC>` | nur zur Einrichtung (Passwort `sungrow2026`) | 192.168.4.1 |

Der Wechselrichter ist aus dem Heimnetz über die WLAN-IP des ESP32 auf eigenen Ports erreichbar (TCP-Weiterleitung,
unabhängig von der Datenerfassung; abschaltbar unter *Optionen → Wechselrichter im Heimnetz*):

| Port am ESP32 | Ziel am Wechselrichter |
|---|---|
| 1502 | Modbus-TCP (502) |
| 8080 | Web-Oberfläche (80) |
| 8443 | https (443) |

Die Weiterleitung hat keinen Passwortschutz (Modbus kann lesen und schreiben). Höchstens 6 Verbindungen gleichzeitig.

Im Wechselrichter muss DHCP aktiv sein (Werkseinstellung). Der Wechselrichter hat so keinen Zugang zum Heimnetz
oder Internet. Das Heimnetz darf nicht das Netz 192.168.200.x verwenden (sonst `ETH_NET_IP` in `main.c` ändern).

## Bauen und flashen

Den Inhalt dieses Ordners in dein Projekt kopieren (bestehende Dateien ersetzen), dann in der ESP-IDF-Konsole:

```
idf.py fullclean
idf.py build
idf.py -p COMx flash monitor
```

`idf.py fullclean` löscht `build\` und `sdkconfig`; dadurch übernimmt `sdkconfig.defaults` alle nötigen Einstellungen
(4-MB-Flash, Partitionstabelle mit zwei OTA-Slots, Rollback, **WebSocket-Unterstützung für OCPP**).
Wer `sdkconfig` behalten will, aktiviert die Option einmal per `idf.py menuconfig`:
*Component config → HTTP Server → WebSocket server support*.
Ohne diese Option läuft alles außer OCPP (Warnungen „defined but not used“ beim Bauen).

Alternativ per OTA: `build\sungrow_wt32.bin` unter *Optionen → Firmware-Update* hochladen. Die Partitionstabelle
ändert sich dabei nicht; falls sie sich gegenüber deiner alten unterscheidet, einmal per Kabel flashen.

## Erste Schritte

1. LAN-Kabel vom WT32 zum Wechselrichter stecken, WT32 mit Strom versorgen.
2. Am Handy mit dem Hotspot `SG-Steuer-<MAC>` verbinden (Passwort `sungrow2026`). Die Seite `http://192.168.4.1` leitet beim ersten Start auf die WLAN-Einrichtung (Login: `admin` / `admin`).
3. Heimnetz wählen, Passwort eingeben, *Verbinden*. Die neue IP erscheint auf der Ergebnisseite, unter *Info* und im Router (Name `sungrow-steuer`). Etwa 2 Minuten nach dem Verbinden schaltet sich der Hotspot ab; fehlt das WLAN später 60 Sekunden, kommt er zurück.
4. Passwort ändern. Unter *Optionen* ist die Wechselrichter-IP vorbelegt (192.168.200.2); Wallbox-IP (Heimnetz) optional.
5. OCPP: in der Wallbox `ws://<WLAN-IP>/ocpp` als Server eintragen.

## Dateien

| Datei | Zweck |
|---|---|
| `main/main.c` | gesamte Firmware |
| `main/CMakeLists.txt`, `CMakeLists.txt` | Build (Projektname `sungrow_wt32`) |
| `partitions.csv` | 4 MB: NVS, otadata, phy_init, ota_0, ota_1 |
| `sdkconfig.defaults` | Voreinstellungen (gelten nur ohne vorhandene `sdkconfig`) |
