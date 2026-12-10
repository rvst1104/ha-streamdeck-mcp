"""Config flow for the Stream Deck (MCP) integration."""

from __future__ import annotations

import logging
from typing import Any

from aiostreamdeck_mcp import StreamDeckError
import probatio as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.helpers import config_validation as cv

from . import create_client
from .const import DEFAULT_PORT, DOMAIN

_LOGGER = logging.getLogger(__name__)


def _schema(defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_HOST, default=defaults.get(CONF_HOST, vol.UNDEFINED)): cv.string,
            vol.Required(CONF_PORT, default=defaults.get(CONF_PORT, DEFAULT_PORT)): cv.port,
        }
    )


def _unique_id(host: str, port: int) -> str:
    return f"{host.strip().lower()}:{port}"


class StreamDeckConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up a connection to the Stream Deck app."""

    VERSION = 1
    MINOR_VERSION = 1

    async def _async_test(self, user_input: dict[str, Any]) -> tuple[dict[str, str], str]:
        """Connect once; return (errors, title)."""
        client = create_client(self.hass, user_input[CONF_HOST], user_input[CONF_PORT])
        try:
            info = await client.connect()
            await client.get_executable_actions()
        except StreamDeckError as err:
            _LOGGER.debug("Cannot connect to %s: %s", client.url, err)
            return {"base": "cannot_connect"}, ""
        except Exception:
            _LOGGER.exception("Unexpected error while connecting to %s", client.url)
            return {"base": "unknown"}, ""
        finally:
            await client.close()
        return {}, f"{info.name or 'Stream Deck'} ({user_input[CONF_HOST]})"

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the address of the computer running Stream Deck."""
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input[CONF_HOST] = user_input[CONF_HOST].strip()
            await self.async_set_unique_id(_unique_id(user_input[CONF_HOST], user_input[CONF_PORT]))
            self._abort_if_unique_id_configured()
            errors, title = await self._async_test(user_input)
            if not errors:
                return self.async_create_entry(title=title, data=user_input)
        return self.async_show_form(
            step_id="user", data_schema=_schema(user_input or {}), errors=errors
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the address of the computer running Stream Deck."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input[CONF_HOST] = user_input[CONF_HOST].strip()
            await self.async_set_unique_id(_unique_id(user_input[CONF_HOST], user_input[CONF_PORT]))
            if self.unique_id != entry.unique_id:
                self._abort_if_unique_id_configured()
            errors, _ = await self._async_test(user_input)
            if not errors:
                return self.async_update_reload_and_abort(
                    entry, data_updates=user_input, unique_id=entry.unique_id
                )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_schema(user_input or dict(entry.data)),
            errors=errors,
        )
