"""Upgrade continuity using accepted states recorded by earlier releases."""

import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.core import State
from homeassistant.helpers import entity_registry as er
from sqlalchemy.exc import SQLAlchemyError

from custom_components.blueconnect_pool.restore import async_read_history, readings_from_history

NOW = datetime(2030, 1, 3, 8, tzinfo=UTC)
ACCEPTED = "2030-01-01T14:55:43+00:00"
REJECTED = "2030-01-02T09:00:22+00:00"


def state(value="7.4", timestamp=ACCEPTED, accepted=True, **attributes):
    return State(
        "sensor.synthetic_ph",
        value,
        {
            "accepted": accepted,
            "timestamp": timestamp,
            "ok_min": 7.2,
            "ok_max": 7.6,
            "warning_low": 6.6,
            "warning_high": 8.4,
            "issuer": "sigfox",
            **attributes,
        },
    )


def test_selects_measurement_timestamp_not_history_row_time(coordinator):
    history = {
        "ph": [
            state("unavailable"),
            state(timestamp=REJECTED, accepted=False),
            state(timestamp=REJECTED),  # Recheck the window even if an old flag said accepted.
            state("7.4", ACCEPTED),
            state("7.1", "2030-01-01T08:30:00Z"),
            state("7.0", "2029-12-31T14:30:00Z"),
        ]
    }
    result = readings_from_history(history, NOW, coordinator._timestamp_in_window)
    assert result["ph"].value == 7.4
    assert result["ph"].timestamp.isoformat() == ACCEPTED
    assert result["ph"].measurement_age_hours > 40


@pytest.mark.parametrize(
    "invalid",
    [
        state("unknown"),
        state("nan"),
        state("inf"),
        state(accepted=False),
        state(timestamp="invalid"),
        state(timestamp="2030-01-01T15:00:00"),
        state(timestamp="2031-01-01T08:30:00Z"),
        state(timestamp=REJECTED),
    ],
)
def test_ignores_unusable_or_rejected_states(coordinator, invalid):
    assert not readings_from_history({"ph": [invalid]}, NOW, coordinator._timestamp_in_window)


@pytest.mark.asyncio
async def test_upgrade_restores_all_sensors_and_persists(coordinator):
    history = {name: [state(value)] for name, value in (("ph", "7.4"), ("orp", "760"), ("temperature", "8.0"))}
    with (
        patch("custom_components.blueconnect_pool.restore.async_read_history", return_value=history),
        patch("custom_components.blueconnect_pool.coordinator.datetime", wraps=datetime) as clock,
    ):
        clock.now.return_value = NOW
        await coordinator.async_restore_data()
    result = coordinator._last_accepted
    assert set(result.measurements) == {"ph", "orp", "temperature"}
    assert result.measurements["ph"].timestamp.isoformat() == ACCEPTED
    assert result.measurements["ph"].expired is None
    assert result.last_successful_poll_timestamp is None
    # A rejected cloud response must leave the recovered measurements available.
    coordinator._client.async_last_measurements.return_value = {
        "status": "OK",
        "data": [{"name": "ph", "value": 7.5, "timestamp": REJECTED}],
    }
    returned = await coordinator._async_update_data()
    assert returned.accepted
    assert returned.last_poll_status == "outside_valid_window"
    assert returned.measurements["ph"].value == 7.4
    coordinator._last_accepted = None
    await coordinator.async_load_cached_data()
    assert coordinator._last_accepted.measurements["orp"].value == 760
    # Subsequent reloads with a complete cache must not read history again.
    with patch("custom_components.blueconnect_pool.restore.async_read_history", new_callable=AsyncMock) as read:
        await coordinator.async_restore_data()
    read.assert_not_awaited()


@pytest.mark.asyncio
async def test_partial_cache_only_recovers_missing_sensors(coordinator):
    with patch(
        "custom_components.blueconnect_pool.restore.async_read_history",
        return_value={"ph": [state(timestamp="2020-01-01T08:30:00Z")]},
    ):
        await coordinator.async_restore_data()
    with patch(
        "custom_components.blueconnect_pool.restore.async_read_history",
        return_value={
            "ph": [state("1.0", timestamp="2020-01-01T08:30:00Z")],
            "orp": [state("760", timestamp="2020-01-01T08:30:00Z")],
        },
    ) as read:
        await coordinator.async_restore_data()
    assert read.call_args.args[2] == {"temperature", "orp"}
    assert coordinator._last_accepted.measurements["ph"].value == 7.4
    assert coordinator._last_accepted.measurements["orp"].value == 760


@pytest.mark.asyncio
async def test_no_recorder_is_optional(hass, entry):
    assert await async_read_history(hass, entry, {"ph"}, NOW) == {}


@pytest.mark.asyncio
async def test_recorder_queries_registered_sensor_and_all_attribute_changes(hass, entry):
    from homeassistant.helpers import frame

    frame.async_setup(hass)
    from homeassistant.helpers import device_registry as dr

    if hasattr(dr, "async_setup"):
        dr.async_setup(hass)
    await dr.async_load(hass)
    from homeassistant.config_entries import ConfigEntries

    hass.config_entries = ConfigEntries(hass, {})
    await hass.config_entries.async_initialize()
    with patch.object(hass.config_entries, "async_setup", new_callable=AsyncMock):
        await hass.config_entries.async_add(entry)
    await er.async_load(hass)
    registry = er.async_get(hass)
    registered = registry.async_get_or_create(
        "sensor",
        "blueconnect_pool",
        "synthetic-device_ph",
        config_entry=entry,
        suggested_object_id="renamed_pool_ph",
    )
    hass.config.components.add("recorder")
    recorder = MagicMock()
    recorder.async_db_ready = asyncio.get_running_loop().create_future()
    recorder.async_db_ready.set_result(True)
    recorder.async_add_executor_job = AsyncMock(return_value={registered.entity_id: [state()]})
    with patch("homeassistant.helpers.recorder.get_instance", return_value=recorder):
        result = await async_read_history(hass, entry, {"ph", "orp"}, NOW)
    assert set(result) == {"ph"}
    assert result["ph"][0].state == "7.4"
    query = recorder.async_add_executor_job.call_args.args[0]
    assert query.keywords["entity_ids"] == [registered.entity_id]
    assert query.keywords["significant_changes_only"] is False
    assert query.keywords["minimal_response"] is False
    assert query.keywords["no_attributes"] is False
    assert query.args[1] == NOW - timedelta(days=10)
    recorder.async_add_executor_job.side_effect = SQLAlchemyError("Synthetic failure")
    with patch("homeassistant.helpers.recorder.get_instance", return_value=recorder):
        assert await async_read_history(hass, entry, {"ph"}, NOW) == {}


def test_same_reading_uses_latest_recorded_expiration(coordinator):
    older = State(
        "sensor.synthetic_ph",
        "7.4",
        {
            "accepted": True,
            "timestamp": ACCEPTED,
            "expired": False,
        },
        last_updated=NOW - timedelta(hours=2),
    )
    newer = State(
        "sensor.synthetic_ph",
        "7.4",
        {
            "accepted": True,
            "timestamp": ACCEPTED,
            "expired": True,
        },
        last_updated=NOW - timedelta(hours=1),
    )
    result = readings_from_history({"ph": [newer, older]}, NOW, coordinator._timestamp_in_window)
    assert result["ph"].expired is True
