"""Config flow for BlueConnect Pool."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, CONF_SCAN_INTERVAL
from homeassistant.core import callback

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
    if not isinstance(interval, int) or interval < 30:
        errors[CONF_SCAN_INTERVAL] = "invalid_scan_interval"
    return errors
