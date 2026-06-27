"""Coordinator for BlueConnect Pool data."""

from __future__ import annotations

import logging
from dataclasses import dataclass, replace
from datetime import UTC, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, CONF_SCAN_INTERVAL
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import BlueConnectApiClient, BlueConnectApiError, redact_payload
from .const import (
    CONF_BLUE_ID,
    CONF_POOL_ID,
    CONF_VALID_WINDOWS,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_VALID_WINDOWS,
    DOMAIN,
    MEASUREMENT_NAMES,
)

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Measurement:
    """A normalized BlueConnect measurement."""

    name: str
    value: float
    timestamp: datetime | None
    expired: bool | None
    trend: str | None
    ok_min: float | None
    ok_max: float | None
    warning_low: float | None
    warning_high: float | None
    gauge_min: float | None
    gauge_max: float | None
    issuer: str | None
    zone: str
    measurement_age_hours: float | None


@dataclass(frozen=True, slots=True)
class PoolData:
    """Normalized pool data returned by the coordinator."""

    status: str | None
    serial: str | None
    pool_id: str | None
    last_blue_measure_timestamp: datetime | None
    measurements: dict[str, Measurement]
    accepted: bool
    last_poll_timestamp: datetime
    last_successful_poll_timestamp: datetime | None
    last_poll_status: str
    rejection_reason: str | None = None
    last_rejected_measure_timestamp: datetime | None = None


class BlueConnectCoordinator(DataUpdateCoordinator[PoolData]):
    """Fetch and normalize BlueConnect data."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the coordinator."""
        self.config_entry = entry
        scan_interval_minutes = entry.options.get(
            CONF_SCAN_INTERVAL,
            entry.data.get(CONF_SCAN_INTERVAL, int(DEFAULT_SCAN_INTERVAL.total_seconds() / 60)),
        )
        windows_value = entry.options.get(CONF_VALID_WINDOWS, entry.data.get(CONF_VALID_WINDOWS, DEFAULT_VALID_WINDOWS))

        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(minutes=scan_interval_minutes),
        )

        self._valid_windows = parse_windows(windows_value)
        self._client = BlueConnectApiClient(
            async_get_clientsession(hass),
            entry.data[CONF_EMAIL],
            entry.data[CONF_PASSWORD],
            entry.data[CONF_POOL_ID],
            entry.data[CONF_BLUE_ID],
        )
        self._last_accepted: PoolData | None = None

    async def _async_update_data(self) -> PoolData:
        """Fetch data from BlueConnect."""
        poll_timestamp = datetime.now(UTC)
        try:
            payload = await self._client.async_last_measurements()
        except BlueConnectApiError as err:
            if self._last_accepted is not None:
                return replace(
                    self._last_accepted,
                    last_poll_timestamp=poll_timestamp,
                    last_poll_status="failed",
                    rejection_reason=str(err),
                )
            raise UpdateFailed(str(err)) from err

        data = parse_pool_data(payload, poll_timestamp)
        if data.status != "OK":
            _LOGGER.debug("Unexpected BlueConnect payload: %s", redact_payload(payload))
            if self._last_accepted is not None:
                return replace(
                    self._last_accepted,
                    last_poll_timestamp=poll_timestamp,
                    last_poll_status="failed",
                    rejection_reason=f"unexpected_status:{data.status}",
                )
            raise UpdateFailed(f"BlueConnect status is {data.status!r}")

        if not self._is_measurement_window_valid(data):
            rejected = data.last_blue_measure_timestamp
            reason = "outside_valid_window"
            if self._last_accepted is not None:
                return replace(
                    self._last_accepted,
                    last_poll_timestamp=poll_timestamp,
                    last_successful_poll_timestamp=poll_timestamp,
                    last_poll_status=reason,
                    rejection_reason=reason,
                    last_rejected_measure_timestamp=rejected,
                )
            return replace(
                data,
                accepted=False,
                last_poll_status=reason,
                rejection_reason=reason,
                last_rejected_measure_timestamp=rejected,
            )

        self._last_accepted = data
        return data

    def _is_measurement_window_valid(self, data: PoolData) -> bool:
        """Return true when the measurement timestamp is inside a configured window."""
        if not self._valid_windows:
            return True
        timestamp = data.last_blue_measure_timestamp
        if timestamp is None:
            return False

        tz_name = self.hass.config.time_zone
        local_timestamp = timestamp.astimezone(ZoneInfo(tz_name)) if tz_name else timestamp.astimezone()
        measurement_time = local_timestamp.time().replace(second=0, microsecond=0)
        return is_time_in_windows(measurement_time, self._valid_windows)


