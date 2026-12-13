"""Coordinator for BlueConnect Pool data."""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, replace
from datetime import UTC, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, CONF_SCAN_INTERVAL
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import BlueConnectApiClient, BlueConnectApiError, BlueConnectAuthError, redact_payload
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
            config_entry=entry,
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
        self._last_successful_poll: datetime | None = None
        self._cache_dirty = False
        self._store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")

    async def async_load_cached_data(self) -> None:
        """Restore accepted measurements, rechecking the current windows."""
        try:
            cached = await self._store.async_load()
            if not isinstance(cached, dict):
                return
            data = parse_pool_data(cached, datetime.now(UTC))
            measurements = {
                name: replace(item, expired=True if item.expired is True else None)
                for name, item in data.measurements.items()
                if self._timestamp_in_window(item.timestamp)
            }
            if measurements:
                self._last_accepted = replace(
                    data,
                    measurements=measurements,
                    last_blue_measure_timestamp=max(item.timestamp for item in measurements.values()),
                    last_successful_poll_timestamp=None,
                )
        except (OSError, ValueError, TypeError):
            _LOGGER.warning("Could not restore BlueConnect reading cache")

    async def async_restore_data(self) -> None:
        """Restore the cache and recover missing readings from earlier releases."""
        await self.async_load_cached_data()
        existing = self._last_accepted.measurements if self._last_accepted else {}
        missing = set(MEASUREMENT_NAMES) - existing.keys()
        if not missing:
            return

        from .restore import async_read_history, readings_from_history

        now = datetime.now(UTC)
        history = await async_read_history(self.hass, self.config_entry, missing, now)
        recovered = readings_from_history(history, now, self._timestamp_in_window)
        if not recovered:
            return
        measurements = {
            **existing,
            **{
                name: replace(item, expired=True if item.expired is True else None)
                for name, item in recovered.items()
                if name in missing
            },
        }
        if self._last_accepted is None:
            self._last_accepted = parse_pool_data({"status": "OK"}, now)
        self._last_accepted = replace(
            self._last_accepted,
            measurements=measurements,
            last_blue_measure_timestamp=max(item.timestamp for item in measurements.values()),
            last_successful_poll_timestamp=None,
        )
        await self._async_save_readings(self._last_accepted)

    async def _async_save_readings(self, data: PoolData) -> None:
        """Persist readings only; credentials and account identifiers are excluded."""
        payload = {
            "status": "OK",
            "last_blue_measure_timestamp": data.last_blue_measure_timestamp.isoformat(),
            "data": [
                {
                    "name": item.name,
                    "value": item.value,
                    "timestamp": item.timestamp.isoformat(),
                    "expired": item.expired,
                    "trend": item.trend,
                    "issuer": item.issuer,
                    **{
                        key: getattr(item, key)
                        for key in (
                            "ok_min",
                            "ok_max",
                            "warning_low",
                            "warning_high",
                            "gauge_min",
                            "gauge_max",
                        )
                    },
                }
                for item in data.measurements.values()
            ],
        }
        try:
            await self._store.async_save(payload)
        except OSError:
            self._cache_dirty = True
            _LOGGER.warning("Could not save BlueConnect reading cache")
        else:
            self._cache_dirty = False

    def _retained(self, now: datetime) -> dict[str, Measurement]:
        """Age retained readings without inventing the cloud expiration policy."""
        if self._last_accepted is None:
            return {}
        return {
            name: replace(
                item,
                measurement_age_hours=measurement_age_hours(item.timestamp, now),
                expired=True if item.expired is True else None,
            )
            for name, item in self._last_accepted.measurements.items()
        }

    async def _async_update_data(self) -> PoolData:
        """Fetch, validate and merge measurements independently by timestamp."""
        now = datetime.now(UTC)
        try:
            payload = await self._client.async_last_measurements()
            if not isinstance(payload, dict) or payload.get("status") != "OK":
                if isinstance(payload, dict):
                    _LOGGER.debug("Unexpected BlueConnect payload structure: %s", redact_payload(payload))
                raise BlueConnectApiError("Unexpected BlueConnect response")
            data = parse_pool_data(payload, now)
            if not data.measurements:
                raise BlueConnectApiError("BlueConnect response contains no usable measurements")
        except BlueConnectAuthError as err:
            raise ConfigEntryAuthFailed("BlueConnect credentials rejected") from err
        except BlueConnectApiError as err:
            if self._last_accepted is None:
                raise UpdateFailed(str(err)) from err
            return replace(
                self._last_accepted,
                measurements=self._retained(now),
                last_poll_timestamp=now,
                last_successful_poll_timestamp=self._last_successful_poll,
                last_poll_status="failed",
                rejection_reason=str(err),
            )

        self._last_successful_poll = now
        measurements = self._retained(now)
        rejected: list[datetime] = []
        accepted_any = False
        for name, item in data.measurements.items():
            if not self._timestamp_in_window(item.timestamp):
                if item.timestamp is not None:
                    rejected.append(item.timestamp)
                continue
            accepted_any = True
            previous = measurements.get(name)
            if previous is not None and item.timestamp < previous.timestamp:
                continue
            measurements[name] = item

        reason = None if accepted_any else "outside_valid_window"
        if not measurements:
            return replace(
                data,
                accepted=False,
                measurements={},
                last_poll_status="outside_valid_window",
                rejection_reason="outside_valid_window",
                last_rejected_measure_timestamp=max(rejected, default=data.last_blue_measure_timestamp),
            )

        result = replace(
            data,
            measurements=measurements,
            accepted=True,
            last_blue_measure_timestamp=max(item.timestamp for item in measurements.values()),
            last_poll_status="ok" if accepted_any else "outside_valid_window",
            rejection_reason=reason,
            last_rejected_measure_timestamp=max(rejected, default=None),
        )
        previous = self._last_accepted
        self._last_accepted = result
        changed = previous is None or {
            name: replace(item, measurement_age_hours=None) for name, item in previous.measurements.items()
        } != {name: replace(item, measurement_age_hours=None) for name, item in measurements.items()}
        if (accepted_any and changed) or self._cache_dirty:
            await self._async_save_readings(result)
        return result

    def _timestamp_in_window(self, timestamp: datetime | None) -> bool:
        """Validate each reading in the Home Assistant time zone."""
        if timestamp is None:
            return False
        if not self._valid_windows:
            return True
        local = timestamp.astimezone(ZoneInfo(self.hass.config.time_zone))
        return is_time_in_windows(local.time().replace(tzinfo=None), self._valid_windows)


def parse_pool_data(payload: dict[str, Any], poll_timestamp: datetime) -> PoolData:
    """Normalize the raw BlueConnect payload."""
    measurements: dict[str, Measurement] = {}
    items = payload.get("data")
    if not isinstance(items, list):
        items = []
    for item in items:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        if not isinstance(name, str) or name not in MEASUREMENT_NAMES:
            continue
        value = item.get("value")
        if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
            continue
        timestamp = parse_timestamp(item.get("timestamp"))
        if timestamp is None:
            continue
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
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.astimezone(UTC) if parsed.tzinfo is not None else None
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
    if not isinstance(value, bool) and isinstance(value, int | float) and math.isfinite(value):
        return float(value)
    return None
