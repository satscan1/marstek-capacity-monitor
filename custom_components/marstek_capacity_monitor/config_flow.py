"""Config flow: one config entry per battery, at most nine (Marstek couples up to 9, 3 per phase)."""

from __future__ import annotations

import re
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    RESTORE_MODES,
    CONF_BATTERY_ID,
    CONF_CELL_MAX_ENTITY,
    CONF_CELL_MIN_ENTITY,
    CONF_MODEL,
    CONF_TEMP_MAX_ENTITY,
    CONF_TEMP_MIN_ENTITY,
    CONF_CELL_SENSITIVITY,
    CONF_CYCLE_COUNTER,
    CONF_EMS,
    HIDDEN_OPTIONS,
    CONF_NOTIFY,
    CONF_SIDEBAR,
    CONF_SOC_SENSITIVITY,
    SENSITIVITIES,
    CONF_PACKS,
    MAX_PACKS,
    MODEL_PRESETS,
    MODEL_OTHER,
    MODEL_B2500_V1,
    MODEL_B2500_V2,
    CONF_B2500_CURRENT,
    CONF_B2500_VOLTAGE,
    b2500_power_entity,
    PACK_MODELS,
    MODELS,
    MODEL_E_V12,
    preset_for,
    CONF_CYCLE_EOL,
    CONF_CYCLE_LIFE,
    CONF_INITIAL_CYCLES,
    CONF_NAME,
    CONF_NOMINAL_KWH,
    CONF_POWER_ENTITY,
    CONF_POWER_SIGN,
    CONF_PURCHASE_DATE,
    CONF_RESERVE_KWH,
    CONF_SOC_ENTITY,
    CONF_RED_PCT,
    CONF_TOLERANCE_PCT,
    CONF_WARRANTY_YEARS,
    DEFAULTS,
    DOMAIN,
    MAX_BATTERIES,
    SIGN_MODES,
)
from .discovery import (
    Candidate,
    find_candidates,
    counter_kwh,
    AMP_UNITS,
    B2500_DISABLED,
    B2500_MISSING,
    B2500_NO_VALUE,
    VOLT_UNITS,
    b2500_problem,
    find_b2500_sensors,
    is_b2500_host,
    numeric_value,
    find_cell_sensors,
    find_discharge_counter,
    guess_model,
    looks_like_ac,
)
from .extras import FLOW_NOTE, lang_of, start_cycles


# B2500 (1.1.0-dev2): what the b2500 step says when something is missing
B2500_CHECK = {
    "en": {
        B2500_MISSING: "⚠ **Not found on this B2500.** hm2mqtt only sends *Host Battery Voltage* and *Host Battery Current* when **Enable Extra Battery Data** is on. Turn it on, restart hm2mqtt, wait a minute and press **Submit** again.",
        B2500_DISABLED: "⚠ **Disabled in Home Assistant:** {entities}. Enable them (Settings → Entities), wait a minute and press **Submit** again.",
        B2500_NO_VALUE: "⚠ **No value yet:** {entities}. Is **Enable Extra Battery Data** on in hm2mqtt? After turning it on it takes about a minute before the values arrive.",
    },
    "nl": {
        B2500_MISSING: "⚠ **Niet gevonden op deze B2500.** hm2mqtt stuurt *Host Battery Voltage* en *Host Battery Current* alleen als **Enable Extra Battery Data** aan staat. Zet die aan, herstart hm2mqtt, wacht een minuut en druk opnieuw op **Verzenden**.",
        B2500_DISABLED: "⚠ **Uitgeschakeld in Home Assistant:** {entities}. Schakel ze in (Instellingen → Entiteiten), wacht een minuut en druk opnieuw op **Verzenden**.",
        B2500_NO_VALUE: "⚠ **Nog geen waarde:** {entities}. Staat **Enable Extra Battery Data** aan in hm2mqtt? Na het aanzetten duurt het ongeveer een minuut voordat de waarden binnenkomen.",
    },
    "de": {
        B2500_MISSING: "⚠ **Auf diesem B2500 nicht gefunden.** hm2mqtt sendet *Host Battery Voltage* und *Host Battery Current* nur, wenn **Enable Extra Battery Data** eingeschaltet ist. Einschalten, hm2mqtt neu starten, eine Minute warten und erneut auf **Senden** drücken.",
        B2500_DISABLED: "⚠ **In Home Assistant deaktiviert:** {entities}. Aktivieren (Einstellungen → Entitäten), eine Minute warten und erneut auf **Senden** drücken.",
        B2500_NO_VALUE: "⚠ **Noch kein Wert:** {entities}. Ist **Enable Extra Battery Data** in hm2mqtt eingeschaltet? Nach dem Einschalten dauert es etwa eine Minute, bis die Werte ankommen.",
    },
}


