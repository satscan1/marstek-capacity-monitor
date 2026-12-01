"""EMS connection of Marstek Capacity Monitor (2.0.0): what it shares and how (no Home Assistant imports).

Follows "Koppelstandaard SatScan apps v1.0" and the EMS Compute Unit Contract v1.1. The setting "Connect to the EMS" is off by default;
off = no extra sensors and the monitor works exactly as in 1.1.0. On = per battery two shared values, each with a health sensor
(``sensor.marstek_<battery>_ems_<name>`` and ``..._health``); the existing sensors stay as they are. Other apps find a shared value ONLY by its
attribute ``ems_naam`` (Koppelstandaard section 2).

Shared values per battery ``<b>`` (the battery id of the monitor, for example ``mt1``):

* ``ems.batterij.capaciteit_<b>`` (kWh, 2 decimals): the measured capacity when the newest measurement is at most 7 days old (``capaciteit_soort`` gemeten),
  otherwise the usable capacity from the settings (``capaciteit_soort`` instelling). A battery that was never measured gives the setting.
* ``ems.batterij.cycli_<b>`` (cycles since purchase, 1 decimal): the cycles of the monitor (start value plus the counted discharge).
"""
from __future__ import annotations

from typing import Any, Callable, Iterable

try:  # package import (Home Assistant) or flat import (offline tests)
    from . import contract
except ImportError:  # pragma: no cover
    import contract  # type: ignore[no-redef]

EIGENAAR = "marstek_capacity_monitor"
DOMEIN = "batterij"
APPS = ("hesc_v4", "batterijplan_pro", "satscan_hub")  # the integrations that count as "another SatScan app is installed"
BAD = ("unknown", "unavailable", "none", "None", "", "nan")
CADANS = (3600, "elk uur")
GEMETEN_MAX_S = 7 * 86400  # a measurement older than this is no longer "gemeten"
GRACE_S = 300  # after a start the source sensors may still be missing: the restored value stays (herstel, overgeslagen) for this long
PREFIX = "ems_"
KEYS = ("capaciteit", "cycli")

DEFS: dict[str, dict[str, Any]] = {
    "capaciteit": {
        "naam": "ems.batterij.capaciteit_", "eenheid": "kWh",
        "uit": ("ems_naam", "eenheid", "capaciteit_soort", "gemeten_capaciteit", "gemeten_op", "bruikbare_capaciteit", "nominale_capaciteit"),
        "tekst": "Capaciteit van de batterij in kWh: de gemeten capaciteit als de laatste meting niet ouder is dan 7 dagen, anders de bruikbare capaciteit uit de instelling. "
                 "Beantwoordt: hoeveel kan deze batterij werkelijk opslaan?",
    },
    "cycli": {
        "naam": "ems.batterij.cycli_", "eenheid": "cycli",
        "uit": ("ems_naam", "eenheid"),
        "tekst": "Aantal volledige cycli van de batterij sinds aankoop (startwaarde plus geteld ontladen). Beantwoordt: hoe oud is deze batterij in cycli?",
    },
}


def ems_naam(key: str, battery_id: str) -> str:
    return f"{DEFS[key]['naam']}{str(battery_id).lower()}"


def sensor_key(key: str) -> str:
    return f"{PREFIX}{key}"


def health_key(key: str) -> str:
    return f"{PREFIX}{key}_health"


def unique_id(battery_id: str, key: str, health: bool = False) -> str:
    return f"{battery_id}_{health_key(key) if health else sensor_key(key)}"


def entity_id(battery_id: str, key: str, health: bool = False) -> str:
    return f"sensor.marstek_{unique_id(battery_id, key, health)}"


def all_unique_ids(battery_id: str) -> tuple[str, ...]:
    return tuple(unique_id(battery_id, k, h) for k in KEYS for h in (False, True))


def valid(raw: Any) -> bool:
    return raw is not None and str(raw) not in BAD


def to_float(raw: Any) -> float | None:
    if not valid(raw):
        return None
    try:
        v = float(str(raw).replace(",", "."))
    except ValueError:
        return None
    return v if v == v else None


