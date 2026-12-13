"""Regression tests for reading retention, filtering and diagnostics."""

from datetime import UTC, datetime, time, timedelta
from unittest.mock import patch

import pytest
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import UpdateFailed

from custom_components.blueconnect_pool.api import BlueConnectApiError, BlueConnectAuthError
from custom_components.blueconnect_pool.coordinator import (
    is_time_in_windows,
    parse_pool_data,
    parse_timestamp,
    parse_windows,
)

pytestmark = pytest.mark.asyncio


async def poll(coordinator, payload, now):
    coordinator._client.async_last_measurements.side_effect = None
    coordinator._client.async_last_measurements.return_value = payload
    with patch("custom_components.blueconnect_pool.coordinator.datetime", wraps=datetime) as clock:
        clock.now.return_value = now
        return await coordinator._async_update_data()


async def test_retained_age_expiration_and_successful_poll(coordinator, payload):
    now = datetime(2030, 1, 1, 8, 45, tzinfo=UTC)
    first = await poll(coordinator, payload(), now)
    assert first.measurements["ph"].measurement_age_hours == 0.25
    second = await poll(coordinator, payload("2030-01-01T09:00:22Z"), now + timedelta(hours=2))
    assert second.last_poll_status == "outside_valid_window"
    assert second.measurements["ph"].timestamp == first.measurements["ph"].timestamp
    assert second.measurements["ph"].measurement_age_hours == 2.25
    assert second.measurements["ph"].expired is None
    coordinator._client.async_last_measurements.side_effect = BlueConnectApiError("Synthetic outage")
    third = await coordinator._async_update_data()
    assert third.last_poll_status == "failed"
    assert third.last_successful_poll_timestamp == second.last_successful_poll_timestamp


async def test_reload_restores_readings_and_rechecks_windows(coordinator, payload):
    now = datetime(2030, 1, 1, 8, 45, tzinfo=UTC)
    await poll(coordinator, payload(), now)
    coordinator._last_accepted = None
    await coordinator.async_load_cached_data()
    assert coordinator._last_accepted.measurements["ph"].value == 6.8
    assert coordinator._last_accepted.measurements["ph"].expired is None
    data = await poll(coordinator, payload("2030-01-01T09:00:22Z"), now + timedelta(hours=2))
    assert data.accepted
    coordinator._valid_windows = parse_windows("15:00-16:00")
    coordinator._last_accepted = None
    await coordinator.async_load_cached_data()
    assert coordinator._last_accepted is None


async def test_empty_and_malformed_payload_preserve_reading(coordinator, payload):
    now = datetime(2030, 1, 1, 8, 45, tzinfo=UTC)
    first = await poll(coordinator, payload(), now)
    for items in ([], [None], "invalid", [{"name": "ph", "value": True}], [{"name": "ph", "value": float("nan")}]):
        bad = payload()
        bad["data"] = items
        result = await poll(coordinator, bad, now)
        assert result.last_poll_status == "failed"
        assert result.measurements["ph"].value == first.measurements["ph"].value


async def test_each_measurement_timestamp_and_older_payload(coordinator, payload):
    now = datetime(2030, 1, 1, 8, 45, tzinfo=UTC)
    first = await poll(coordinator, payload(), now)
    mixed = payload("2030-01-01T08:40:00Z")
    mixed["data"][1]["timestamp"] = "2030-01-01T07:40:00Z"
    mixed["data"][1]["value"] = 1
    result = await poll(coordinator, mixed, now)
    assert result.measurements["ph"].value == first.measurements["ph"].value
    assert result.measurements["temperature"].timestamp.minute == 40
    old = await poll(coordinator, payload("2030-01-01T08:10:00Z"), now)
    assert old.measurements["temperature"].timestamp.minute == 40
    assert old.last_poll_status == "ok"


async def test_auth_failure_requests_reauth_even_with_cache(coordinator, payload):
    await poll(coordinator, payload(), datetime(2030, 1, 1, 8, 45, tzinfo=UTC))
    coordinator._client.async_last_measurements.side_effect = BlueConnectAuthError("Synthetic")
    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()


