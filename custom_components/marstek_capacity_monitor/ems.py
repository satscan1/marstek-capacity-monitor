"""EMS connection of Marstek Capacity Monitor (2.0.0): the Home Assistant side.

The calculations and the contract are in ``ems_koppeling`` (no Home Assistant imports). Here:

* ``EmsHub``    : the one setting for the whole installation (``aan``, ``gevraagd``), kept in its own file in .storage. It looks for another app that shares data
                  and asks once under Repairs: "Shall I connect to the EMS?". The answer can be changed later under Configure -> EMS.
* ``EmsRunner`` : per battery, only when the setting is on: the two shared values and their health, the cadence of one hour, plus a new calculation when the monitor has news.
* the sensors   : ``sensor.marstek_<battery>_ems_capaciteit`` / ``_ems_cycli`` and their ``_health`` (no unit, device_class or state_class on the value).

Off (the default) = no extra sensors (they are also removed from the registry) and the monitor works exactly as in 1.1.0. The monitor only reads its own results and
its own source sensors here; it never changes anything in another app.
"""
from __future__ import annotations

import logging
import time
from datetime import timedelta
from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import ems_koppeling as EK
from .const import CONF_BATTERY_ID, DOMAIN, EXTRAS_RECHECK_S

_LOGGER = logging.getLogger(__name__)

HUB_KEY = f"{DOMAIN}_ems_hub"
ISSUE_ID = "ems_aansluiten"
FIRST_CHECK_S = 90  # the first search, after the other apps have had time to start

FOUND_TEXT = {
    "nl": {"nothing": "Er is nog geen andere SatScan-app of gedeeld gegeven gevonden.",
           "found": "Gevonden: {apps}{sep}{names} gedeelde gegevens van andere apps.", "none_apps": "geen app"},
    "de": {"nothing": "Es wurde noch keine andere SatScan-App und keine geteilte Angabe gefunden.",
           "found": "Gefunden: {apps}{sep}{names} geteilte Angaben anderer Apps.", "none_apps": "keine App"},
    "en": {"nothing": "No other SatScan app or shared data has been found yet.",
           "found": "Found: {apps}{sep}{names} shared values of other apps.", "none_apps": "no app"},
}


def describe(language: str | None, found: dict[str, Any]) -> str:
    t = FOUND_TEXT.get((language or "en")[:2], FOUND_TEXT["en"])
    if not found.get("gevonden"):
        return t["nothing"]
    apps = ", ".join(found.get("apps") or []) or t["none_apps"]
    return t["found"].format(apps=apps, sep="; ", names=found.get("ems_namen", 0))


def iso(ts: float | None) -> str:
    """Epoch -> ISO text with the time zone of Home Assistant (``onbekend`` without a time)."""
    return dt_util.as_local(dt_util.utc_from_timestamp(ts)).isoformat() if ts else "onbekend"


# ---------------------------------------------------------------- the setting for the whole installation
class EmsHub:
    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.aan = False
        self.gevraagd = False
        self.gevonden: dict[str, Any] = {"gevonden": False, "apps": [], "ems_namen": 0}
        self._store: Store = Store(hass, 1, f"{DOMAIN}.ems")
        self._listeners: list[Any] = []

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.aan, self.gevraagd = bool(data.get("aan")), bool(data.get("gevraagd"))

    async def async_set(self, aan: bool | None = None, gevraagd: bool | None = None) -> None:
        """Change the setting. The batteries are reloaded when ``aan`` changes: the sensors come or go with it."""
        changed = aan is not None and bool(aan) != self.aan
        if aan is not None:
            self.aan = bool(aan)
        if gevraagd is not None:
            self.gevraagd = bool(gevraagd)
        await self._store.async_save({"aan": self.aan, "gevraagd": self.gevraagd})
        self.check()
        if changed:
            for entry in self.hass.config_entries.async_entries(DOMAIN):
                self.hass.config_entries.async_schedule_reload(entry.entry_id)

    @callback
    def add_listener(self, cb: Any) -> Any:
        """The switch (and so the card) wants to know when what the hub found changes. Returns the function that removes the listener."""
        self._listeners.append(cb)
        return lambda: self._listeners.remove(cb) if cb in self._listeners else None

    @callback
    def scan(self) -> dict[str, Any]:
        """Another SatScan app installed, or a sensor with the attribute ``ems_naam`` (not our own)."""
        domains = [d for d in EK.APPS if self.hass.config_entries.async_entries(d)]
        items = [(s.entity_id, dict(s.attributes)) for s in self.hass.states.async_all("sensor") if s.attributes.get("ems_naam")]
        self.gevonden = EK.scan(domains, items)
        return self.gevonden

    @callback
    def check(self, _now: Any = None) -> None:
        """Look (also when the setting is off). Found, still off and not asked yet: ask once under Repairs. Otherwise the question goes away."""
        before = dict(self.gevonden)
        found = self.scan()
        if found != before:
            for cb in list(self._listeners):
                cb()
        if found["gevonden"] and not self.aan and not self.gevraagd:
            ir.async_create_issue(self.hass, DOMAIN, ISSUE_ID, is_fixable=True, is_persistent=False, severity=ir.IssueSeverity.WARNING,
                                  translation_key=ISSUE_ID, translation_placeholders={"found": describe(self.hass.config.language, found)})
        else:
            ir.async_delete_issue(self.hass, DOMAIN, ISSUE_ID)

    @callback
    def start(self) -> None:
        async_track_time_interval(self.hass, self.check, timedelta(seconds=EXTRAS_RECHECK_S))
        async_call_later(self.hass, FIRST_CHECK_S, self.check)