def _b2500_errors(hass: Any, volt: str, amp: str) -> dict[str, str]:
    """Both sensors must be the host battery, in V and A, and give a number."""
    from .const import CONF_B2500_CURRENT, CONF_B2500_VOLTAGE

    if volt == amp:
        return {CONF_B2500_CURRENT: "same_entity"}
    errors: dict[str, str] = {}
    for key, entity, units in ((CONF_B2500_VOLTAGE, volt, VOLT_UNITS), (CONF_B2500_CURRENT, amp, AMP_UNITS)):
        state = hass.states.get(entity)
        if not is_b2500_host(hass, entity):
            errors[key] = "b2500_not_host"
        elif state is not None and state.attributes.get("unit_of_measurement") not in units:
            errors[key] = "b2500_wrong_unit"
        elif numeric_value(hass, entity) is None:
            errors[key] = "b2500_no_value"
    return errors

CONF_CANDIDATE = "candidate"
MANUAL = "manual"
MANUAL_LABEL = {
    "en": "✎ Choose sensors manually",
    "nl": "✎ Zelf sensoren kiezen",
    "de": "✎ Sensoren selbst wählen",
}

CURRENT = "current"
CURRENT_LABEL = {
    "en": "✓ Keep the current sensors: ",
    "nl": "✓ Huidige sensoren houden: ",
    "de": "✓ Aktuelle Sensoren behalten: ",
}
CONF_RESTART = "restart"

SLUG_RE = re.compile(r"^[a-z0-9_]{1,20}$")


def _num(min_v: float, max_v: float, step: float, unit: str | None = None):
    cfg = selector.NumberSelectorConfig(
        min=min_v, max=max_v, step=step, mode=selector.NumberSelectorMode.BOX
    )
    if unit:
        cfg["unit_of_measurement"] = unit
    return selector.NumberSelector(cfg)


def _spec_schema(values: dict[str, Any]) -> vol.Schema:
    def d(key: str) -> Any:
        return values.get(key, DEFAULTS.get(key))

    purchase = values.get(CONF_PURCHASE_DATE)
    purchase_key = (
        vol.Required(CONF_PURCHASE_DATE, default=purchase)
        if purchase
        else vol.Required(CONF_PURCHASE_DATE)
    )
    return vol.Schema(
        {
            vol.Required(CONF_NOMINAL_KWH, default=d(CONF_NOMINAL_KWH)): _num(
                0.1, 100, 0.01, "kWh"
            ),
            vol.Required(CONF_RESERVE_KWH, default=d(CONF_RESERVE_KWH)): _num(
                0, 50, 0.01, "kWh"
            ),
            purchase_key: selector.DateSelector(),
            vol.Required(CONF_WARRANTY_YEARS, default=d(CONF_WARRANTY_YEARS)): _num(
                1, 30, 0.5, "y"
            ),
            vol.Required(CONF_CYCLE_LIFE, default=d(CONF_CYCLE_LIFE)): _num(
                100, 20000, 100
            ),
            vol.Required(CONF_CYCLE_EOL, default=d(CONF_CYCLE_EOL)): _num(
                1, 100, 1, "%"
            ),
            vol.Required(CONF_INITIAL_CYCLES, default=d(CONF_INITIAL_CYCLES)): _num(
                0, 20000, 0.1
            ),
            vol.Required(CONF_RED_PCT, default=d(CONF_RED_PCT)): _num(1, 100, 1, "%"),
            vol.Required(CONF_TOLERANCE_PCT, default=d(CONF_TOLERANCE_PCT)): _num(
                0, 25, 0.5, "%"
            ),
        }
    )