def parse_pool_data(payload: dict[str, Any], poll_timestamp: datetime) -> PoolData:
    """Normalize the raw BlueConnect payload."""
    measurements: dict[str, Measurement] = {}
    for item in payload.get("data") or []:
        name = item.get("name")
        if name not in MEASUREMENT_NAMES:
            continue
        value = item.get("value")
        if not isinstance(value, int | float):
            continue
        timestamp = parse_timestamp(item.get("timestamp"))
        measurements[name] = Measurement(
            name=name,
            value=float(value),
            timestamp=timestamp,
            expired=item.get("expired") if isinstance(item.get("expired"), bool) else None,
            trend=item.get("trend") if isinstance(item.get("trend"), str) else None,
            ok_min=_optional_float(item.get("ok_min")),
            ok_max=_optional_float(item.get("ok_max")),
            warning_low=_optional_float(item.get("warning_low")),
            warning_high=_optional_float(item.get("warning_high")),
            gauge_min=_optional_float(item.get("gauge_min")),
            gauge_max=_optional_float(item.get("gauge_max")),
            issuer=item.get("issuer") if isinstance(item.get("issuer"), str) else None,
            zone=zone_for_value(value, item),
            measurement_age_hours=measurement_age_hours(timestamp, poll_timestamp),
        )

    return PoolData(
        status=payload.get("status") if isinstance(payload.get("status"), str) else None,
        serial=payload.get("blue_device_serial") if isinstance(payload.get("blue_device_serial"), str) else None,
        pool_id=payload.get("swimming_pool_id") if isinstance(payload.get("swimming_pool_id"), str) else None,
        last_blue_measure_timestamp=parse_timestamp(payload.get("last_blue_measure_timestamp")),
        measurements=measurements,
        accepted=True,
        last_poll_timestamp=poll_timestamp,
        last_successful_poll_timestamp=poll_timestamp,
        last_poll_status="ok",
    )


def parse_timestamp(value: Any) -> datetime | None:
    """Parse an API timestamp."""
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)
    except ValueError:
        return None


def zone_for_value(value: float, item: dict[str, Any]) -> str:
    """Classify a measurement as ok, warning, or critical."""
    ok_min = _optional_float(item.get("ok_min"))
    ok_max = _optional_float(item.get("ok_max"))
    warning_low = _optional_float(item.get("warning_low"))
    warning_high = _optional_float(item.get("warning_high"))

    if ok_min is not None and ok_max is not None and ok_min <= value <= ok_max:
        return "ok"
    if warning_low is not None and warning_high is not None and warning_low <= value <= warning_high:
        return "warning"
    return "critical"


def measurement_age_hours(timestamp: datetime | None, reference: datetime) -> float | None:
    """Return measurement age in hours at poll time."""
    if timestamp is None:
        return None
    age = reference - timestamp
    return round(age.total_seconds() / 3600, 2)


def parse_windows(value: str | list[dict[str, str]] | None) -> list[tuple[time, time]]:
    """Parse configured valid windows."""
    if value is None:
        return []
    if isinstance(value, list):
        return [(_parse_time(item["start"]), _parse_time(item["end"])) for item in value]

    windows: list[tuple[time, time]] = []
    for chunk in value.split(","):
        stripped = chunk.strip()
        if not stripped:
            continue
        start, separator, end = stripped.partition("-")
        if separator != "-":
            raise ValueError(f"Invalid time window: {stripped}")
        windows.append((_parse_time(start.strip()), _parse_time(end.strip())))
    return windows


def is_time_in_windows(value: time, windows: list[tuple[time, time]]) -> bool:
    """Return true when a local time falls inside one configured window."""
    for start, end in windows:
        if start == end:
            return True
        if start < end and start <= value < end:
            return True
        if start > end and (value >= start or value < end):
            return True
    return False


def _parse_time(value: str) -> time:
    """Parse HH:MM as a time value."""
    parsed = datetime.strptime(value, "%H:%M")
    return time(hour=parsed.hour, minute=parsed.minute)


def _optional_float(value: Any) -> float | None:
    """Return a float for numeric values."""
    if isinstance(value, int | float):
        return float(value)
    return None
