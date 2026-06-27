"""Sensors for the BlueConnect Pool integration."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfElectricPotential, UnitOfTemperature, UnitOfTime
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
class BlueConnectSensorDescription(SensorEntityDescription):
    """Description for a BlueConnect sensor."""

    measurement_name: str


@dataclass(frozen=True, kw_only=True)
class BlueConnectDiagnosticSensorDescription(SensorEntityDescription):
    """Description for a BlueConnect diagnostic sensor."""

    diagnostic_type: str
    measurement_name: str | None = None


SENSORS: tuple[BlueConnectSensorDescription, ...] = (
    BlueConnectSensorDescription(
        key=MEASUREMENT_TEMPERATURE,
        translation_key=MEASUREMENT_TEMPERATURE,
        measurement_name=MEASUREMENT_TEMPERATURE,
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
    ),
    BlueConnectSensorDescription(
        key=MEASUREMENT_PH,
        translation_key=MEASUREMENT_PH,
        measurement_name=MEASUREMENT_PH,
        device_class=SensorDeviceClass.PH,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
    ),
    BlueConnectSensorDescription(
        key=MEASUREMENT_ORP,
        translation_key=MEASUREMENT_ORP,
        measurement_name=MEASUREMENT_ORP,
        device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.MILLIVOLT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
    ),
)

DIAGNOSTIC_SENSORS: tuple[BlueConnectDiagnosticSensorDescription, ...] = (
    BlueConnectDiagnosticSensorDescription(
        key=f"{MEASUREMENT_TEMPERATURE}_timestamp",
        name="Temperature timestamp",
        diagnostic_type="measurement_timestamp",
        measurement_name=MEASUREMENT_TEMPERATURE,
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    BlueConnectDiagnosticSensorDescription(
        key=f"{MEASUREMENT_TEMPERATURE}_zone",
        name="Temperature zone",
        diagnostic_type="measurement_zone",
        measurement_name=MEASUREMENT_TEMPERATURE,
        device_class=SensorDeviceClass.ENUM,
        options=["ok", "warning", "critical"],
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    BlueConnectDiagnosticSensorDescription(
        key=f"{MEASUREMENT_TEMPERATURE}_source",
        name="Temperature source",
        diagnostic_type="measurement_source",
        measurement_name=MEASUREMENT_TEMPERATURE,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    BlueConnectDiagnosticSensorDescription(
        key=f"{MEASUREMENT_TEMPERATURE}_age",
        name="Temperature age",
        diagnostic_type="measurement_age",
        measurement_name=MEASUREMENT_TEMPERATURE,
        native_unit_of_measurement=UnitOfTime.HOURS,
        suggested_display_precision=1,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    BlueConnectDiagnosticSensorDescription(
        key=f"{MEASUREMENT_PH}_timestamp",
        name="pH timestamp",
        diagnostic_type="measurement_timestamp",
        measurement_name=MEASUREMENT_PH,
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    BlueConnectDiagnosticSensorDescription(
        key=f"{MEASUREMENT_PH}_zone",
        name="pH zone",
        diagnostic_type="measurement_zone",
        measurement_name=MEASUREMENT_PH,
        device_class=SensorDeviceClass.ENUM,
        options=["ok", "warning", "critical"],
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    BlueConnectDiagnosticSensorDescription(
        key=f"{MEASUREMENT_PH}_source",
        name="pH source",
        diagnostic_type="measurement_source",
        measurement_name=MEASUREMENT_PH,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    BlueConnectDiagnosticSensorDescription(
        key=f"{MEASUREMENT_PH}_age",
        name="pH age",
        diagnostic_type="measurement_age",
        measurement_name=MEASUREMENT_PH,
        native_unit_of_measurement=UnitOfTime.HOURS,
        suggested_display_precision=1,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    BlueConnectDiagnosticSensorDescription(
        key=f"{MEASUREMENT_ORP}_timestamp",
        name="ORP timestamp",
        diagnostic_type="measurement_timestamp",
        measurement_name=MEASUREMENT_ORP,
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    BlueConnectDiagnosticSensorDescription(
        key=f"{MEASUREMENT_ORP}_zone",
        name="ORP zone",
        diagnostic_type="measurement_zone",
        measurement_name=MEASUREMENT_ORP,
        device_class=SensorDeviceClass.ENUM,
        options=["ok", "warning", "critical"],
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    BlueConnectDiagnosticSensorDescription(
        key=f"{MEASUREMENT_ORP}_source",
        name="ORP source",
        diagnostic_type="measurement_source",
        measurement_name=MEASUREMENT_ORP,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    BlueConnectDiagnosticSensorDescription(
        key=f"{MEASUREMENT_ORP}_age",
        name="ORP age",
        diagnostic_type="measurement_age",
        measurement_name=MEASUREMENT_ORP,
        native_unit_of_measurement=UnitOfTime.HOURS,
        suggested_display_precision=1,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    BlueConnectDiagnosticSensorDescription(
        key="last_poll_timestamp",
        name="Last poll timestamp",
        diagnostic_type="last_poll_timestamp",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    BlueConnectDiagnosticSensorDescription(
        key="last_successful_poll_timestamp",
        name="Last successful poll timestamp",
        diagnostic_type="last_successful_poll_timestamp",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    BlueConnectDiagnosticSensorDescription(
        key="last_poll_status",
        name="Last poll status",
        diagnostic_type="last_poll_status",
        device_class=SensorDeviceClass.ENUM,
        options=["ok", "outside_valid_window", "failed"],
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up BlueConnect sensors from a config entry."""
    coordinator: BlueConnectCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [BlueConnectSensor(coordinator, entry, description) for description in SENSORS]
        + [BlueConnectDiagnosticSensor(coordinator, entry, description) for description in DIAGNOSTIC_SENSORS]
    )