# ---- what to find: another SatScan app, or a sensor with the attribute ems_naam (not the own ones)
def scan(installed_domains: Iterable[str], items: Iterable[tuple[str, dict[str, Any]]]) -> dict[str, Any]:
    """Is there something to connect to? ``installed_domains``: the integrations that are set up now; ``items``: (entity id, attributes) of the sensors.
    The own shared values (owner ``marstek_capacity_monitor``) never count."""
    apps = sorted(d for d in set(installed_domains) if d in APPS)
    namen: dict[str, str] = {}
    for eid, a in items:
        n = (a or {}).get("ems_naam")
        if n and (a or {}).get("eigenaar") != EIGENAAR:
            namen.setdefault(str(n), eid)
    return {"gevonden": bool(apps) or bool(namen), "apps": apps, "ems_namen": len(namen)}


# ---- the two calculations
def capaciteit(snap: dict[str, Any], iso: Callable[[float], str]) -> dict[str, Any] | None:
    """The shared capacity. ``snap``: usable_kwh, nominal_kwh, measured_kwh (median of the last measurements or None), last_ts (epoch of the newest measurement or None),
    now_ts. ``iso``: epoch -> ISO text with time zone. None when the usable capacity is not known (no calculation yet)."""
    usable = to_float(snap.get("usable_kwh"))
    if usable is None:
        return None
    nominal = to_float(snap.get("nominal_kwh"))
    gem = to_float(snap.get("measured_kwh"))
    last = to_float(snap.get("last_ts"))
    now = float(snap.get("now_ts") or 0.0)
    heeft = gem is not None and gem > 0 and last is not None
    vers = heeft and 0 <= now - last <= GEMETEN_MAX_S
    state = round(gem, 2) if vers else round(usable, 2)
    return {"state": state,
            "extra": {"capaciteit_soort": "gemeten" if vers else "instelling",
                      "gemeten_capaciteit": round(gem, 2) if heeft else "geen",
                      "gemeten_op": iso(last) if heeft else "geen",
                      "bruikbare_capaciteit": round(usable, 2),
                      "nominale_capaciteit": round(nominal, 2) if nominal is not None else "geen"}}


def cycli(snap: dict[str, Any]) -> dict[str, Any] | None:
    c = to_float(snap.get("cycles"))
    return None if c is None else {"state": round(c, 1), "extra": {}}


def bereken(key: str, snap: dict[str, Any], iso: Callable[[float], str]) -> dict[str, Any] | None:
    return capaciteit(snap, iso) if key == "capaciteit" else cycli(snap)


# ---- the sources of a shared value (contract section 6) and the check whether they are there
def bronnen_lijst(key: str, soc: str, power: str, counter: str | None) -> list[dict[str, Any]]:
    """capaciteit: the charge sensor and the power sensor (hardware, required). cycli: the power sensor (hardware, required) and the cycle counter when there is one (hardware, not required)."""
    if key == "capaciteit":
        return contract.bronnen([(soc, "hardware", True), (power, "hardware", True)])
    return contract.bronnen([(power, "hardware", True), (counter or "", "hardware", False)])


def bronnen_controle(key: str, soc: str, power: str, counter: str | None,
                     get: Callable[[str], tuple[str | None, float | None]]) -> tuple[list[str], list[float]]:
    """(the required sources that give no usable value, the update times of the sources that do). ``get``: entity id -> (state, epoch of the last update or None)."""
    eisen = [soc, power] if key == "capaciteit" else [power]
    weg: list[str] = []
    tijden: list[float] = []
    for eid in eisen + ([counter] if counter else []):
        s, t = get(eid)
        if valid(s):
            if t is not None:
                tijden.append(float(t))
        elif eid in eisen:
            weg.append(eid)
    return weg, tijden


