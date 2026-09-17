"""Async Blue Riiot / BlueConnect API client."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qsl, quote, urlencode, urlparse

from aiohttp import ClientError, ClientResponseError, ClientSession

from .const import API_BASE_URL, AWS_REGION, AWS_SERVICE

_LOGGER = logging.getLogger(__name__)

BASE_HEADERS = {
    "User-Agent": "BlueConnect/3.2.1",
    "Accept-Language": "en-DK;q=1.0, da-DK;q=0.9",
    "Accept": "*/*",
}


class BlueConnectApiError(Exception):
    """Raised when the BlueConnect API cannot be read."""


@dataclass(slots=True)
class AwsCredentials:
    """Temporary AWS credentials returned by the Blue Riiot API."""

    access_key_id: str
    secret_access_key: str
    session_token: str
    expiration: datetime


@dataclass(frozen=True, slots=True)
class PoolBlueDevicePair:
    """A discovered swimming pool paired with one of its Blue devices."""

    pool_id: str
    pool_name: str
    blue_id: str
    blue_label: str


class BlueConnectApiClient:
    """Client for the cloud API used by the Blue Riiot app."""

    def __init__(
        self,
        session: ClientSession,
        email: str,
        password: str,
        pool_id: str | None = None,
        blue_id: str | None = None,
    ) -> None:
        """Initialize the API client."""
        self._session = session
        self._email = email
        self._password = password
        self._pool_id = pool_id
        self._blue_id = blue_id
        self._credentials: AwsCredentials | None = None

    async def async_last_measurements(self) -> dict[str, Any]:
        """Fetch the latest pool measurements."""
        if not self._pool_id or not self._blue_id:
            raise BlueConnectApiError("BlueConnect pool_id and blue_id are not configured")
        await self._async_ensure_credentials()
        path = (
            f"/swimming_pool/{quote(self._pool_id, safe='')}/"
            f"blue/{quote(self._blue_id, safe='')}/lastMeasurements"
        )
        return await self._async_signed_get(path, {"mode": "blue_and_strip"})

    async def async_discover_pool_blue_pairs(self) -> list[PoolBlueDevicePair]:
        """Discover the swimming pools and Blue devices available to the account."""
        await self._async_ensure_credentials()
        pools_payload = await self._async_signed_get("/swimming_pool/")
        pools = parse_swimming_pools_payload(pools_payload)

        devices_by_pool: dict[str, list[dict[str, str]]] = {}
        for pool in pools:
            path = f"/swimming_pool/{quote(pool['pool_id'], safe='')}/blue/"
            devices_payload = await self._async_signed_get(path)
            devices_by_pool[pool["pool_id"]] = parse_blue_devices_payload(devices_payload)

        return build_pool_blue_pairs(pools, devices_by_pool)

    async def _async_ensure_credentials(self) -> None:
        """Log in when credentials are missing or nearly expired."""
        if self._credentials is None or self._credentials.expiration <= datetime.now(UTC) + timedelta(minutes=5):
            self._credentials = await self._async_login()

    async def _async_login(self) -> AwsCredentials:
        """Authenticate with the Blue Riiot API."""
        url = f"{API_BASE_URL}/user/login"
        payload = {"email": self._email, "password": self._password}

        try:
            async with self._session.post(url, json=payload, headers=BASE_HEADERS, timeout=30) as response:
                response.raise_for_status()
                data = await response.json()
        except (ClientError, TimeoutError, ClientResponseError) as err:
            raise BlueConnectApiError(f"BlueConnect login failed: {err}") from err

        try:
            credentials = data["credentials"]
            expiration = _parse_expiration(credentials["expiration"])
            return AwsCredentials(
                access_key_id=credentials["access_key"],
                secret_access_key=credentials["secret_key"],
                session_token=credentials["session_token"],
                expiration=expiration,
            )
        except (KeyError, TypeError, ValueError) as err:
            keys = sorted(data) if isinstance(data, dict) else type(data).__name__
            _LOGGER.debug("Unexpected BlueConnect login response shape: %s", keys)
            raise BlueConnectApiError("BlueConnect login response did not include AWS credentials") from err

    async def _async_signed_get(self, path: str, query: dict[str, str] | None = None) -> dict[str, Any]:
        """Run a SigV4-signed GET request."""
        credentials = self._credentials
        if credentials is None:
            raise BlueConnectApiError("BlueConnect credentials are not available")

        query_string = urlencode(query or {}, quote_via=quote, safe="-_.~")
        url = f"{API_BASE_URL}{path}"
        if query_string:
            url = f"{url}?{query_string}"
        headers = _signed_headers("GET", url, credentials)

        try:
            async with self._session.get(url, headers=headers, timeout=30) as response:
                response.raise_for_status()
                return await response.json()
        except (ClientError, TimeoutError, ClientResponseError) as err:
            raise BlueConnectApiError(f"BlueConnect request failed: {err}") from err


def _parse_expiration(value: Any) -> datetime:
    """Parse the API credential expiration value."""
    if isinstance(value, int | float):
        return datetime.fromtimestamp(float(value) / 1000, tz=UTC)
    if isinstance(value, str):
        normalized = value.replace("Z", "+00:00")
        return datetime.fromisoformat(normalized).astimezone(UTC)
    raise ValueError("Unsupported expiration value")


def _signed_headers(method: str, url: str, credentials: AwsCredentials) -> dict[str, str]:
    """Build AWS SigV4 headers for API Gateway."""
    parsed = urlparse(url)
    now = datetime.now(UTC)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = now.strftime("%Y%m%d")

    canonical_uri = quote(parsed.path or "/", safe="/-_.~")
    query_params = parse_qsl(parsed.query, keep_blank_values=True)
    canonical_query = urlencode(sorted(query_params), quote_via=quote, safe="-_.~")
    payload_hash = hashlib.sha256(b"").hexdigest()

    headers_to_sign = {
        "host": parsed.netloc,
        "x-amz-date": amz_date,
        "x-amz-security-token": credentials.session_token,
    }
    signed_headers = ";".join(sorted(headers_to_sign))
    canonical_headers = "".join(f"{key}:{headers_to_sign[key]}\n" for key in sorted(headers_to_sign))
    canonical_request = "\n".join(
        [
            method,
            canonical_uri,
            canonical_query,
            canonical_headers,
            signed_headers,
            payload_hash,
        ]
    )

    credential_scope = f"{date_stamp}/{AWS_REGION}/{AWS_SERVICE}/aws4_request"
    string_to_sign = "\n".join(
        [
            "AWS4-HMAC-SHA256",
            amz_date,
            credential_scope,
            hashlib.sha256(canonical_request.encode()).hexdigest(),
        ]
    )
    signing_key = _signature_key(credentials.secret_access_key, date_stamp)
    signature = hmac.new(signing_key, string_to_sign.encode(), hashlib.sha256).hexdigest()

    authorization = (
        "AWS4-HMAC-SHA256 "
        f"Credential={credentials.access_key_id}/{credential_scope}, "
        f"SignedHeaders={signed_headers}, "
        f"Signature={signature}"
    )
    return {
        "Authorization": authorization,
        "X-Amz-Date": amz_date,
        "X-Amz-Security-Token": credentials.session_token,
        **BASE_HEADERS,
        "Content-Type": "application/json",
    }


def _signature_key(secret_key: str, date_stamp: str) -> bytes:
    """Return the AWS SigV4 signing key."""
    date_key = hmac.new(f"AWS4{secret_key}".encode(), date_stamp.encode(), hashlib.sha256).digest()
    region_key = hmac.new(date_key, AWS_REGION.encode(), hashlib.sha256).digest()
    service_key = hmac.new(region_key, AWS_SERVICE.encode(), hashlib.sha256).digest()
    return hmac.new(service_key, b"aws4_request", hashlib.sha256).digest()


def redact_payload(payload: dict[str, Any]) -> str:
    """Return a compact payload dump safe enough for debug logs."""
    return json.dumps(payload, sort_keys=True, default=str)


def parse_swimming_pools_payload(payload: dict[str, Any]) -> list[dict[str, str]]:
    """Return the pools (id and display name) from a `/swimming_pool/` response."""
    pools: list[dict[str, str]] = []
    for item in payload.get("data") or []:
        if not isinstance(item, dict):
            continue
        pool_id = item.get("swimming_pool_id")
        if not isinstance(pool_id, str) or not pool_id:
            continue
        name = item.get("name")
        pools.append({"pool_id": pool_id, "name": name if isinstance(name, str) and name else pool_id})
    return pools


def parse_blue_devices_payload(payload: dict[str, Any]) -> list[dict[str, str]]:
    """Return the Blue devices (id and display label) from a `/blue/` response."""
    devices: list[dict[str, str]] = []
    for item in payload.get("data") or []:
        if not isinstance(item, dict):
            continue
        blue_id = item.get("blue_device_serial")
        if not isinstance(blue_id, str) or not blue_id:
            continue
        blue_device = item.get("blue_device")
        hw_type = blue_device.get("hw_type") if isinstance(blue_device, dict) else None
        label = f"{hw_type.title()} ({blue_id})" if isinstance(hw_type, str) and hw_type else blue_id
        devices.append({"blue_id": blue_id, "label": label})
    return devices


def build_pool_blue_pairs(
    pools: list[dict[str, str]],
    devices_by_pool: dict[str, list[dict[str, str]]],
) -> list[PoolBlueDevicePair]:
    """Combine discovered pools and their Blue devices into flat, selectable pairs."""
    pairs: list[PoolBlueDevicePair] = []
    for pool in pools:
        for device in devices_by_pool.get(pool["pool_id"], []):
            pairs.append(
                PoolBlueDevicePair(
                    pool_id=pool["pool_id"],
                    pool_name=pool["name"],
                    blue_id=device["blue_id"],
                    blue_label=device["label"],
                )
            )
    return pairs