def _volt_selector() -> selector.EntitySelector:
    return selector.EntitySelector(
        selector.EntitySelectorConfig(domain="sensor", device_class="voltage")
    )


def _temp_selector() -> selector.EntitySelector:
    return selector.EntitySelector(
        selector.EntitySelectorConfig(domain="sensor", device_class="temperature")
    )


OPTIONAL_SENSORS = (
    (CONF_CELL_MAX_ENTITY, _volt_selector),
    (CONF_CELL_MIN_ENTITY, _volt_selector),
    (CONF_TEMP_MAX_ENTITY, _temp_selector),
    (CONF_TEMP_MIN_ENTITY, _temp_selector),
)


def _cell_fields(values: dict[str, Any]) -> dict[Any, Any]:
    """Optional cell voltage (cell balance) and cell temperature sensors."""
    fields: dict[Any, Any] = {}
    for key, make in OPTIONAL_SENSORS:
        current = values.get(key)
        marker = (
            vol.Optional(key, description={"suggested_value": current})
            if current
            else vol.Optional(key)
        )
        fields[marker] = make()
    return fields


def _validate_cells(data: dict[str, Any]) -> dict[str, str]:
    has_max = bool(data.get(CONF_CELL_MAX_ENTITY))
    has_min = bool(data.get(CONF_CELL_MIN_ENTITY))
    if has_max != has_min:
        return {CONF_CELL_MAX_ENTITY if not has_max else CONF_CELL_MIN_ENTITY: "cells_both"}
    if has_max and data[CONF_CELL_MAX_ENTITY] == data[CONF_CELL_MIN_ENTITY]:
        return {CONF_CELL_MIN_ENTITY: "same_entity"}
    return {}


def _validate_spec(data: dict[str, Any]) -> dict[str, str]:
    errors: dict[str, str] = {}
    if data[CONF_RESERVE_KWH] >= data[CONF_NOMINAL_KWH]:
        errors[CONF_RESERVE_KWH] = "reserve_too_large"
    return errors


class MarstekCapacityConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a battery."""

    VERSION = 1

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        self._candidates: list[Candidate] = []
        self._proposal: dict[str, Any] = {}
        self._ac_confirmed: str | None = None

    def _default_id(self) -> str:
        used = {e.unique_id for e in self._async_current_entries()}
        return next(
            (f"mt{i}" for i in range(1, MAX_BATTERIES + 1) if f"mt{i}" not in used),
            "mt1",
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 1: propose batteries found in Home Assistant."""
        existing = self._async_current_entries()
        if len(existing) >= MAX_BATTERIES:
            return self.async_abort(reason="max_batteries")

        if user_input is None:
            configured = {e.data.get(CONF_SOC_ENTITY) for e in existing}
            self._candidates = find_candidates(self.hass, exclude_soc=configured)
            if not self._candidates:
                return await self.async_step_details()
        else:
            choice = user_input[CONF_CANDIDATE]
            if choice != MANUAL:
                cand = self._candidates[int(choice)]
                self._proposal = {
                    CONF_NAME: cand.name,
                    CONF_SOC_ENTITY: cand.soc_entity,
                    CONF_POWER_ENTITY: cand.power_entity,
                }
            return await self.async_step_details()

        options = [
            selector.SelectOptionDict(
                value=str(i), label=f"{c.name}  ({c.soc_entity} + {c.power_entity})"
            )
            for i, c in enumerate(self._candidates)
        ]
        manual = MANUAL_LABEL.get(
            (self.hass.config.language or "en")[:2], MANUAL_LABEL["en"]
        )
        options.append(selector.SelectOptionDict(value=MANUAL, label=manual))
        schema = vol.Schema(
            {
                vol.Required(CONF_CANDIDATE, default="0"): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=options, mode=selector.SelectSelectorMode.LIST
                    )
                )
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            description_placeholders={
                "count": str(len(self._candidates)),
                "max": str(MAX_BATTERIES),
            },
        )

    async def async_step_details(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 2: id, name and the two sensors (pre-filled when found)."""
        errors: dict[str, str] = {}
        if user_input is not None:
            battery_id = user_input[CONF_BATTERY_ID].strip().lower()
            # Empty power: allowed for a B2500 V2 (the monitor computes it)
            power = user_input.get(CONF_POWER_ENTITY) or ""
            if not SLUG_RE.match(battery_id):
                errors[CONF_BATTERY_ID] = "invalid_id"
            elif power and user_input[CONF_SOC_ENTITY] == power:
                errors[CONF_POWER_ENTITY] = "same_entity"
            elif cell_errors := _validate_cells(user_input):
                errors.update(cell_errors)
            elif power and looks_like_ac(self.hass, power) and self._ac_confirmed != power:
                # Warn once; submitting again with the same sensor accepts it.
                self._ac_confirmed = power
                errors[CONF_POWER_ENTITY] = "looks_like_ac"
            else:
                # raise_on_progress=False: an earlier, abandoned attempt with the
                # same id must not block a new one.
                await self.async_set_unique_id(battery_id, raise_on_progress=False)
                self._abort_if_unique_id_configured()
                self._data = {**user_input, CONF_BATTERY_ID: battery_id}
                return await self.async_step_model()

        default_id = self._default_id()
        cells: dict[str, Any] = {}
        if soc := self._proposal.get(CONF_SOC_ENTITY):
            found = find_cell_sensors(self.hass, soc)
            if "max" in found and "min" in found:
                cells = {
                    CONF_CELL_MAX_ENTITY: found["max"],
                    CONF_CELL_MIN_ENTITY: found["min"],
                }
            if "temp_max" in found:
                cells[CONF_TEMP_MAX_ENTITY] = found["temp_max"]
            if "temp_min" in found:
                cells[CONF_TEMP_MIN_ENTITY] = found["temp_min"]
        suggested = {
            CONF_BATTERY_ID: default_id,
            CONF_NAME: default_id.upper(),
            **self._proposal,
            **cells,
            **(user_input or {}),
        }
        schema = vol.Schema(
            {
                vol.Required(CONF_BATTERY_ID): str,
                vol.Required(CONF_NAME): str,
                vol.Required(CONF_SOC_ENTITY): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor")
                ),
                vol.Optional(CONF_POWER_ENTITY): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor", device_class="power")
                ),
                **{vol.Optional(key): make() for key, make in OPTIONAL_SENSORS},
            }
        )
        return self.async_show_form(
            step_id="details",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
            errors=errors,
        )

    async def async_step_model(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 3: which Marstek, installed when. Factory data follow from
        the model, so for a known model this is the last step."""
        errors: dict[str, str] = {}
        if user_input is not None:
            model = user_input[CONF_MODEL]
            if model == MODEL_B2500_V1:
                # No battery voltage/current: nothing to measure on the DC side yet
                return self.async_abort(reason="b2500_v1")
            self._data[CONF_MODEL] = model
            self._data[CONF_PURCHASE_DATE] = user_input[CONF_PURCHASE_DATE]
            if model == MODEL_B2500_V2:
                return await self.async_step_b2500()
            if not self._data.get(CONF_POWER_ENTITY):
                errors[CONF_MODEL] = "power_required"
        if user_input is not None and not errors:
            model = user_input[CONF_MODEL]
            if model in PACK_MODELS:
                return await self.async_step_packs()
            if model == MODEL_OTHER:
                return await self.async_step_specs()
            return self._create(preset_for(model))

        guess = guess_model(self.hass, self._data[CONF_SOC_ENTITY]) or MODEL_E_V12
        schema = vol.Schema(
            {
                vol.Required(CONF_MODEL, default=guess): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=MODELS,
                        translation_key="model",
                        mode=selector.SelectSelectorMode.LIST,
                    )
                ),
                vol.Required(CONF_PURCHASE_DATE): selector.DateSelector(),
            }
        )
        counter = find_discharge_counter(self.hass, self._data[CONF_SOC_ENTITY])
        kwh = counter_kwh(self.hass, counter)
        note = ""
        if counter and kwh:
            lang = lang_of(self.hass.config.language)
            shown = f"{kwh:,.1f}"
            if lang in ("nl", "de"):
                shown = shown.replace(",", "_").replace(".", ",").replace("_", ".")
            note = "\n\n" + FLOW_NOTE[lang].format(entity=counter, kwh=shown)
        return self.async_show_form(
            step_id="model",
            data_schema=schema,
            errors=errors,
            description_placeholders={"name": self._data[CONF_NAME], "counter": note},
        )

    async def async_step_b2500(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """B2500 V2 (test): battery voltage and current; the monitor makes the
        DC power from them (no power sensor of its own on the B2500).
        1.1.0-dev2: checks that both are the host battery and give a number
        now, and says what to do when they are missing (plug and play)."""
        errors: dict[str, str] = {}
        if user_input is not None:
            volt, amp = user_input[CONF_B2500_VOLTAGE], user_input[CONF_B2500_CURRENT]
            errors = _b2500_errors(self.hass, volt, amp)
            if not errors:
                self._data.update(user_input)
                self._data[CONF_POWER_ENTITY] = b2500_power_entity(self._data[CONF_BATTERY_ID])
                return self._create(preset_for(MODEL_B2500_V2))
        soc = self._data[CONF_SOC_ENTITY]
        suggested = {**find_b2500_sensors(self.hass, soc), **(user_input or {})}
        problem, entities = b2500_problem(self.hass, soc, user_input)
        check = ""
        if problem:
            lang = lang_of(self.hass.config.language)
            check = "\n\n" + B2500_CHECK[lang][problem].format(
                entities=", ".join(f"`{e}`" for e in entities) or "–"
            )
        schema = vol.Schema(
            {
                vol.Required(CONF_B2500_VOLTAGE): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor", device_class="voltage")
                ),
                vol.Required(CONF_B2500_CURRENT): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor", device_class="current")
                ),
            }
        )
        return self.async_show_form(
            step_id="b2500",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
            errors=errors,
            description_placeholders={"name": self._data[CONF_NAME], "check": check},
        )

    async def async_step_packs(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Venus D / Venus E Pro: capacity depends on the number of packs."""
        model = self._data[CONF_MODEL]
        if user_input is not None:
            packs = int(user_input[CONF_PACKS])
            self._data[CONF_PACKS] = packs
            return self._create(preset_for(model, packs))
        schema = vol.Schema(
            {vol.Required(CONF_PACKS, default=1): _num(1, MAX_PACKS, 1)}
        )
        per_pack = MODEL_PRESETS[model][CONF_NOMINAL_KWH]
        lang = (self.hass.config.language or "en")[:2]
        kwh = f"{per_pack:.2f}".replace(".", "," if lang in ("nl", "de") else ".")
        return self.async_show_form(
            step_id="packs",
            data_schema=schema,
            description_placeholders={
                "model": "Venus D" if model == "venus_d" else "Venus E Pro",
                "kwh": kwh,
            },
        )

    def _with_counter(self, data: dict[str, Any]) -> dict[str, Any]:
        """Cycles before the monitor from the battery's own discharge counter
        (AC side, an estimate), unless a start value was entered."""
        if float(data.get(CONF_INITIAL_CYCLES) or 0):
            return data
        counter = find_discharge_counter(self.hass, data[CONF_SOC_ENTITY])
        kwh = counter_kwh(self.hass, counter)
        if counter and kwh:
            usable = float(data[CONF_NOMINAL_KWH]) - float(data[CONF_RESERVE_KWH])
            data = {
                **data,
                CONF_INITIAL_CYCLES: start_cycles(kwh, usable),
                CONF_CYCLE_COUNTER: counter,
            }
        return data

    def _create(self, preset: dict[str, Any]) -> ConfigFlowResult:
        data = {
            **{k: v for k, v in DEFAULTS.items() if k != CONF_POWER_SIGN},
            **preset,
            **self._data,
        }
        return self._entry(self._with_counter(data))

    def _entry(self, data: dict[str, Any]) -> ConfigFlowResult:
        # First battery while Home Assistant runs (0.5.5-rc4): the card is only
        # loaded in pages opened after this, so say once: refresh the page.
        # Not set up yet (first install) or set up while running without a battery
        first = not self._async_current_entries() and (
            f"{DOMAIN}_version" not in self.hass.data or bool(self.hass.data.get(f"{DOMAIN}_late"))
        )
        return self.async_create_entry(
            title=self._data[CONF_NAME], data=data, description="refresh" if first else None
        )

    async def async_step_specs(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Other model: enter the factory data yourself."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _validate_spec(user_input)
            if not errors:
                return self._entry(self._with_counter({**self._data, **user_input}))
        values = {CONF_PURCHASE_DATE: self._data.get(CONF_PURCHASE_DATE), **(user_input or {})}
        return self.async_show_form(
            step_id="specs",
            data_schema=_spec_schema(values),
            errors=errors,
        )

    async def async_step_demo(self, data: dict[str, Any]) -> ConfigFlowResult:
        """Demo battery (0.5.5), added by the service marstek_capacity_monitor.demo."""
        await self.async_set_unique_id(data[CONF_BATTERY_ID])
        self._abort_if_unique_id_configured()
        return self.async_create_entry(title=data[CONF_NAME], data=data)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return MarstekCapacityOptionsFlow()


def _sensitivity_selector() -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=SENSITIVITIES,
            translation_key="sensitivity",
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )


class MarstekCapacityOptionsFlow(OptionsFlow):
    """Change factory data / warranty terms later, or restore a back-up."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return self.async_show_menu(
            step_id="init", menu_options=["settings", "sensors", "ems", "restore"]
        )

    # -- the EMS connection (2.0.0): one setting for all batteries ------------

    async def async_step_ems(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Shall I connect to the EMS? Off by default; the answer is for the whole installation."""
        from .ems import describe as ems_describe
        from .ems import get_hub

        hub = get_hub(self.hass)
        if hub is None:
            return self.async_abort(reason="not_ready")
        if user_input is not None:
            await hub.async_set(aan=bool(user_input.get(CONF_EMS)), gevraagd=True)
            return self.async_create_entry(data=dict(self.config_entry.options))
        return self.async_show_form(
            step_id="ems",
            data_schema=vol.Schema(
                {vol.Required(CONF_EMS, default=hub.aan): selector.BooleanSelector()}
            ),
            description_placeholders={"found": ems_describe(self.hass.config.language, hub.scan())},
        )

    # -- change the SOC / power sensor later (0.5.5-rc2) --------------------

    def _sensor_label(self, name: str, soc: str, power: str) -> str:
        """Name plus both sensors with their value now, so the right pair is
        easy to recognise (a power sensor that never shows 0 W stands out)."""

        def now(entity_id: str) -> str:
            st = self.hass.states.get(entity_id)
            if st is None or st.state in ("unknown", "unavailable"):
                return "?"
            unit = st.attributes.get("unit_of_measurement") or ""
            return f"{st.state} {unit}".strip()

        return f"{name}  ({soc}: {now(soc)} · {power}: {now(power)})"

    async def async_step_sensors(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose another SOC / power pair: the current one, one the scan
        finds, or choose yourself. Measurements stay with the battery unless
        the user starts over."""
        entry = self.config_entry
        cur_soc, cur_power = entry.data[CONF_SOC_ENTITY], entry.data[CONF_POWER_ENTITY]
        if user_input is not None:
            choice = user_input[CONF_CANDIDATE]
            restart = bool(user_input.get(CONF_RESTART))
            if choice == MANUAL:
                self._restart = restart
                return await self.async_step_sensors_manual()
            if choice == CURRENT:
                return await self._apply_sensors(cur_soc, cur_power, restart)
            cand = self._found[int(choice)]
            return await self._apply_sensors(cand.soc_entity, cand.power_entity, restart)

        others = {
            e.data.get(CONF_SOC_ENTITY)
            for e in self.hass.config_entries.async_entries(DOMAIN)
            if e.entry_id != entry.entry_id
        }
        self._found = [
            c
            for c in find_candidates(self.hass, exclude_soc=others)
            if (c.soc_entity, c.power_entity) != (cur_soc, cur_power)
        ]
        lang = (self.hass.config.language or "en")[:2]
        options = [
            selector.SelectOptionDict(
                value=CURRENT,
                label=CURRENT_LABEL.get(lang, CURRENT_LABEL["en"])
                + self._sensor_label("", cur_soc, cur_power).strip(),
            )
        ]
        options += [
            selector.SelectOptionDict(
                value=str(i), label=self._sensor_label(c.name, c.soc_entity, c.power_entity)
            )
            for i, c in enumerate(self._found)
        ]
        options.append(
            selector.SelectOptionDict(value=MANUAL, label=MANUAL_LABEL.get(lang, MANUAL_LABEL["en"]))
        )
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_CANDIDATE, default="0" if self._found else MANUAL
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=options, mode=selector.SelectSelectorMode.LIST)
                ),
                vol.Required(CONF_RESTART, default=False): selector.BooleanSelector(),
            }
        )
        return self.async_show_form(
            step_id="sensors",
            data_schema=schema,
            description_placeholders={"count": str(len(self._found))},
        )

    async def async_step_sensors_manual(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self.config_entry
        errors: dict[str, str] = {}
        if user_input is not None:
            soc, power = user_input[CONF_SOC_ENTITY], user_input[CONF_POWER_ENTITY]
            restart = bool(user_input.get(CONF_RESTART))
            if soc == power:
                errors[CONF_POWER_ENTITY] = "same_entity"
            elif looks_like_ac(self.hass, power) and getattr(self, "_ac_confirmed", None) != power:
                # Warn once; submitting again with the same sensor accepts it.
                self._ac_confirmed = power
                errors[CONF_POWER_ENTITY] = "looks_like_ac"
            else:
                return await self._apply_sensors(soc, power, restart)
        defaults = {
            CONF_SOC_ENTITY: entry.data[CONF_SOC_ENTITY],
            CONF_POWER_ENTITY: entry.data[CONF_POWER_ENTITY],
            CONF_RESTART: getattr(self, "_restart", False),
            **(user_input or {}),
        }
        schema = vol.Schema(
            {
                vol.Required(CONF_SOC_ENTITY): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor")
                ),
                vol.Required(CONF_POWER_ENTITY): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor", device_class="power")
                ),
                vol.Required(CONF_RESTART): selector.BooleanSelector(),
            }
        )
        return self.async_show_form(
            step_id="sensors_manual",
            data_schema=self.add_suggested_values_to_schema(schema, defaults),
            errors=errors,
        )

    async def _apply_sensors(self, soc: str, power: str, restart: bool) -> ConfigFlowResult:
        entry = self.config_entry
        changed = (soc, power) != (entry.data[CONF_SOC_ENTITY], entry.data[CONF_POWER_ENTITY])
        monitor = getattr(entry, "runtime_data", None)
        if monitor is not None and (changed or restart):
            await monitor.async_sensors_changed(restart=restart)
        if changed:
            # Same battery, same entities, same stored measurements; only the
            # source changes. The update reloads the battery with the new pair.
            self.hass.config_entries.async_update_entry(
                entry, data={**entry.data, CONF_SOC_ENTITY: soc, CONF_POWER_ENTITY: power}
            )
        return self.async_create_entry(data=dict(entry.options))

    async def async_step_restore(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Restore a back-up (0.5.5): the report file (or JSON) of the
        monitor. Merge keeps everything from both; replace makes the file win.
        A full back-up of the current data is always written first."""
        errors: dict[str, str] = {}
        if user_input is not None:
            from homeassistant.components.file_upload import process_uploaded_file

            from .export import ExportError

            def _read() -> str:
                with process_uploaded_file(self.hass, user_input["file"]) as path:
                    return path.read_text(encoding="utf-8")

            monitor = getattr(self.config_entry, "runtime_data", None)
            try:
                text = await self.hass.async_add_executor_job(_read)
                if monitor is None:
                    raise ExportError("not running")
                done = await monitor.async_restore(text, user_input["mode"])
            except ExportError:
                errors["base"] = "restore_invalid"
            except (OSError, UnicodeDecodeError, ValueError):
                errors["base"] = "restore_unreadable"
            else:
                return self.async_abort(
                    reason="restored",
                    description_placeholders={"records": str(done["records"]), "full": str(done["full"])},
                )
        schema = vol.Schema(
            {
                vol.Required("file"): selector.FileSelector(
                    selector.FileSelectorConfig(accept=".html,.htm,.json")
                ),
                vol.Required("mode", default="merge"): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=RESTORE_MODES, translation_key="restore_mode")
                ),
            }
        )
        return self.async_show_form(step_id="restore", data_schema=schema, errors=errors)

    async def async_step_settings(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        current = {**self.config_entry.data, **self.config_entry.options}
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _validate_spec(user_input) or _validate_cells(user_input)
            if not errors:
                # Clearing an optional field must clear it, not keep the old one
                for key, _make in OPTIONAL_SENSORS:
                    user_input.setdefault(key, "")
                # Keep what the form does not show (counter, declined extras)
                kept = {
                    k: v for k, v in self.config_entry.options.items() if k in HIDDEN_OPTIONS
                }
                # A changed start value is the user's own, no longer the counter's
                if float(user_input[CONF_INITIAL_CYCLES]) != float(
                    current.get(CONF_INITIAL_CYCLES) or 0
                ):
                    kept[CONF_CYCLE_COUNTER] = ""
                return self.async_create_entry(data={**kept, **user_input})
            current.update(user_input)
        schema = _spec_schema(current).extend(_cell_fields(current)).extend(
            {
                vol.Required(
                    CONF_POWER_SIGN,
                    default=current.get(CONF_POWER_SIGN, DEFAULTS[CONF_POWER_SIGN]),
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=SIGN_MODES, translation_key="power_sign"
                    )
                ),
                vol.Required(
                    CONF_NOTIFY,
                    default=bool(current.get(CONF_NOTIFY, DEFAULTS[CONF_NOTIFY])),
                ): selector.BooleanSelector(),
                vol.Required(
                    CONF_SIDEBAR,
                    default=bool(current.get(CONF_SIDEBAR, DEFAULTS[CONF_SIDEBAR])),
                ): selector.BooleanSelector(),
                vol.Required(
                    CONF_SOC_SENSITIVITY,
                    default=current.get(CONF_SOC_SENSITIVITY, DEFAULTS[CONF_SOC_SENSITIVITY]),
                ): _sensitivity_selector(),
                vol.Required(
                    CONF_CELL_SENSITIVITY,
                    default=current.get(CONF_CELL_SENSITIVITY, DEFAULTS[CONF_CELL_SENSITIVITY]),
                ): _sensitivity_selector(),
            }
        )
        return self.async_show_form(step_id="settings", data_schema=schema, errors=errors)
