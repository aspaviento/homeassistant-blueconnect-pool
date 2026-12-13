"""Config flow for BlueConnect Pool."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, CONF_SCAN_INTERVAL
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import BlueConnectApiClient, BlueConnectApiError, BlueConnectAuthError
from .const import (
    CONF_BLUE_ID,
    CONF_POOL_ID,
    CONF_VALID_WINDOWS,
    DEFAULT_SCAN_INTERVAL_MINUTES,
    DEFAULT_VALID_WINDOWS,
    DOMAIN,
)
from .coordinator import parse_windows


class BlueConnectConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a BlueConnect Pool config flow."""

    VERSION = 1

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Handle the initial setup step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            errors = _validate_user_input(user_input)
            if not errors:
                errors = await _async_validate_cloud(self.hass, user_input)
            if not errors:
                await self.async_set_unique_id(user_input[CONF_BLUE_ID])
                self._abort_if_unique_id_configured()
                title = f"BlueConnect {user_input[CONF_BLUE_ID]}"
                return self.async_create_entry(
                    title=title,
                    data={
                        CONF_EMAIL: user_input[CONF_EMAIL],
                        CONF_PASSWORD: user_input[CONF_PASSWORD],
                        CONF_POOL_ID: user_input[CONF_POOL_ID],
                        CONF_BLUE_ID: user_input[CONF_BLUE_ID],
                        CONF_SCAN_INTERVAL: user_input[CONF_SCAN_INTERVAL],
                        CONF_VALID_WINDOWS: user_input[CONF_VALID_WINDOWS],
                    },
                )

        return self.async_show_form(
            step_id="user",
            data_schema=_schema(user_input),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> config_entries.ConfigFlowResult:
        """Ask for new credentials without changing the device identity."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Validate replacement credentials and reload the existing entry."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {**entry.data, **user_input}
            errors = await _async_validate_cloud(self.hass, data)
            if not errors:
                return self.async_update_reload_and_abort(entry, data_updates=user_input)
        return self.async_show_form(
            step_id="reauth_confirm",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_EMAIL, default=entry.data[CONF_EMAIL]): str,
                    vol.Required(CONF_PASSWORD): str,
                }
            ),
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        """Create the options flow."""
        return BlueConnectOptionsFlow(config_entry)


class BlueConnectOptionsFlow(config_entries.OptionsFlow):
    """Handle BlueConnect options."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        """Initialize options flow."""
        self._entry = config_entry

    async def async_step_init(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Manage integration options."""
        errors: dict[str, str] = {}

        if user_input is not None:
            errors = _validate_options_input(user_input)
            if not errors:
                return self.async_create_entry(
                    title="",
                    data={
                        CONF_SCAN_INTERVAL: user_input[CONF_SCAN_INTERVAL],
                        CONF_VALID_WINDOWS: user_input[CONF_VALID_WINDOWS],
                    },
                )

        defaults = {
            CONF_SCAN_INTERVAL: self._entry.options.get(
                CONF_SCAN_INTERVAL,
                self._entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_MINUTES),
            ),
            CONF_VALID_WINDOWS: self._entry.options.get(
                CONF_VALID_WINDOWS,
                self._entry.data.get(CONF_VALID_WINDOWS, DEFAULT_VALID_WINDOWS),
            ),
        }

        return self.async_show_form(
            step_id="init",
            data_schema=_options_schema(user_input or defaults),
            errors=errors,
        )


def _schema(defaults: dict[str, Any] | None = None) -> vol.Schema:
    """Return setup schema."""
    defaults = defaults or {}
    return vol.Schema(
        {
            vol.Required(CONF_EMAIL, default=defaults.get(CONF_EMAIL, "")): str,
            vol.Required(CONF_PASSWORD, default=defaults.get(CONF_PASSWORD, "")): str,
            vol.Required(CONF_POOL_ID, default=defaults.get(CONF_POOL_ID, "")): str,
            vol.Required(CONF_BLUE_ID, default=defaults.get(CONF_BLUE_ID, "")): str,
            vol.Required(
                CONF_SCAN_INTERVAL,
                default=defaults.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_MINUTES),
            ): vol.All(vol.Coerce(int), vol.Range(min=30, max=1440)),
            vol.Required(
                CONF_VALID_WINDOWS,
                default=defaults.get(CONF_VALID_WINDOWS, DEFAULT_VALID_WINDOWS),
            ): str,
        }
    )


def _options_schema(defaults: dict[str, Any]) -> vol.Schema:
    """Return options schema."""
    return vol.Schema(
        {
            vol.Required(CONF_SCAN_INTERVAL, default=defaults[CONF_SCAN_INTERVAL]): vol.All(
                vol.Coerce(int),
                vol.Range(min=30, max=1440),
            ),
            vol.Required(CONF_VALID_WINDOWS, default=defaults[CONF_VALID_WINDOWS]): str,
        }
    )


def _validate_user_input(user_input: dict[str, Any]) -> dict[str, str]:
    """Validate setup data."""
    errors = _validate_options_input(user_input)
    for key in (CONF_EMAIL, CONF_PASSWORD, CONF_POOL_ID, CONF_BLUE_ID):
        if not str(user_input.get(key, "")).strip():
            errors[key] = "required"
    return errors


def _validate_options_input(user_input: dict[str, Any]) -> dict[str, str]:
    """Validate options data."""
    errors: dict[str, str] = {}
    try:
        parse_windows(user_input.get(CONF_VALID_WINDOWS))
    except (KeyError, TypeError, ValueError):
        errors[CONF_VALID_WINDOWS] = "invalid_windows"

    interval = user_input.get(CONF_SCAN_INTERVAL)
    if not isinstance(interval, int) or isinstance(interval, bool) or not 30 <= interval <= 1440:
        errors[CONF_SCAN_INTERVAL] = "invalid_scan_interval"
    return errors


async def _async_validate_cloud(hass, data: dict[str, Any]) -> dict[str, str]:
    """Validate authentication and access before saving a config entry."""
    client = BlueConnectApiClient(
        async_get_clientsession(hass),
        data[CONF_EMAIL],
        data[CONF_PASSWORD],
        data[CONF_POOL_ID],
        data[CONF_BLUE_ID],
    )
    try:
        payload = await client.async_last_measurements()
    except BlueConnectAuthError:
        return {"base": "invalid_auth"}
    except BlueConnectApiError:
        return {"base": "cannot_connect"}
    if not isinstance(payload, dict) or payload.get("status") != "OK":
        return {"base": "cannot_connect"}
    return {}