async def async_setup_hub(hass: HomeAssistant) -> EmsHub:
    hub = EmsHub(hass)
    await hub.async_load()
    hass.data[HUB_KEY] = hub
    hub.start()
    return hub


def get_hub(hass: HomeAssistant) -> EmsHub | None:
    return hass.data.get(HUB_KEY)


def owner_id(entries: Any) -> str | None:
    """The battery that carries the switch: the lowest entry id of the real batteries (not the demo). Entry ids grow over time, so a battery added later never takes it over."""
    ids = sorted(e.entry_id for e in entries if e.data.get(CONF_BATTERY_ID) != "demo")
    return ids[0] if ids else None


@callback
def async_after_remove(hass: HomeAssistant, removed: Any) -> None:
    """A battery was removed. Was it the one with the switch? Then the next battery is reloaded so that the switch comes back there."""
    entries = list(hass.config_entries.async_entries(DOMAIN))
    if owner_id(entries) != removed.entry_id:
        return
    new = owner_id([e for e in entries if e.entry_id != removed.entry_id])
    if new:
        hass.config_entries.async_schedule_reload(new)


# ---------------------------------------------------------------- per battery
@callback
def drop_entities(hass: HomeAssistant, entry: Any) -> None:
    """Setting off: the shared sensors of this battery leave the registry (no orphans)."""
    reg = er.async_get(hass)
    for uid in EK.all_unique_ids(entry.data[CONF_BATTERY_ID]):
        eid = reg.async_get_entity_id("sensor", DOMAIN, uid)
        if eid:
            reg.async_remove(eid)


class EmsRunner:
    """The two shared values of one battery. Writes only when something changed, or when the cadence of one hour has passed."""

    def __init__(self, hass: HomeAssistant, entry: Any, monitor: Any) -> None:
        self.hass, self.entry, self.monitor = hass, entry, monitor
        self.bid = str(entry.data[CONF_BATTERY_ID])
        self.units = {k: EK.Eenheid(k, self.bid) for k in EK.KEYS}
        self.ents: dict[tuple[str, bool], Any] = {}
        self._sig: dict[str, Any] = {}
        self._last_write: dict[str, float] = {}
        self._t0 = time.monotonic()
        self._unsubs: list[Any] = []

    # -- life cycle
    @callback
    def start(self) -> None:
        self._unsubs.append(async_dispatcher_connect(self.hass, self.monitor.signal, self._on_news))
        self._unsubs.append(async_dispatcher_connect(self.hass, self.monitor.status_signal, self._on_news))
        self._unsubs.append(async_track_time_interval(self.hass, self._on_cadence, timedelta(seconds=EK.CADANS[0])))
        self._unsubs.append(async_call_later(self.hass, EK.GRACE_S + 5, self._on_cadence))  # after the grace: a source that is still missing now blocks

    @callback
    def stop(self) -> None:
        for u in self._unsubs:
            u()
        self._unsubs.clear()

    @callback
    def register(self, key: str, health: bool, entity: Any) -> None:
        """An entity is ready (its stored value is restored). When both of a value are there: the first calculation (initial run)."""
        self.ents[(key, health)] = entity
        if (key, not health) in self.ents:
            self.tick_key(key, forced=True)

    @callback
    def _on_news(self, *_a: Any) -> None:
        self.tick()

    @callback
    def _on_cadence(self, _now: Any = None) -> None:
        self.tick(forced=True)

    # -- the sources and the calculation
    @property
    def soc(self) -> str:
        return self.monitor.soc_entity

    @property
    def power(self) -> str:
        return self.monitor.power_entity

    @property
    def counter(self) -> str | None:
        return self.monitor.cycle_counter or None

    def _get(self, eid: str) -> tuple[str | None, float | None]:
        s = self.hass.states.get(eid)
        if s is None:
            return None, None
        t = getattr(s, "last_reported", None) or s.last_updated
        return s.state, t.timestamp() if t else None

    def snapshot(self) -> dict[str, Any]:
        r = self.monitor.result or {}
        lm = r.get("last_measurement")
        return {"usable_kwh": r.get("usable_kwh"), "nominal_kwh": r.get("nominal_kwh"), "measured_kwh": r.get("measured_kwh"),
                "last_ts": lm.timestamp() if hasattr(lm, "timestamp") else None, "cycles": r.get("cycles"), "now_ts": time.time()}

    def bronnen(self, key: str) -> list[dict[str, Any]]:
        return EK.bronnen_lijst(key, self.soc, self.power, self.counter)

    @callback
    def tick(self, forced: bool = False) -> None:
        for key in EK.KEYS:
            if (key, False) in self.ents and (key, True) in self.ents:
                self.tick_key(key, forced)

    @callback
    def tick_key(self, key: str, forced: bool = False) -> None:
        u = self.units[key]
        nu = dt_util.now().isoformat()
        start = time.monotonic()
        try:
            weg, tijden = EK.bronnen_controle(key, self.soc, self.power, self.counter, self._get)
            if weg:
                if time.monotonic() - self._t0 < EK.GRACE_S:
                    return  # just started: the sources may still come; the stored value stays (herstel, overgeslagen)
                u.blokkeer("bron ontbreekt: " + ", ".join(weg), nu)
            else:
                res = EK.bereken(key, self.snapshot(), iso)
                if res is None:
                    u.blokkeer("nog geen berekening van de monitor", nu)
                else:
                    u.update(res["state"], res["extra"], iso(max(tijden)) if tijden else "onbekend", nu, time.monotonic() - start)
        except Exception as err:  # noqa: BLE001 - a fault in this calculation must never stop the monitor
            _LOGGER.exception("EMS value %s of %s failed", key, self.bid)
            u.faal(f"fout in de berekening: {err}", nu)
        self._publish(key, forced)

    def _publish(self, key: str, forced: bool) -> None:
        u = self.units[key]
        sig = (u.waarde, u.kwaliteit, u.status, u.fout, u.gebeurtenis, repr(sorted(u.extra.items())), u.bron_tot if u.status != "gezond" else "")
        now = time.monotonic()
        if forced or sig != self._sig.get(key) or now - self._last_write.get(key, -1e9) >= EK.CADANS[0]:  # a forced tick (the hourly one, the first one) always writes
            self._sig[key], self._last_write[key] = sig, now
            for health in (False, True):
                ent = self.ents.get((key, health))
                if ent is not None and ent.hass is not None:
                    ent.async_write_ha_state()


