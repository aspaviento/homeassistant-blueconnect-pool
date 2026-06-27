"""Binary sensors for the BlueConnect Pool integration."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.binary_sensor import BinarySensorEntity, BinarySensorEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    CONF_BLUE_ID,
    DOMAIN,
    MEASUREMENT_ORP,
    MEASUREMENT_PH,
    MEASUREMENT_TEMPERATURE,
)
from .coordinator import BlueConnectCoordinator, Measurement


@dataclass(frozen=True, kw_only=True)
class BlueConnectBinarySensorDescription(BinarySensorEntityDescription):
    """Description for a BlueConnect binary sensor."""

    measurement_name: str


BINARY_SENSORS: tuple[BlueConnectBinarySensorDescription, ...] = (
    BlueConnectBinarySensorDescription(
        key=f"{MEASUREMENT_TEMPERATURE}_expired",
        name="Temperature expired",
        measurement_name=MEASUREMENT_TEMPERATURE,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    BlueConnectBinarySensorDescription(
        key=f"{MEASUREMENT_PH}_expired",
        name="pH expired",
        measurement_name=MEASUREMENT_PH,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    BlueConnectBinarySensorDescription(
        key=f"{MEASUREMENT_ORP}_expired",
        name="ORP expired",
        measurement_name=MEASUREMENT_ORP,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up BlueConnect binary sensors from a config entry."""
    coordinator: BlueConnectCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(BlueConnectExpiredSensor(coordinator, entry, description) for description in BINARY_SENSORS)


class BlueConnectExpiredSensor(CoordinatorEntity[BlueConnectCoordinator], BinarySensorEntity):
    """A BlueConnect expired-state binary sensor."""

    entity_description: BlueConnectBinarySensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: BlueConnectCoordinator,
        entry: ConfigEntry,
        description: BlueConnectBinarySensorDescription,
    ) -> None:
        """Initialize the binary sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        blue_id = entry.data[CONF_BLUE_ID]
        self._attr_unique_id = f"{blue_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, blue_id)},
            manufacturer="Blue Riiot",
            model="BlueConnect",
            name=f"BlueConnect {blue_id}",
        )

    @property
    def available(self) -> bool:
        """Return whether this binary sensor has data."""
        return super().available and self._measurement is not None

    @property
    def is_on(self) -> bool | None:
        """Return true when BlueConnect marks the measurement as expired."""
        measurement = self._measurement
        if measurement is None:
            return None
        return measurement.expired

    @property
    def _measurement(self) -> Measurement | None:
        """Return this sensor's current measurement."""
        data = self.coordinator.data
        if data is None:
            return None
        return data.measurements.get(self.entity_description.measurement_name)