# ---- one shared value: its value, quality and health, with the behaviour of Koppelstandaard section 4
class Eenheid:
    """The state of one shared value of one battery. ``update`` = a new value (gezond), ``blokkeer`` = a source is gone (the last value stays, niet-actueel, geblokkeerd),
    ``faal`` = a fault in the monitor itself (the last value stays, bron_tot onbekend, gefaald), ``herstel`` = after a restart the stored value is passed on (overgeslagen)."""

    def __init__(self, key: str, battery_id: str) -> None:
        self.key = key
        self.battery_id = str(battery_id)
        self.waarde: Any = None
        self.extra: dict[str, Any] = {}
        self.laatst_berekend: str | None = None
        self.bron_tot: str = "onbekend"
        self.kwaliteit = "niet-actueel"
        self.gebeurtenis = "bootstrap"
        self.status = "geblokkeerd"
        self.fout = "nog geen waarde"
        self.uitvoering: str | None = None
        self.succes: str | None = None
        self.duur: float | str = "n.v.t."
        self.aantal = 0
        self.ooit = False  # a valid value was there once

    @property
    def ems_naam(self) -> str:
        return ems_naam(self.key, self.battery_id)

    def update(self, waarde: Any, extra: dict[str, Any], bron_tot: str, nu: str, duur: float, gebeurtenis: str = "regulier") -> None:
        eerste = not self.ooit
        self.waarde, self.extra, self.ooit = waarde, dict(extra), True
        self.laatst_berekend = self.uitvoering = self.succes = nu
        self.bron_tot, self.kwaliteit, self.gebeurtenis = bron_tot, "actueel", ("bootstrap" if eerste and gebeurtenis == "regulier" else gebeurtenis)
        self.status, self.fout, self.duur, self.aantal = "gezond", "geen", round(duur, 3), 1

    def blokkeer(self, reden: str, nu: str) -> None:
        self.uitvoering, self.kwaliteit, self.status, self.fout, self.aantal = nu, "niet-actueel", "geblokkeerd", reden, 0
        if self.gebeurtenis in ("herstel", "bootstrap"):
            self.gebeurtenis = "regulier" if self.ooit else self.gebeurtenis

    def faal(self, fout: str, nu: str) -> None:
        self.uitvoering, self.bron_tot, self.kwaliteit, self.status, self.fout, self.aantal = nu, "onbekend", "niet-actueel", "gefaald", fout, 0

    def herstel(self, d: dict[str, Any] | None, nu: str) -> None:
        """After a restart: the stored value is passed on unchanged (``gebeurtenis herstel``, health ``overgeslagen``); without one nothing changes."""
        if not d or d.get("waarde") is None:
            return
        self.waarde, self.extra, self.ooit = d["waarde"], dict(d.get("extra") or {}), True
        self.laatst_berekend, self.bron_tot, self.succes = d.get("laatst_berekend"), str(d.get("bron_tot") or "onbekend"), d.get("succes")
        self.kwaliteit, self.gebeurtenis, self.status, self.fout, self.uitvoering, self.aantal, self.duur = "niet-actueel", "herstel", "overgeslagen", "geen", nu, 0, "n.v.t."

    @property
    def beschikbaar(self) -> bool:
        """``unavailable`` only when there never was a valid value (Koppelstandaard section 4); the state is never None otherwise."""
        return self.ooit and self.waarde is not None

    def uitkomst(self, berekening_id: str, versie: str, bronnen: list[dict[str, Any]], nu: str) -> dict[str, Any]:
        """The sensor section: ``state`` and the attributes (contract attributes + ``ems_naam`` + ``eenheid`` + the own extensions); no other attribute."""
        extra = {"ems_naam": self.ems_naam, "eenheid": DEFS[self.key]["eenheid"], **self.extra}
        c = contract.canon(berekening_id=berekening_id, versie=versie, eigenaar=EIGENAAR, cadans_s=CADANS[0], cadans_tekst=CADANS[1], bronnen=bronnen, bron_tot=self.bron_tot,
                           kwaliteit=self.kwaliteit, gebeurtenis=self.gebeurtenis, laatst_berekend=self.laatst_berekend or nu, extra=extra)
        return {"state": self.waarde if self.beschikbaar else None, **extra, **c}

    def gezondheid(self, nu: str) -> dict[str, Any]:
        h = contract.health(status=self.status, uitvoering=self.uitvoering or nu, succes=self.succes or "onbekend", duur=self.duur, aantal=self.aantal, fout=self.fout,
                            omschrijving=DEFS[self.key]["tekst"], eigenaar=EIGENAAR, domein=DOMEIN, levensloop="draft", gebeurtenis=self.gebeurtenis)
        h["ems_naam"] = self.ems_naam
        h["uitbreidingen"] = ["ems_naam"]
        return h

    def to_dict(self) -> dict[str, Any]:
        return {"waarde": self.waarde, "extra": self.extra, "laatst_berekend": self.laatst_berekend, "bron_tot": self.bron_tot, "succes": self.succes}