# ---------------------------------------------------------------- the sensors
class _EmsBase(RestoreEntity, SensorEntity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, runner: EmsRunner, key: str, health: bool) -> None:
        self._r, self._key, self._health = runner, key, health
        self._unit = runner.units[key]
        entry = runner.entry
        self._attr_unique_id = EK.unique_id(runner.bid, key, health)
        self.entity_id = EK.entity_id(runner.bid, key, health)
        self._attr_translation_key = ("ems_capacity" if key == "capaciteit" else "ems_cycles") + ("_health" if health else "")
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)}, name=entry.title, manufacturer="Marstek Capacity Monitor", model="DC capacity monitor")

    def _version(self) -> str:
        return str(getattr(self._r.monitor, "app_version", "?"))


class EmsValueSensor(_EmsBase):
    """The shared value: no unit, device_class, state_class or display precision (the value is rounded to what the contract asks)."""

    def __init__(self, runner: EmsRunner, key: str) -> None:
        super().__init__(runner, key, False)

    @property
    def available(self) -> bool:
        return self._unit.beschikbaar  # never a valid value yet -> unavailable (never None)

    @property
    def native_value(self) -> Any:
        return self._unit.waarde if self._unit.beschikbaar else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        out = self._unit.uitkomst(self._attr_unique_id, self._version(), self._r.bronnen(self._key), dt_util.now().isoformat())
        out.pop("state", None)
        return out

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        waarde = EK.to_float(last.state) if last is not None else None
        if waarde is not None:
            a = dict(last.attributes)
            extra = {k: a[k] for k in EK.DEFS[self._key]["uit"] if k in a and k not in ("ems_naam", "eenheid")}
            self._unit.herstel({"waarde": waarde, "extra": extra, "laatst_berekend": a.get("laatst_berekend"), "bron_tot": a.get("bron_tot"), "succes": self._unit.succes},
                               dt_util.now().isoformat())
        self._r.register(self._key, False, self)


class EmsHealthSensor(_EmsBase):
    """The health of one shared value."""

    def __init__(self, runner: EmsRunner, key: str) -> None:
        super().__init__(runner, key, True)

    @property
    def native_value(self) -> str:
        return self._unit.status

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        out = self._unit.gezondheid(dt_util.now().isoformat())
        out.pop("state", None)
        return out

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is not None and self._unit.succes in (None, "onbekend"):
            s = last.attributes.get("laatste_succes")
            if s and s != "onbekend":
                self._unit.succes = s
        self._r.register(self._key, True, self)


@callback
def async_setup_ems(hass: HomeAssistant, entry: Any, monitor: Any, async_add_entities: Any) -> EmsRunner | None:
    """Called by the sensor platform. Off, no hub, or the demo battery (made-up data is never shared): the shared sensors are not there (and are removed from the registry)."""
    hub = get_hub(hass)
    if hub is None or not hub.aan or entry.data.get(CONF_BATTERY_ID) == "demo":
        drop_entities(hass, entry)
        return None
    runner = EmsRunner(hass, entry, monitor)
    async_add_entities([cls(runner, k) for k in EK.KEYS for cls in (EmsValueSensor, EmsHealthSensor)])
    runner.start()
    entry.async_on_unload(runner.stop)
    return runner
