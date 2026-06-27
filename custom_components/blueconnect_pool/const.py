"""Constants for the BlueConnect Pool integration."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "blueconnect_pool"
SERVICE_REFRESH = "refresh"
SERVICES_REGISTERED = "services_registered"

CONF_BLUE_ID = "blue_id"
CONF_POOL_ID = "pool_id"
CONF_VALID_WINDOWS = "valid_windows"

DEFAULT_SCAN_INTERVAL_MINUTES = 60
DEFAULT_SCAN_INTERVAL = timedelta(minutes=DEFAULT_SCAN_INTERVAL_MINUTES)
DEFAULT_VALID_WINDOWS = "10:00-11:00,13:00-15:00,17:00-18:00"

API_BASE_URL = "https://api.riiotlabs.com/prod"
AWS_REGION = "eu-west-1"
AWS_SERVICE = "execute-api"

MEASUREMENT_TEMPERATURE = "temperature"
MEASUREMENT_PH = "ph"
MEASUREMENT_ORP = "orp"

MEASUREMENT_NAMES = {
    MEASUREMENT_TEMPERATURE: "Temperature",
    MEASUREMENT_PH: "pH",
    MEASUREMENT_ORP: "ORP",
}
