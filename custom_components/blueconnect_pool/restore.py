"""Recover accepted readings from Home Assistant's existing entity history."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from functools import partial

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er

from .const import CONF_BLUE_ID, DOMAIN, MEASUREMENT_NAMES
from .coordinator import Measurement, parse_pool_data

_LOGGER = logging.getLogger(__name__)
HISTORY_LOOKBACK = timedelta(days=10)


def readings_from_history(
    history: dict[str, list[State]],
    now: datetime,
    timestamp_valid: Callable[[datetime | None], bool],
) -> dict[str, Measurement]:
    """Select the newest explicitly accepted reading for each measurement."""
    readings: dict[str, Measurement] = {}
    observed_at: dict[str, datetime] = {}
    for name, states in history.items():
        for state in states:
            attributes = state.attributes
            if attributes.get("accepted") is not True:
                continue
            try:
                value = float(state.state)
            except (TypeError, ValueError):
                continue
            payload = {
                "status": "OK",
                "data": [
                    {
                        **{
                            key: attributes.get(key)
                            for key in (
                                "timestamp",
                                "expired",
                                "trend",
                                "issuer",
                                "ok_min",
                                "ok_max",
                                "warning_low",
                                "warning_high",
                                "gauge_min",
                                "gauge_max",
                            )
                        },
                        "name": name,
                        "value": value,
                    }
                ],
            }
            measurement = parse_pool_data(payload, now).measurements.get(name)
            if measurement is None or not timestamp_valid(measurement.timestamp):
                continue
            if measurement.timestamp > now:
                continue
            previous = readings.get(name)
            if (
                previous is None
                or measurement.timestamp > previous.timestamp
                or (measurement.timestamp == previous.timestamp and state.last_updated > observed_at[name])
            ):
                readings[name] = measurement
                observed_at[name] = state.last_updated
    return readings


async def async_read_history(
    hass: HomeAssistant,
    entry: ConfigEntry,
    names: set[str],
    now: datetime,
) -> dict[str, list[State]]:
    """Read only this entry's registered sensors using Recorder's worker."""
    if "recorder" not in hass.config.components:
        return {}

    from homeassistant.components.recorder.history import get_significant_states
    from homeassistant.exceptions import HomeAssistantError
    from homeassistant.helpers.recorder import get_instance
    from sqlalchemy.exc import SQLAlchemyError

    registry = er.async_get(hass)
    entity_ids = {
        entity_id: name
        for name in MEASUREMENT_NAMES
        if name in names
        if (entity_id := registry.async_get_entity_id("sensor", DOMAIN, f"{entry.data[CONF_BLUE_ID]}_{name}"))
        and registry.entities[entity_id].config_entry_id == entry.entry_id
    }
    if not entity_ids:
        return {}
    try:
        recorder = get_instance(hass)
        if not await recorder.async_db_ready:
            return {}
        history = await recorder.async_add_executor_job(
            partial(
                get_significant_states,
                hass,
                now - HISTORY_LOOKBACK,
                now,
                entity_ids=list(entity_ids),
                significant_changes_only=False,
                minimal_response=False,
                no_attributes=False,
            )
        )
    except (HomeAssistantError, SQLAlchemyError, OSError, RuntimeError):
        _LOGGER.warning("Could not recover accepted BlueConnect readings from Recorder")
        return {}
    return {name: history.get(entity_id, []) for entity_id, name in entity_ids.items()}
