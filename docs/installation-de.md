# Zimmero mit Home Assistant verbinden

Du brauchst Home Assistant ab 2026.3, HACS und einen Zugang zu den Zimmero-Organisationseinstellungen. Home Assistant baut selbst eine HTTPS-Verbindung zu `dashboard.zimmero.app` auf. Eine Portfreigabe entfällt.

## 1. Zimmero installieren

1. Öffne in HACS das Menü oben rechts und wähle **Benutzerdefinierte Repositories**.
2. Trage `https://github.com/BavarianBits/zimmero-home-assistant` ein und wähle als Typ **Integration**.
3. Füge das Repository hinzu, suche in HACS nach **Zimmero** und lade die Integration herunter.
4. Starte Home Assistant neu.

Für einen lokalen Test kannst du alternativ den Ordner `custom_components/zimmero` vollständig in das Verzeichnis `custom_components` deiner Home-Assistant-Konfiguration kopieren und Home Assistant neu starten.

## 2. Zugangsdaten erstellen

1. Öffne in Zimmero **Verwaltung > Organisationseinstellungen > Home Assistant und Gebäudeautomation**.
2. Wähle das Haus und vergib einen eindeutigen Namen für die Installation.
3. Wähle **Zugangsdaten erstellen**. Kopiere die Client-Kennung und den einmalig sichtbaren API-Schlüssel. Bewahre ihn in einem Passwortmanager auf.

## 3. Haus hinzufügen

1. Öffne in Home Assistant **Einstellungen > Geräte & Dienste > Integration hinzufügen** und suche nach **Zimmero**.
2. Gib die Client-Kennung und den API-Schlüssel ohne den Zusatz `Bearer` ein. Die Einrichtung prüft beide Angaben.
3. Kontrolliere die Geräte des Hauses und seiner Zimmer. Wiederhole die Einrichtung mit einer eigenen Verbindung je weiterem Haus. Ein Haus lässt sich pro Installation einmal hinzufügen.

**Belegt** ist vom Check-in bis zum Check-out aktiv. Die geplanten Zeiten stammen aus den Hauseinstellungen und berücksichtigen die Zeitzone des Hauses. Sonderabsprachen über eine frühere Anreise verändern diese Standardzeiten nicht.

## 4. Heizung einrichten

Öffne **Einstellungen > Automatisierungen & Szenen > Blueprints**. Importiere die [Vorlage](../blueprints/automation/zimmero/heating.yaml) über die GitHub-Adresse der YAML-Datei. Alternativ kopierst du die Datei nach `blueprints/automation/zimmero/heating.yaml` unterhalb der Home-Assistant-Konfiguration und lädst die Automatisierungen neu.

Erstelle eine Automatisierung pro Zimmer. Wähle das Zimmergerät und Thermostate im Heizbetrieb mit einem einzelnen Sollwert. Gib Komforttemperatur und niedrigere Absenktemperatur in der Temperatureinheit von Home Assistant ein. Die Vorheizzeit wird in Minuten angegeben. Der Sensor **Zimmerstatus** muss aktiviert bleiben.

Vor der Anreise prüft die Vorlage den Zeitplan jede Minute. Bei einem erkannten Check-in setzt sie einmal die Komforttemperatur. Anschließend kann der Gast die Temperatur ändern. Auch nach einem Neustart oder einer unterbrochenen Verbindung bleibt die Einstellung im belegten Zimmer erhalten. Nach dem Check-out senkt die Vorlage die Temperatur ab. Bei einer erneuten Anreise am selben Tag stellt sie die Komforttemperatur ein.

Bei gesperrten, inaktiven oder unbekannten Zimmern bleibt der letzte Sollwert bestehen. Das gilt auch, wenn der Zimmerstatus noch **Belegt** anzeigt. Die Vorlage wechselt den Betriebsmodus eines Thermostats nie. Prüfe bei einer längeren Sperre die Temperatur am Gerät.

## 5. Optional einen Sonoff-Raumfühler verbinden

Wenn du einen SONOFF TRVZB mit Zigbee2MQTT nutzt, kannst du die Temperatur abseits des Heizkörpers messen. Die Heizvorlage legt den Sollwert fest. Eine zweite Automatisierung übermittelt die gemessene Raumtemperatur an das Ventil. Beide arbeiten unabhängig voneinander.

1. Öffne in Home Assistant das Gerät des TRVZB. Prüfe, ob **External temperature input** in °C und **Temperature sensor select** verfügbar sind. Aktiviere die Entitäten bei Bedarf. Fehlen sie, prüfe die [Gerätebeschreibung bei Zigbee2MQTT](https://www.zigbee2mqtt.io/devices/TRVZB.html).
2. Importiere die [Vorlage für den Raumfühler](https://github.com/BavarianBits/zimmero-home-assistant/blob/main/blueprints/automation/zimmero/sonoff_trvzb.yaml). Für den lokalen Test kannst du die Datei neben `heating.yaml` kopieren und die Automatisierungen neu laden.
3. Erstelle eine Automatisierung pro Ventil. Wähle bei **Room temperature** die Temperatur des separaten Raumfühlers. Wähle darunter die beiden Entitäten desselben Ventils aus Schritt 1. In der Heizvorlage für das Zimmer wählst du die Klimaentität dieses Ventils.
4. Führe die Fühlervorlage einmal aus. Vergleiche den Messwert mit **External temperature input**. Als Temperaturquelle sollte anschließend `remote_temperature` oder bei älteren Versionen `external` erscheinen. Überprüfe auch, ob eine Änderung am Thermostat während des Aufenthalts erhalten bleibt.

Die Vorlage sendet bei Temperaturänderungen, beim Start und alle fünf Minuten. Sie wartet vor dem Umschalten bis zu 15 Sekunden auf den passenden Wert am Eingang. Meldet der Fühler 30 Minuten lang keinen Wert oder ist er nicht erreichbar, stoppt die Übertragung bis zur nächsten gültigen Meldung. Prüfe am Testventil, wie es bei einem Ausfall auf seinen eingebauten Fühler zurückgreift. Deaktiviere die Fühlervorlage, bevor du dauerhaft den eingebauten Fühler auswählst.

Für eine gemeinsame Ansicht kannst du die [Beispielkarte](room-card.yaml) in den Code-Editor einer manuellen Dashboard-Karte kopieren. Ersetze die vier Entitätskennungen durch Zimmerstatus, Temperatur, Luftfeuchtigkeit und Thermostat des Zimmers. Die Luftfeuchtigkeit dient zur Anzeige. Die Messwerte bleiben in deinem Smart Home.

## Zugang ändern und Fehler beheben

* Wähle in Zimmero **Schlüssel erneuern**. Der alte Schlüssel verliert sofort seine Gültigkeit. Öffne die Benachrichtigung zur erneuten Anmeldung in Home Assistant und hinterlege die Zugangsdaten desselben Hauses.
* **Zugang widerrufen** deaktiviert die Verbindung endgültig. Für eine spätere Verbindung brauchst du neue Zugangsdaten. Entferne den Eintrag auch in Home Assistant, wenn du ihn dauerhaft stilllegst.
* Bei einem Netzausfall oder einer vorübergehenden Zugriffssperre versucht Home Assistant den Abruf automatisch mit den bisherigen Schlüsseln erneut. Prüfe bei anhaltenden Fehlern die ausgehende HTTPS-Verbindung und den letzten erfolgreichen Zugriff in Zimmero.
* Ohne veröffentlichten Putzplan bleibt die Anzahl der zu reinigenden Zimmer unbekannt. Ein fehlender Anreisetermin kann auch bei bestehender Verbindung normal sein.
