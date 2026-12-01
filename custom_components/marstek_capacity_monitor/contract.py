"""The EMS Compute Unit Contract v1.1 for what Marstek Capacity Monitor shares (no Home Assistant imports).

The monitor shares two values per battery (capacity and cycles) as Compute Units with the contract attributes, so every other app reads them the same way.
Normative text: "EMS Compute Unit Contract v1.1" (``contract_versie`` is the text "1.1").

* ``canon``  : the attributes of a canonical output plus ``uitbreidingen`` (the own extra attributes, by name);
* ``health`` : the health record;
* ``audit``  : the runtime check of the contract, used by the tests: every required field, the value domains, the ``bronnen`` schema,
  ``cadans_seconden`` as a number, and ``uitbreidingen`` equal to the really published extra attributes.

Only arithmetic and dictionaries: it publishes nothing by itself.
"""
from __future__ import annotations

from typing import Any

CONTRACT_VERSIE = "1.1"  # the version of the CONTRACT as text; the version of the implementation is ``berekening_versie``
KWALITEIT = ("actueel", "niet-actueel")
GEBEURTENIS = ("regulier", "dagelijkse_update", "herstel", "bootstrap", "bootstrap_mislukt", "versie_geforceerd", "versie_geforceerd_mislukt")
STATUS = ("gezond", "overgeslagen", "geblokkeerd", "gefaald")
LEVENSLOOP = ("draft", "actief", "deprecated", "retired")
SOORT = ("hardware", "canoniek", "referentie", "afgeleid")
REQUIRED_CANON = ("laatst_berekend", "bron_tot", "berekening_id", "berekening_versie", "contract_versie", "kwaliteit", "gebeurtenis", "eigenaar", "cadans_seconden",
                  "cadans_omschrijving", "bronnen")
OPTIONAL_CANON = ("uitbreidingen", "bekend_randgeval")
REQUIRED_HEALTH = ("laatste_uitvoering", "laatste_succes", "duur", "aantal_bijgewerkte_entities", "foutmelding", "omschrijving", "eigenaar", "domein", "levensloop_status",
                   "gebeurtenis", "contract_versie")
OPTIONAL_HEALTH = ("trigger_tak", "uitbreidingen")
HA_ATTRS = frozenset({"friendly_name", "icon", "unit_of_measurement", "device_class", "state_class", "entity_picture", "supported_features"})  # added by Home Assistant itself


def bronnen(items: list[tuple[str, str, bool]]) -> list[dict[str, Any]]:
    """Section 6: one object per source ``{id, soort, verplicht}``. ``items``: (entity id, soort, required); the same id appears once."""
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for eid, soort, verplicht in items:
        if eid and eid not in seen:
            seen.add(eid)
            out.append({"id": eid, "soort": soort, "verplicht": bool(verplicht)})
    return out


def canon(*, berekening_id: str, versie: str, eigenaar: str, cadans_s: int, cadans_tekst: str, bronnen: list[dict[str, Any]], bron_tot: str, kwaliteit: str,
          gebeurtenis: str, laatst_berekend: str, extra: dict[str, Any]) -> dict[str, Any]:
    """The contract attributes of a canonical output; ``extra`` are the own attributes of the unit, declared in ``uitbreidingen``."""
    out = {"laatst_berekend": laatst_berekend, "bron_tot": bron_tot, "berekening_id": berekening_id, "berekening_versie": versie, "contract_versie": CONTRACT_VERSIE,
           "kwaliteit": kwaliteit, "gebeurtenis": gebeurtenis, "eigenaar": eigenaar, "cadans_seconden": int(cadans_s), "cadans_omschrijving": cadans_tekst, "bronnen": bronnen}
    out["uitbreidingen"] = sorted(k for k in extra if k not in out and k != "state")  # section 9: every other attribute is a declared own extension
    return out


def health(*, status: str, uitvoering: str, succes: str, duur: float | str, aantal: int, fout: str, omschrijving: str, eigenaar: str, domein: str,
           levensloop: str, gebeurtenis: str, trigger: str | None = None) -> dict[str, Any]:
    """The health record: state = ``status`` (section 11); the attributes of section 10.1 (and ``trigger_tak`` when known)."""
    out: dict[str, Any] = {"state": status, "laatste_uitvoering": uitvoering, "laatste_succes": succes, "duur": duur, "aantal_bijgewerkte_entities": int(aantal), "foutmelding": fout,
                           "omschrijving": omschrijving, "eigenaar": eigenaar, "domein": domein, "levensloop_status": levensloop, "gebeurtenis": gebeurtenis,
                           "contract_versie": CONTRACT_VERSIE}
    if trigger:
        out["trigger_tak"] = trigger
    return out


def audit(canon_attrs: dict[str, Any], health_attrs: dict[str, Any], published_extra: set[str], unique_id: str | None = None) -> list[str]:
    """The contract check of section 15.2 on what a unit really publishes (attributes without Home Assistant's own); the list of findings, empty = conform.

    ``published_extra``: the attribute names of the canonical output that are not contract fields (what ``uitbreidingen`` has to declare)."""
    f: list[str] = []
    for k in REQUIRED_CANON:
        if k not in canon_attrs:
            f.append(f"canon: {k} missing")
    for k in REQUIRED_HEALTH:
        if k not in health_attrs and k != "state":
            f.append(f"health: {k} missing")
    if "state" not in health_attrs:
        f.append("health: state missing")
    elif health_attrs["state"] not in STATUS:
        f.append(f"health: state {health_attrs['state']!r} not in {STATUS}")
    if canon_attrs.get("kwaliteit") not in KWALITEIT:
        f.append(f"canon: kwaliteit {canon_attrs.get('kwaliteit')!r}")
    for who, a in (("canon", canon_attrs), ("health", health_attrs)):
        if a.get("gebeurtenis") not in GEBEURTENIS:
            f.append(f"{who}: gebeurtenis {a.get('gebeurtenis')!r}")
        if a.get("contract_versie") != CONTRACT_VERSIE or not isinstance(a.get("contract_versie"), str):
            f.append(f"{who}: contract_versie {a.get('contract_versie')!r} is not the string {CONTRACT_VERSIE!r}")
        if a.get("eigenaar") != canon_attrs.get("eigenaar"):
            f.append(f"{who}: eigenaar differs")
    if health_attrs.get("levensloop_status") not in LEVENSLOOP:
        f.append(f"health: levensloop_status {health_attrs.get('levensloop_status')!r}")
    if "versie" in health_attrs:
        f.append("health: versie has expired (section 8)")
    c = canon_attrs.get("cadans_seconden")
    if not isinstance(c, int) or isinstance(c, bool) or c <= 0:
        f.append(f"canon: cadans_seconden {c!r} is not a positive integer")
    bs = canon_attrs.get("bronnen")
    if not isinstance(bs, list):
        f.append("canon: bronnen is not a list")
    else:
        for b in bs:
            if not (isinstance(b, dict) and set(b) == {"id", "soort", "verplicht"} and b["soort"] in SOORT and isinstance(b["verplicht"], bool) and b["id"]):
                f.append(f"canon: bronnen item {b!r} does not follow the schema")
    if unique_id is not None and canon_attrs.get("berekening_id") != unique_id:
        f.append(f"canon: berekening_id {canon_attrs.get('berekening_id')!r} is not the unique_id {unique_id!r}")
    declared = canon_attrs.get("uitbreidingen") or []
    if sorted(declared) != sorted(published_extra):
        f.append(f"canon: uitbreidingen {sorted(declared)} differ from the published extra attributes {sorted(published_extra)}")
    return f
