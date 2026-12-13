"""BlueConnect Pool integration."""

from __future__ import annotations

import asyncio

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_DEVICE_ID, Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr

from .const import DOMAIN, SERVICE_REFRESH, SERVICES_REGISTERED
from .coordinator import BlueConnectCoordinator

PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.BINARY_SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up BlueConnect Pool from a config entry."""
    _async_register_services(hass)

    coordinator = BlueConnectCoordinator(hass, entry)
    await coordinator.async_load_cached_data()
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(async_update_options))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id)
    return unload_ok


async def async_update_options(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload the integration when options change."""
    await hass.config_entries.async_reload(entry.entry_id)


def _async_register_services(hass: HomeAssistant) -> None:
    """Register BlueConnect Pool services."""
    if hass.data.get(f"{DOMAIN}_{SERVICES_REGISTERED}"):
        return

    async def async_refresh(call: ServiceCall) -> None:
        """Force an immediate refresh for one or more BlueConnect entries."""
        coordinators = _coordinators_for_call(hass, call)
        if not coordinators:
            raise HomeAssistantError("No BlueConnect Pool entries matched the refresh request")

        await asyncio.gather(*(coordinator.async_request_refresh() for coordinator in coordinators))

    hass.services.async_register(
        DOMAIN,
        SERVICE_REFRESH,
        async_refresh,
        schema=vol.Schema({vol.Optional(ATTR_DEVICE_ID): vol.Any(str, [str])}),
    )
    hass.data[f"{DOMAIN}_{SERVICES_REGISTERED}"] = True


def _coordinators_for_call(hass: HomeAssistant, call: ServiceCall) -> list[BlueConnectCoordinator]:
    """Return coordinators targeted by a service call."""
    coordinators_by_entry = hass.data.get(DOMAIN, {})
    device_ids = call.data.get(ATTR_DEVICE_ID)
    if not device_ids:
        return list(coordinators_by_entry.values())

    if isinstance(device_ids, str):
        device_ids = [device_ids]

    device_registry = dr.async_get(hass)
    entry_ids: set[str] = set()
    for device_id in device_ids:
        device = device_registry.async_get(device_id)
        if device is None:
            raise HomeAssistantError(f"Unknown device_id: {device_id}")
        entry_ids.update(device.config_entries)

    return [coordinator for entry_id, coordinator in coordinators_by_entry.items() if entry_id in entry_ids]


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove cached readings when the user deletes the integration entry."""
    from homeassistant.helpers.storage import Store

    await Store(hass, 1, f"{DOMAIN}.{entry.entry_id}").async_remove()
