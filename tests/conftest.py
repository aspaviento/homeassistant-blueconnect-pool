"""Fixtures using real Home Assistant classes and synthetic cloud data."""

import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from custom_components.blueconnect_pool.coordinator import BlueConnectCoordinator


@pytest_asyncio.fixture
async def hass(tmp_path):
    instance = HomeAssistant(str(tmp_path))
    await instance.config.async_update(time_zone="Europe/Madrid")
    yield instance
    await instance.async_stop()


@pytest.fixture
def entry():
    return ConfigEntry(
        version=1,
        minor_version=1,
        domain="blueconnect_pool",
        title="Synthetic pool",
        data={
            "email": "synthetic@example.invalid",
            "password": "synthetic-password",
            "pool_id": "synthetic-pool",
            "blue_id": "synthetic-device",
        },
        options={"valid_windows": "09:00-10:00,15:00-16:00", "scan_interval": 60},
        source="user",
        unique_id="synthetic-device",
        discovery_keys={},
        subentries_data=None,
    )


@pytest.fixture
def payload():
    def make(stamp="2030-01-01T08:30:00Z"):
        data = json.loads((Path(__file__).parent / "sample_last_measurements.json").read_text())
        data["last_blue_measure_timestamp"] = stamp
        for item in data["data"]:
            item["timestamp"] = stamp
        return data

    return make


@pytest.fixture
def coordinator(hass, entry):
    with patch("custom_components.blueconnect_pool.coordinator.async_get_clientsession"):
        instance = BlueConnectCoordinator(hass, entry)
    instance._client = AsyncMock()
    return instance