async def test_no_cache_first_failure_and_rejection(coordinator, payload):
    with pytest.raises(UpdateFailed):
        await poll(coordinator, {"status": "OK", "data": []}, datetime.now(UTC))
    result = await poll(coordinator, payload("2030-01-01T09:00:22Z"), datetime.now(UTC))
    assert not result.accepted
    assert not result.measurements


async def test_cache_has_no_credentials_or_account_ids(coordinator, payload, hass, entry):
    await poll(coordinator, payload(), datetime.now(UTC))
    from pathlib import Path

    text = (Path(hass.config.config_dir) / ".storage" / f"blueconnect_pool.{entry.entry_id}").read_text()
    for forbidden in ("email", "password", "swimming_pool_id", "blue_device_serial", "synthetic-device"):
        assert forbidden not in text


async def test_boundaries_timezone_and_overnight(coordinator):
    assert coordinator._timestamp_in_window(datetime(2030, 1, 1, 8, tzinfo=UTC))
    assert not coordinator._timestamp_in_window(datetime(2030, 1, 1, 9, 0, 22, tzinfo=UTC))
    # The same local windows use UTC+2 in summer.
    assert coordinator._timestamp_in_window(datetime(2030, 7, 1, 7, tzinfo=UTC))
    overnight = parse_windows("22:00-02:00")
    assert is_time_in_windows(time(23), overnight)
    assert is_time_in_windows(time(1), overnight)
    assert not is_time_in_windows(time(2), overnight)
    assert parse_timestamp("2030-01-01T08:00:00") is None


async def test_sample_zones(payload):
    parsed = parse_pool_data(payload(), datetime.now(UTC))
    assert {k: v.zone for k, v in parsed.measurements.items()} == {
        "temperature": "ok",
        "ph": "warning",
        "orp": "warning",
    }


async def test_expired_cloud_reading_stays_expired_when_retained(coordinator, payload):
    data = payload()
    for item in data["data"]:
        item["expired"] = True
    await poll(coordinator, data, datetime.now(UTC))
    result = await poll(coordinator, payload("2030-01-01T09:00:22Z"), datetime.now(UTC))
    assert result.measurements["ph"].expired is True


async def test_remove_entry_cleans_cache(coordinator, payload, hass, entry):
    from custom_components.blueconnect_pool import async_remove_entry

    await poll(coordinator, payload(), datetime.now(UTC))
    await async_remove_entry(hass, entry)
    assert await coordinator._store.async_load() is None


async def test_entities_show_retained_reading_and_diagnostics(coordinator, payload, entry):
    from custom_components.blueconnect_pool.binary_sensor import BINARY_SENSORS, BlueConnectExpiredSensor
    from custom_components.blueconnect_pool.sensor import SENSORS, BlueConnectSensor

    data = await poll(coordinator, payload(), datetime.now(UTC))
    coordinator.async_set_updated_data(data)
    ph = BlueConnectSensor(coordinator, entry, SENSORS[1])
    assert ph.available and ph.native_value == 6.8
    assert ph.extra_state_attributes["accepted"] is True
    retained = await poll(coordinator, payload("2030-01-01T09:00:22Z"), datetime.now(UTC))
    coordinator.async_set_updated_data(retained)
    assert ph.available and ph.native_value == 6.8
    expired = BlueConnectExpiredSensor(coordinator, entry, BINARY_SENSORS[1])
    assert expired.is_on is None


async def test_cache_write_failure_retries_without_losing_live_data(coordinator, payload):
    from unittest.mock import AsyncMock

    coordinator._store.async_save = AsyncMock(side_effect=OSError("Synthetic disk error"))
    now = datetime.now(UTC)
    result = await poll(coordinator, payload(), now)
    assert result.accepted and coordinator._cache_dirty
    coordinator._store.async_save.side_effect = None
    await poll(coordinator, payload(), now)
    assert coordinator._store.async_save.await_count == 2
    assert not coordinator._cache_dirty


async def test_corrupt_cached_payload_is_ignored(coordinator):
    from unittest.mock import AsyncMock

    coordinator._store.async_load = AsyncMock(return_value={"data": [None, {"name": []}]})
    await coordinator.async_load_cached_data()
    assert coordinator._last_accepted is None
