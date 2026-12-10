"""Actions (services) of the Stream Deck (MCP) integration."""

from __future__ import annotations

import probatio as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv

from .const import ATTR_ACTION_ID, ATTR_CONFIG_ENTRY_ID, DOMAIN, SERVICE_EXECUTE_ACTION
from .coordinator import StreamDeckConfigEntry

EXECUTE_ACTION_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
        vol.Required(ATTR_ACTION_ID): cv.string,
    }
)


def _get_entry(hass: HomeAssistant, entry_id: str) -> StreamDeckConfigEntry:
    entry: StreamDeckConfigEntry | None = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.domain != DOMAIN:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="entry_not_found",
            translation_placeholders={"entry_id": entry_id},
        )
    if entry.state is not ConfigEntryState.LOADED:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="entry_not_loaded",
            translation_placeholders={"title": entry.title},
        )
    return entry


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the integration's actions."""

    async def execute_action(call: ServiceCall) -> None:
        entry = _get_entry(hass, call.data[ATTR_CONFIG_ENTRY_ID])
        await entry.runtime_data.async_execute(call.data[ATTR_ACTION_ID])

    hass.services.async_register(
        DOMAIN, SERVICE_EXECUTE_ACTION, execute_action, schema=EXECUTE_ACTION_SCHEMA
    )