class BlueConnectSensor(CoordinatorEntity[BlueConnectCoordinator], SensorEntity):
    """A BlueConnect measurement sensor."""

    entity_description: BlueConnectSensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: BlueConnectCoordinator,
        entry: ConfigEntry,
        description: BlueConnectSensorDescription,
    ) -> None:
        """Initialize the sensor."""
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
        """Return whether the sensor has an accepted measurement."""
        data = self.coordinator.data
        return (
            super().available
            and data is not None
            and data.accepted
            and self.entity_description.measurement_name in data.measurements
        )

    @property
    def native_value(self) -> float | None:
        """Return the sensor state."""
        measurement = self._measurement
        if measurement is None:
            return None
        return measurement.value

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return BlueConnect metadata for dashboards and automations."""
        measurement = self._measurement
        data = self.coordinator.data
        attributes: dict[str, Any] = {}
        if data is not None:
            attributes["blue_device_serial"] = data.serial
            attributes["swimming_pool_id"] = data.pool_id
            attributes["last_blue_measure_timestamp"] = _isoformat(data.last_blue_measure_timestamp)
            attributes["accepted"] = data.accepted
            attributes["last_poll_timestamp"] = _isoformat(data.last_poll_timestamp)
            attributes["last_successful_poll_timestamp"] = _isoformat(data.last_successful_poll_timestamp)
            attributes["last_poll_status"] = data.last_poll_status
            attributes["rejection_reason"] = data.rejection_reason
            attributes["last_rejected_measure_timestamp"] = _isoformat(data.last_rejected_measure_timestamp)
        if measurement is not None:
            attributes.update(
                {
                    "timestamp": _isoformat(measurement.timestamp),
                    "measurement_age_hours": measurement.measurement_age_hours,
                    "expired": measurement.expired,
                    "trend": measurement.trend,
                    "ok_min": measurement.ok_min,
                    "ok_max": measurement.ok_max,
                    "warning_low": measurement.warning_low,
                    "warning_high": measurement.warning_high,
                    "gauge_min": measurement.gauge_min,
                    "gauge_max": measurement.gauge_max,
                    "issuer": measurement.issuer,
                    "zone": measurement.zone,
                }
            )
        return attributes

    @property
    def _measurement(self) -> Measurement | None:
        """Return this sensor's current measurement."""
        data = self.coordinator.data
        if data is None:
            return None
        return data.measurements.get(self.entity_description.measurement_name)


class BlueConnectDiagnosticSensor(CoordinatorEntity[BlueConnectCoordinator], SensorEntity):
    """A BlueConnect diagnostic sensor."""

    entity_description: BlueConnectDiagnosticSensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: BlueConnectCoordinator,
        entry: ConfigEntry,
        description: BlueConnectDiagnosticSensorDescription,
    ) -> None:
        """Initialize the diagnostic sensor."""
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
        """Return whether this diagnostic sensor has data."""
        return super().available and self.native_value is not None

    @property
    def native_value(self) -> str | float | datetime | None:
        """Return the diagnostic state."""
        data = self.coordinator.data
        if data is None:
            return None

        diagnostic_type = self.entity_description.diagnostic_type
        if diagnostic_type == "last_poll_timestamp":
            return data.last_poll_timestamp
        if diagnostic_type == "last_successful_poll_timestamp":
            return data.last_successful_poll_timestamp
        if diagnostic_type == "last_poll_status":
            return data.last_poll_status

        measurement = self._measurement
        if measurement is None:
            return None
        if diagnostic_type == "measurement_timestamp":
            return measurement.timestamp
        if diagnostic_type == "measurement_zone":
            return measurement.zone
        if diagnostic_type == "measurement_source":
            return measurement.issuer
        if diagnostic_type == "measurement_age":
            return measurement.measurement_age_hours
        return None

    @property
    def _measurement(self) -> Measurement | None:
        """Return this sensor's current measurement."""
        data = self.coordinator.data
        if data is None or self.entity_description.measurement_name is None:
            return None
        return data.measurements.get(self.entity_description.measurement_name)


def _isoformat(value: Any) -> str | None:
    """Return ISO format for datetimes."""
    if value is None:
        return None
    return value.isoformat()
