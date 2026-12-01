# Instellingen

*[English](02-configuration.md)*

Alle waarden stel je in bij het toevoegen van een batterij. Later wijzigen doe je met het **tandwiel ⚙ op de kaart** van de batterij (vanaf 1.0.0). Er opent een eigen venster met de tabbladen **Standaard** en **Experiment**, in kolommen per onderwerp: sensoren · batterij · meldingen en gegevens. Bij elke instelling staat een (i) met uitleg; **Opslaan** bewaart alles in één keer. Alleen een beheerder kan het venster openen. Het scherm van Home Assistant (**Instellingen → Apparaten en diensten → Marstek Capacity Monitor → Configureren**) blijft werken.

**Andere sensor nodig?** Tandwiel ⚙ → **Sensoren** → **Kiezen**. De scan stelt de sensoren voor die hij vindt, met hun waarde van nu; of kies ze zelf. Je metingen blijven bij de batterij. Waren ze met een verkeerde sensor gemaakt, zet dan **Opnieuw beginnen met meten** aan (eerst wordt een volledige back-up gemaakt).

| Instelling | Standaard | Betekenis |
|---|---|---|
| Opgegeven capaciteit | 5,12 kWh | Totaal in de cellen volgens de fabrikant |
| Interne reserve | 0,51 kWh | Deel dat de batterij nooit afgeeft; opgegeven capaciteit × (100 % − ontlaaddiepte). 0,51 = 90 %, 0,61 = 88 % |
| Model | – | Venus E v1/v2, Venus E v3, Venus E 4.0, Venus E Max, Venus E Pro, Venus C, Venus D of ander model. Een Venus C kan zich melden als Venus E v1/v2: kies dan zelf Venus C. Vult bij het toevoegen de fabrieksgegevens in; zie [Ondersteunde batterijen](05-supported-batteries.nl.md#fabrieksgegevens-per-model) |
| Installatiedatum | – | Voor de leeftijd en het einde van de garantietermijn |
| Garantietermijn | 10 jaar | Alleen ter informatie op de kaart |
| Opgegeven aantal cycli | 6.000 | Specificatie fabrikant |
| Capaciteit na die cycli | 80 % | Specificatie fabrikant; samen met het aantal cycli de specificatielijn |
| Cycli vóór de monitoring | 0 | Voor een batterij die al in gebruik was: totaal ontladen kWh ÷ bruikbare capaciteit. Heeft de batterij een teller *totaal ontladen* (Modbus, ESPHome), dan vult de monitor dit zelf in. Die teller meet aan de AC-kant: een schatting, minder precies dan de cycli die de monitor zelf aan de DC-kant telt. Zie [Extra sensoren gevonden](#extra-sensoren-gevonden) |
| Rode grens | 75 % | Op of onder dit percentage: melden via de Marstek-app |
| Marge onder specificatie | 5 punten (0–25) | Zolang de meting hooguit zoveel onder de specificatie zit, blijft de status groen |
| Teken van de vermogensensor | Automatisch | Alleen aanpassen als de automatische herkenning het mis heeft |
| Hoogste / laagste celtemperatuur | leeg | Optioneel, experimenteel (tabblad **Experiment**). Wordt bij elke meting bewaard als context (een koude batterij geeft minder af). Alleen celtemperaturen, nooit MOS- of printplaattemperaturen |
| Hoogste / laagste celspanning | leeg | Optioneel, voor de celbalans. Vul beide in of geen van beide. Alleen cel**spanningen**: sommige koppelingen geven MOSFET-temperaturen door als "celtemperatuur" |
| Gevoeligheid SOC-drift / celkalibratie | Normaal | Uit (alleen op de kaart), Ruim (SOC 8 %, cellen 3× normaal), Normaal (5 %, 2×) of Extra (3 %, 1,5×). Zie [Hoe het werkt](03-how-it-works.nl.md#seintjes-en-wegklikken-vanaf-05) |
| Seintjes | aan | Bericht op je telefoon en onder Reparaties bij SOC-drift of celkalibratie, alleen bij een patroon. Uit = geen berichten; de kaart laat het wel zien. Zie [Hoe het werkt](03-how-it-works.nl.md#seintjes-en-wegklikken-vanaf-05) |
| Menu-item in de zijbalk | aan | Vanaf 0.5.1: **Batterijcapaciteit** in de zijbalk, met al je batterijen. Geldt voor het hele menu-item: uit bij één batterij = geen menu-item. Zie [Installatie](01-installation.nl.md#vanzelf-in-de-zijbalk-vanaf-051) |
| Aansluiten op EMS | uit | Vanaf 2.0.0, één instelling voor alle batterijen (**Configureren → EMS-koppeling**, of de schakelaar in de knoppenrij). Zie [EMS-koppeling](01-installation.nl.md#ems-koppeling) |

## Sensoren

| Entiteit | Wat |
|---|---|
| `sensor.marstek_mt1_measured_capacity` | Gemeten capaciteit (kWh). Attributen: `trend` (per maand, nieuw → oud), `trend_2w` (alleen het eerste half jaar: per 2 weken vanaf `first_measurement`, de grafiek op de kaart gebruikt die) en `history` (laatste 10 volledige ontladingen), allebei met `temp_c` als er celtemperatuur-sensoren zijn ingesteld |
| `sensor.marstek_mt1_capacity_pct` | Nog beschikbaar: gemeten capaciteit als % van nieuw |
| `sensor.marstek_mt1_expected_capacity` | Specificatie fabrikant (%) bij het huidige aantal cycli. Attributen: `cycles`, `initial_cycles` (cycli vóór de monitoring), `cycle_counter` (de teller waar die vandaan komt, leeg = zelf ingevuld) |
| `sensor.marstek_mt1_margin` | Marge ten opzichte van de specificatie (kWh) |
| `sensor.marstek_mt1_cycles` | Aantal volle cycli |
| `sensor.marstek_mt1_warranty_status` | Status beschikbare capaciteit: `good` / `attention` / `critical` / `no_measurement` |
| `sensor.marstek_mt1_monitor_status` | Werkt de meting zelf: `measuring` (meet) / `collecting` (verzamelt data) / `no_recent_data` (geen recente data) / `sensor_missing` (sensor niet beschikbaar). Attributen: `phase` (volgende stap naar een meting), `soc`, `full_discharges`, `power_sign` |
| `sensor.marstek_mt1_cell_spread` | Alleen met celsensoren: verschil tussen hoogste en laagste cel na de laatste volle lading (mV). Attributen: `trend` (mediaan per maand, nieuw → oud) en `history` |
| `sensor.marstek_mt1_soc_health` | SOC-drift: `ok` / `letop` / `advies`. Attributen: `count` (voorvallen in 45 dagen), `since`, `last_size` (%), `last_calibration` (laatst helemaal vol), `dismissed` (weggeklikt), `notify`, `trend` (per maand: `full_days`, `dev`, `b99`, `jump`, `hang`, `no_full_days`) |
| `sensor.marstek_mt1_cell_health` | Alleen met celsensoren: celkalibratie `ok` / `letop` / `advies`. Attributen: `count`, `since`, `base_mv` (normaal, eerste 3 maanden), `limit_mv` (2× normaal), `last_mv`, `dismissed`, `notify`, `trend` (per maand: `spread_mv`, `n`, `rest_h`, `temp_c`) |
| `sensor.marstek_mt1_last_full_charge` · `_last_full_discharge` | Datum en tijd van de laatste volledige lading (≤ 15 % → ≥ 95 %) en volledige ontlading (≥ 95 % → ≤ 15 %) |
| `sensor.marstek_mt1_nominal_capacity` · `_usable_capacity` · `_red_threshold` · `_warranty_end` · `_dc_discharged` | Diagnostiek. `_dc_discharged` toont ook welke sensoren gebruikt worden en hoe het teken is herkend |
| `sensor.marstek_mt1_ems_capaciteit` · `_ems_cycli` (+ `_health`) | Alleen als de [EMS-koppeling](01-installation.nl.md#ems-koppeling) aan staat: de gedeelde capaciteit (kWh) en cycli |

Na elke vastgelegde beurt verstuurt de integratie het event `marstek_capacity_monitor_session`. Daarmee kun je de records zelf doorsturen, bijvoorbeeld naar InfluxDB.

Verandert de stand van SOC-drift of celkalibratie, dan verstuurt hij `marstek_capacity_monitor_advice` (`entry_id`, `name`, `battery`, `kind` = `soc` of `cells`, `level`, `count`, `size`). Handig voor een eigen melding, bijvoorbeeld op een speaker.

De schrijfbelasting blijft laag:

* de lijsten `trend` en `history` gaan niet naar de recorder-database;
* de sensoren veranderen alleen na een meting of één keer per uur.

## Extra sensoren gevonden

Staan er op het apparaat van een batterij sensoren die de monitor nog niet gebruikt, dan meldt hij dat onder **Instellingen → Reparaties** (*MT1: extra sensoren gevonden*). Dat gebeurt na het opstarten, dus ook na een update:

* **Celspanning hoogste en laagste**, als die nog niet zijn ingevuld. Daarmee volgt de monitor de celbalans.
* **Teller totaal ontladen**, als *Cycli vóór de monitoring* nog 0 is. De monitor rekent uit: (teller − wat hij zelf al heeft geteld) ÷ bruikbare capaciteit. Die teller meet aan de AC-kant, dus dit is een schatting, minder precies dan de cycli die de monitor zelf aan de DC-kant telt. Een waarde die je zelf hebt ingevuld wordt nooit overschreven.

Open de melding, vink aan wat je wilt toevoegen en kies **Verzenden**. Vink je iets niet aan, dan vraagt hij er niet meer om; later toevoegen kan altijd via het tandwiel ⚙ op de kaart. Bij een nieuwe batterij gebeurt dit meteen bij het toevoegen.

## Een melding wegklikken

De actie `marstek_capacity_monitor.dismiss_advice` met `battery` (bijv. `mt1`) en `kind` (`soc` of `cells`) doet hetzelfde als **Wegklikken** op de kaart: de melding verdwijnt overal en komt pas terug bij een nieuwe reeks.

## Back-up maken en terugzetten

In het venster achter het tandwiel, blok **Gegevens**:

* **Back-up maken**: alle metingen van de batterij in één bestand (.html). Het wordt gedownload naar het apparaat waarop je het venster gebruikt en ook bewaard in Home Assistant, in de map `marstek_capacity_monitor/backup`.
* **Back-up terugzetten**: **Uitvoeren** en kies het bestand, dan **Samenvoegen** (alles van beide houden) of **Vervangen** (het bestand wint), en **Terugzetten**. Eerst wordt automatisch een back-up van de huidige gegevens gemaakt.

Het bestand wordt eerst gecontroleerd. De teruggezette gegevens worden pas bewaard als de monitor ermee kan rekenen; een beschadigd bestand wordt geweigerd en je gegevens blijven zoals ze waren (vanaf 2.0.0).

Een **rapport** (knop **Rapport** op de kaart) is iets anders: om te lezen en te delen, anoniem of voor Marstek.

## Metingen wissen

In het venster achter het tandwiel: **Gegevens** → **Metingen wissen** (vraagt nog één keer). Of de actie `marstek_capacity_monitor.reset_measurements` met de batterij als doel. Alleen een beheerder kan dit. Vanaf 2.0.0 wordt eerst een volledige back-up geschreven (map `marstek_capacity_monitor/backup`, bestandsnaam met `before-reset`), ook als je opnieuw begint met andere sensoren. Lukt de back-up niet, dan wordt er niets gewist. De metingen terughalen: **Back-up terugzetten** → **Vervangen**.

Verwijder je een batterij uit de integratie, dan blijven de metingen in `.storage/` staan. Ze kunnen helpen bij een melding aan Marstek.
