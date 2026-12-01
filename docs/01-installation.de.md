# Installation

*[English](01-installation.md) · [Nederlands](01-installation.nl.md)*

## Was du brauchst

Pro Batterie zwei Sensoren, die du so gut wie sicher schon hast:

* den **Ladezustand** (SOC, %);
* die **DC-Leistung der Batterie** (W oder kW), gemessen auf der Batterieseite, nicht auf der AC- bzw. Netzseite.

Du musst **keine Sensoren anlegen**. Beim Hinzufügen einer Batterie durchsucht die Integration Home Assistant und schlägt pro Batterie die passenden Sensoren vor.

Welche Modelle und Anbindungen funktionieren: siehe [Supported batteries](05-supported-batteries.md) (Englisch).

**Plus oder Minus musst du nicht einstellen.** Manche Integrationen zeigen Laden als positiven Wert, andere als negativen. Beim ersten vollständigen Laden oder Entladen erkennt die Überwachung das selbst und dreht das Vorzeichen bei Bedarf um. Du bekommst dann eine Meldung. Du kannst das Vorzeichen auch fest einstellen.

## Integration installieren

**Über HACS**

[![In HACS in deinem Home Assistant öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=satscan1&repository=marstek-capacity-monitor&category=integration)

Dieser Button öffnet den Monitor direkt in HACS in deinem eigenen Home Assistant. Oder ohne Button:

1. Suche in HACS nach **Marstek Capacity Monitor**.
2. Lade ihn herunter und starte Home Assistant neu.

In HACS nicht gefunden? Füge ihn als benutzerdefiniertes Repository hinzu: drei Punkte → *Benutzerdefinierte Repositories* → URL dieses Repos, Typ *Integration*. Mach dann mit Schritt 2 weiter.

**Von Hand**

Kopiere `custom_components/marstek_capacity_monitor` nach `/config/custom_components/` und starte neu.

**Batterie hinzufügen**

Gehe zu **Einstellungen → Geräte & Dienste → Integration hinzufügen → Marstek Capacity Monitor**.

Steht die Knopfreihe schon auf deinem Dashboard, kann ein Administrator auch den Knopf **Batterie hinzufügen** nutzen (nach **Einstellungen**). Home Assistant fragt zuerst, ob du die Integration einrichten willst; danach folgen dieselben Schritte. Ein blauer Punkt auf dem Knopf bedeutet, dass der Monitor in Home Assistant eine Batterie findet, die noch nicht gemessen wird; das **(i)** daneben nennt, welche. Für den Punkt zählen Kopien nicht: ein Ladezustand aus einem Template-Sensor und Sensoren am Gerät (oder mit dem Leistungssensor) einer Batterie, die du schon misst. Im Dialog zum Hinzufügen stehen sie trotzdem. Prüfe, ob es keine Kopie der Sensoren einer Batterie ist, die du schon misst.

1. Wähle eine gefundene Batterie oder wähle die Sensoren selbst („✎ Sensoren selbst wählen“).
2. Prüfe den kurzen Code (`mt1` … `mt9`), den Namen und die beiden Sensoren. Optional: höchste und niedrigste Zellspannung für die [Zellbalance](03-how-it-works.md#cell-balance) (Englisch). Sie werden ausgefüllt, wenn die Suche sie findet.
3. Wähle das Modell und gib das Datum der Inbetriebnahme ein. Bei einem bekannten Modell (Venus E v1/v2, v3, 4.0, Max oder Pro, Venus C oder Venus D) werden die Herstellerdaten für dich ausgefüllt (Venus D und Venus E Pro: auch die Anzahl der Packs). Bei einem anderen Modell gibst du die Herstellerdaten selbst ein.
   Eine **Venus C** kann sich mit demselben Code melden wie eine Venus E v1/v2. Wähle dann selbst **Venus C**, auch wenn Venus E v1 / v2 schon ausgewählt ist.

Alle Herstellerdaten kannst du später über das Zahnrad ⚙ auf der Karte ändern.

Beim Hinzufügen schaut die Integration im Verlauf von Home Assistant (meist die letzten 10 Tage) nach, ob es schon eine vollständige Entladung gab. Wenn ja, gibt es sofort eine erste Messung. Sonst zeigt die Batterie **sammelt Daten** bis zur ersten vollständigen Entladung (≥ 95 % → ≤ 15 %). Die Statuszeile auf der Karte zeigt dir den nächsten Schritt.

## Karten hinzufügen

Ab Version 0.4.0 bringt die Integration ihre eigenen Karten mit. Du musst nichts zusätzlich installieren: kein button-card und keine Vorlagen. Füge zuerst mindestens eine Batterie hinzu. Starte danach Home Assistant neu und lade die Seite im Browser neu (Strg+F5, auf dem Mac Cmd+Shift+R); das gilt auch nach jedem Update.

### Von selbst in der Seitenleiste (ab 0.5.1)

Nach dem Hinzufügen der ersten Batterie und einem Neustart steht **Batteriekapazität** von selbst in der Seitenleiste, mit allen deinen Batterien (1 bis 9, in der [Aufteilung](06-dashboard-gallery.de.md) der Galerie). Du musst nichts einstellen. Dieses Dashboard änderst du nicht; für eine eigene Aufteilung erstellst du selbst ein Dashboard wie unten beschrieben.

- **Ausschalten:** Zahnrad ⚙ auf der Karte → **Menüeintrag in der Seitenleiste**. Ist er bei einer Batterie aus, verschwindet der ganze Menüeintrag.
- **Ausgeblendet oder an der falschen Stelle?** Halte **Home Assistant** oben in der Seitenleiste gedrückt (oder gehe in dein Profil → Seitenleiste anpassen). Dort blendest du Einträge wieder ein, aus oder verschiebst sie. Das gilt pro Gerät: auf dem Handy stellst du es separat ein.
- Hast du schon ein eigenes Dashboard unter `/marstek-capacity`, lässt der Monitor es in Ruhe.

### Am schnellsten: Dashboard mit einem Klick

1. Gehe zu **Einstellungen → Dashboards → Dashboard hinzufügen**.
2. Wähle unten bei **Community-Dashboards** die Option **Marstek battery capacity**.
3. Gib ihm einen Namen (zum Beispiel *Batteriekapazität*) und klicke auf **Erstellen**.

Das Dashboard ordnet deine Batterien von selbst so an wie in der [Galerie](06-dashboard-gallery.de.md#aufteilung), für 1 bis 9 Batterien. Fügst du später eine Batterie hinzu, erscheint sie ebenfalls von selbst.

Diese Auswahl gibt es ab Home Assistant 2026.5. Mit einer älteren Version: Lege ein **Neues Dashboard von Grund auf** an, öffne es, klicke auf den **Stift**, dann auf die **drei Punkte → Raw-Konfigurationseditor**, ersetze alles durch diese zwei Zeilen und speichere:

```yaml
strategy:
  type: custom:marstek-capacity
```

### Einzelne Karten in deinem eigenen Dashboard

Öffne dein Dashboard, klicke auf den **Stift** und dann auf **Karte hinzufügen**. Suche nach **Marstek**:

- **Marstek capacity (battery)**: eine Batterie, mit Diagramm. Ohne weitere Einstellungen zeigt sie deine erste Batterie.
- **Marstek capacity (overview)**: alle Batterien pro Monat.
- **Marstek capacity (button row)** (ab 2.0.0): siehe [Die Knopfreihe](06-dashboard-gallery.de.md#die-knopfreihe-ab-200).

Die Karten erkennen deine Batterien, ihre Namen und die Sprache von Home Assistant selbst. Möchtest du etwas ändern, geht das im Code-Editor der Karte:

```yaml
type: custom:marstek-capacity-card
battery: mt2        # Code der Batterie (siehe Sensornamen, z. B. sensor.marstek_mt2_capacity_pct)
name: Garage        # anderer Name auf der Karte
months: 6           # Anzahl der Monate im Trend
lang: de            # de, en oder nl; Standard ist die Sprache von Home Assistant
```

Bei der Übersicht kannst du wählen, welche Batterien sie zeigt: `batteries: [mt1, mt2]`.

Wie du die Karten anordnest und was alles auf der Karte bedeutet: [06 – Dashboard und Galerie](06-dashboard-gallery.de.md).

### Mit button-card (wie vor 0.4.0)

Nutzt du schon die button-card-Karten, funktionieren sie weiter. Umsteigen musst du nicht, du kannst aber: die neuen Karten sehen genauso aus. Die button-card-Vorlagen kennen ab 0.4.0 auch `lang: de`; füge dafür die neue Datei [`marstek_capacity_templates.yaml`](../dashboard/button-card/marstek_capacity_templates.yaml) erneut ein.

Diese Karten brauchen [button-card](https://github.com/custom-cards/button-card). Installiere es zuerst: in HACS nach **button-card** suchen → **Herunterladen**, danach die Seite im Browser neu laden (Strg+F5).

#### Fertiges Dashboard mit button-card

In [`dashboard/ready-made/de/`](../dashboard/ready-made/de/) liegt für jede Anzahl Batterien ein komplettes Dashboard: `1-batterie.yaml` bis `9-batterien.yaml`. Alles ist enthalten, in der [Aufteilung](06-dashboard-gallery.de.md#aufteilung) der Galerie.

1. Gehe zu **Einstellungen → Dashboards → Dashboard hinzufügen → Neues Dashboard von Grund auf**. Gib ihm einen Namen, zum Beispiel *Batteriekapazität*, und öffne es.
2. Klicke oben rechts auf den **Stift**, dann auf die **drei Punkte → Raw-Konfigurationseditor**.
3. Öffne die Datei für deine Anzahl Batterien auf GitHub, kopiere alles (Schaltfläche *Copy raw file*) und ersetze damit den gesamten Inhalt des Editors (Strg+A, dann Strg+V).
4. Hast du beim Hinzufügen die vorgeschlagenen Codes `mt1`, `mt2`, … behalten? Dann musst du nichts ändern. Sonst ersetze sie durch deine eigenen Codes; du findest sie in den Sensornamen, z. B. `sensor.marstek_mt1_capacity_pct`. Die Namen auf den Karten änderst du bei `name:`.
5. Klicke auf **Speichern** und schließe den Editor.

#### In einem bestehenden Dashboard

1. **Vorlagen (einmal pro Dashboard):** Öffne das Dashboard, klicke auf den **Stift**, dann auf die **drei Punkte → Raw-Konfigurationseditor**. Kopiere alles aus [`marstek_capacity_templates.yaml`](../dashboard/button-card/marstek_capacity_templates.yaml) und füge es ganz oben ein, über der Zeile `views:`. Steht dort schon eine Zeile `button_card_templates:` (von anderen Karten)? Dann füge nur den Teil darunter ein, direkt unter deinen vorhandenen Vorlagen. Speichern und den Editor schließen.
2. **Karten:** Noch im Bearbeitungsmodus **Karte hinzufügen** → ganz unten **Manuell**. [`examples.yaml`](../dashboard/button-card/examples.yaml) enthält zwei Beispiele, getrennt durch eine Zeile `---`: zuerst die Übersicht aller Batterien, danach die Karte für eine Batterie. Füge jeweils ein Beispiel ein, nicht die ganze Datei. Ersetze überall `mt1` durch deinen eigenen Code und speichere. Der Text folgt der Sprache von Home Assistant; für eine feste Sprache füge `lang: de`, `lang: en` oder `lang: nl` unter `variables` hinzu. Wiederhole das pro Batterie und für die Übersicht.

Wie du die Karten anordnest und was alles auf der Karte bedeutet: [06 – Dashboard und Galerie](06-dashboard-gallery.de.md).

#### Nur Standardkarten von Home Assistant

In [`dashboard/standard/`](../dashboard/standard/) liegen eine Entitätenkarte und ein Statistikdiagramm („Noch verfügbar“ im Vergleich zur Herstellerangabe, pro Monat), die mit den Standardkarten von Home Assistant funktionieren. Hinzufügen wie in Schritt 2 von *In einem bestehenden Dashboard*.

## EMS-Anbindung

*Ab 2.0.0.* Nutzt du weitere SatScan-Apps in Home Assistant, kann der Monitor seine Ergebnisse mit diesen Apps teilen. **Der Schalter ist standardmäßig aus.** Nutzt du keine anderen SatScan-Apps, lass ihn einfach aus: Der Monitor misst und arbeitet dann genau wie ohne die Anbindung.

### Was sie macht

Ist die Anbindung an, teilt der Monitor für jede Batterie:

* die **Kapazität** (kWh): die gemessene Kapazität, wenn die letzte Messung höchstens 7 Tage alt ist. Sonst teilt er die nutzbare Kapazität aus deinen Einstellungen und gibt an, dass es die Einstellung ist;
* die Zahl der **Zyklen** seit dem Kauf.

Dafür kommen pro Batterie zwei Sensoren hinzu, jeder mit einem Zustandssensor: `sensor.marstek_mt1_ems_capaciteit` und `sensor.marstek_mt1_ems_cycli` (Zustand: derselbe Name mit `_health`). Sie werden aktualisiert, wenn sich etwas ändert, und mindestens jede Stunde. Die Demobatterie wird nie geteilt. Nichts verlässt dein Home Assistant.

Ist die Anbindung an, prüft der Monitor, ob eine andere SatScan-App installiert ist (HESC oder Batterijplan Pro).

### Ein- und ausschalten

* mit dem Schalter **Mit EMS verbinden** in der [Knopfreihe](06-dashboard-gallery.de.md#die-knopfreihe-ab-200), oder
* unter **Einstellungen → Geräte & Dienste → Marstek Capacity Monitor → Konfigurieren → EMS-Anbindung**.

Die Wahl gilt für alle Batterien. Findet der Monitor eine andere SatScan-App, während die Anbindung aus ist, fragt er einmal unter **Einstellungen → Reparaturen**: *Soll ich mich mit dem EMS verbinden?* Das Kästchen ist angehakt; nimm den Haken weg und sende ab, um mit Nein zu antworten. Die Frage kommt dann nicht wieder. Schaltest du die Anbindung aus, verschwinden die zusätzlichen Sensoren wieder.

### Der Statuspunkt

Der Schalter **Mit EMS verbinden** in der Knopfreihe hat einen farbigen Punkt. Halte die Maus über den Schalter oder den Punkt, dann liest du, was die Farbe bedeutet, was geteilt wird, welche Apps gefunden wurden und bei Orange oder Rot, welcher Wert das Problem macht. Auf dem Telefon oder Tablet tippe auf den Punkt: Du siehst dieselbe Erklärung, und der Schalter wird nicht betätigt.

| Farbe | Bedeutung |
|---|---|
| Grau | Die Anbindung ist aus. Es wird nichts geteilt. |
| Grün | Die Anbindung ist an, alle geteilten Werte sind in Ordnung und mindestens eine andere SatScan-App wurde gefunden (HESC oder Batterijplan Pro). |
| Orange | Die Anbindung ist an, aber ein geteilter Wert ist blockiert, fehlt oder meldet einen Fehler, oder es wurde keine andere SatScan-App gefunden. |
| Rot | Die Anbindung ist an, aber wegen Fehlern wird nichts geteilt, oder es gibt keine Batterie zum Teilen. |

Eine neu installierte App wird innerhalb von zehn Minuten erkannt. Direkt nach einem Neustart kann der Punkt etwa anderthalb Minuten orange sein.
