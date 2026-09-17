"""Targeted tests for BlueConnect cloud discovery (pools + Blue devices).

Loaded via importlib so this file can run with a plain `pytest`, without a
full Home Assistant test environment installed (see AGENTS.md validation
steps for the project-wide compileall/json checks).
"""

from __future__ import annotations

import asyncio
import importlib.util
import logging
import sys
import types
from pathlib import Path

import pytest

_PKG_DIR = Path(__file__).resolve().parent.parent / "custom_components" / "blueconnect_pool"
_PKG_NAME = "_blueconnect_pool_under_test"


def _load_submodule(name: str):
    spec = importlib.util.spec_from_file_location(f"{_PKG_NAME}.{name}", _PKG_DIR / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _load_api_module():
    """Load api.py (and its .const dependency) without executing the package
    __init__, which pulls in Home Assistant and isn't installed in this
    lightweight validation environment."""
    if _PKG_NAME not in sys.modules:
        pkg = types.ModuleType(_PKG_NAME)
        pkg.__path__ = [str(_PKG_DIR)]
        sys.modules[_PKG_NAME] = pkg
        _load_submodule("const")
    return _load_submodule("api")


api = _load_api_module()


class _FakeResponse:
    def __init__(self, payload: dict) -> None:
        self._payload = payload

    async def __aenter__(self) -> "_FakeResponse":
        return self

    async def __aexit__(self, *exc: object) -> bool:
        return False

    def raise_for_status(self) -> None:
        return None

    async def json(self) -> dict:
        return self._payload


class _FakeSession:
    """Minimal aiohttp.ClientSession stand-in returning a fixed login payload."""

    def __init__(self, login_payload: dict) -> None:
        self._login_payload = login_payload

    def post(self, *_args: object, **_kwargs: object) -> _FakeResponse:
        return _FakeResponse(self._login_payload)


def test_parse_swimming_pools_payload_uses_name_or_falls_back_to_id() -> None:
    payload = {
        "data": [
            {"swimming_pool_id": "pool-1", "name": "Garden pool"},
            {"swimming_pool_id": "pool-2", "name": ""},
            {"swimming_pool_id": "", "name": "Ignored, no id"},
        ]
    }
    pools = api.parse_swimming_pools_payload(payload)
    assert pools == [
        {"pool_id": "pool-1", "name": "Garden pool"},
        {"pool_id": "pool-2", "name": "pool-2"},
    ]


def test_parse_blue_devices_payload_builds_readable_label() -> None:
    payload = {
        "data": [
            {"blue_device_serial": "blue-1", "blue_device": {"hw_type": "plus"}},
            {"blue_device_serial": "blue-2", "blue_device": {}},
            {"blue_device_serial": "", "blue_device": {"hw_type": "plus"}},
        ]
    }
    devices = api.parse_blue_devices_payload(payload)
    assert devices == [
        {"blue_id": "blue-1", "label": "Plus (blue-1)"},
        {"blue_id": "blue-2", "label": "blue-2"},
    ]


def test_build_pool_blue_pairs_combines_pools_and_devices() -> None:
    pools = [{"pool_id": "pool-1", "name": "Garden pool"}, {"pool_id": "pool-2", "name": "pool-2"}]
    devices_by_pool = {
        "pool-1": [{"blue_id": "blue-1", "label": "Plus (blue-1)"}],
        "pool-2": [],
    }
    pairs = api.build_pool_blue_pairs(pools, devices_by_pool)
    assert pairs == [
        api.PoolBlueDevicePair(pool_id="pool-1", pool_name="Garden pool", blue_id="blue-1", blue_label="Plus (blue-1)")
    ]


def test_build_pool_blue_pairs_empty_when_no_devices() -> None:
    pools = [{"pool_id": "pool-1", "name": "Garden pool"}]
    assert api.build_pool_blue_pairs(pools, {"pool-1": []}) == []


def test_async_last_measurements_requires_pool_and_blue_id() -> None:
    client = api.BlueConnectApiClient(session=None, email="user@example.com", password="hunter2")

    async def _run() -> None:
        with pytest.raises(api.BlueConnectApiError):
            await client.async_last_measurements()

    asyncio.run(_run())


def test_login_error_does_not_log_credentials_or_secrets(caplog: pytest.LogCaptureFixture) -> None:
    password = "hunter2-should-not-be-logged"
    secret_marker = "aws-secret-should-not-be-logged"
    malformed_payload = {"identity_id": "abc", "unexpected_secret_field": secret_marker}
    session = _FakeSession(malformed_payload)
    client = api.BlueConnectApiClient(session, "user@example.com", password)

    async def _run() -> None:
        with pytest.raises(api.BlueConnectApiError):
            await client._async_login()  # noqa: SLF001 - targeted internal test

    with caplog.at_level(logging.DEBUG):
        asyncio.run(_run())

    assert password not in caplog.text
    assert secret_marker not in caplog.text
