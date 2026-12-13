"""Setup and reauthentication validation without live network access."""

from unittest.mock import AsyncMock, patch

import pytest

from custom_components.blueconnect_pool.api import BlueConnectApiError, BlueConnectAuthError
from custom_components.blueconnect_pool.config_flow import (
    BlueConnectConfigFlow,
    BlueConnectOptionsFlow,
    _async_validate_cloud,
    _validate_options_input,
)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error,expected",
    [
        (BlueConnectAuthError("Synthetic"), "invalid_auth"),
        (BlueConnectApiError("Synthetic"), "cannot_connect"),
        (None, None),
    ],
)
async def test_validate_credentials(hass, entry, error, expected):
    with (
        patch("custom_components.blueconnect_pool.config_flow.async_get_clientsession"),
        patch("custom_components.blueconnect_pool.config_flow.BlueConnectApiClient") as factory,
    ):
        factory.return_value.async_last_measurements = AsyncMock(return_value={"status": "OK"}, side_effect=error)
        result = await _async_validate_cloud(hass, entry.data)
    assert result == ({"base": expected} if expected else {})


@pytest.mark.asyncio
async def test_bad_credentials_keep_setup_form(hass, entry):
    flow = BlueConnectConfigFlow()
    flow.hass = hass
    with patch(
        "custom_components.blueconnect_pool.config_flow._async_validate_cloud", return_value={"base": "invalid_auth"}
    ):
        result = await flow.async_step_user({**entry.data, **entry.options})
    assert result["step_id"] == "user"
    assert result["errors"] == {"base": "invalid_auth"}


@pytest.mark.asyncio
async def test_reauth_updates_credentials_preserving_device(hass, entry):
    flow = BlueConnectConfigFlow()
    flow.hass = hass
    new = {"email": "replacement@example.invalid", "password": "synthetic-replacement"}
    with (
        patch.object(flow, "_get_reauth_entry", return_value=entry),
        patch("custom_components.blueconnect_pool.config_flow._async_validate_cloud", return_value={}) as validate,
        patch.object(flow, "async_update_reload_and_abort", return_value={"type": "abort"}) as update,
    ):
        await flow.async_step_reauth_confirm(new)
    assert validate.call_args.args[1]["blue_id"] == entry.data["blue_id"]
    update.assert_called_once_with(entry, data_updates=new)


@pytest.mark.asyncio
async def test_options_form_uses_existing_windows(entry):
    flow = BlueConnectOptionsFlow(entry)
    result = await flow.async_step_init()
    assert result["step_id"] == "init"
    submitted = {"scan_interval": 60, "valid_windows": "10:00-11:00"}
    result = await flow.async_step_init(submitted)
    assert result["data"] == submitted


@pytest.mark.parametrize("interval", [29, 1441, True])
def test_polling_bounds(interval):
    assert "scan_interval" in _validate_options_input({"scan_interval": interval, "valid_windows": "09:00-10:00"})
