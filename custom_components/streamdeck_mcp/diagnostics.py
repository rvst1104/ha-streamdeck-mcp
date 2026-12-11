"""Diagnostics for the Stream Deck (MCP) integration."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant

from .coordinator import StreamDeckConfigEntry

#: The address identifies the user's network; titles and descriptions are free text the user
#: wrote and may name people or places. The download is meant to be attached to public issues.
TO_REDACT = {CONF_HOST, "title", "unique_id", "url", "user_description"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: StreamDeckConfigEntry
) -> dict[str, Any]:
    """Return what is needed to tell connection, app and MCP Deck problems apart."""
    coordinator = entry.runtime_data
    client = coordinator.client
    server_info = client.server_info
    data = coordinator.data
    error = coordinator.last_exception
    if error is not None and error.__cause__ is not None:
        error = error.__cause__  # the library's error says what went wrong, not HA's wrapper

    return async_redact_data(
        {
            "entry": {
                "title": entry.title,
                "unique_id": entry.unique_id,
                "data": dict(entry.data),
            },
            "connection": {
                "url": client.url,
                "connected": client.connected,
                "last_update_success": coordinator.last_update_success,
                "last_exception": repr(error) if error is not None else None,
                "unreachable_since": coordinator.unreachable_since.isoformat()
                if coordinator.unreachable_since
                else None,
            },
            "app": (
                {
                    "name": server_info.name,
                    "version": server_info.version,
                    "protocol_version": server_info.protocol_version,
                    "capabilities": server_info.capabilities,
                }
                if server_info
                else None
            ),
            "mcp_deck": asdict(data.mcp_deck) if data.mcp_deck else None,
            "actions": [asdict(action) for action in data.actions.values()],
        },
        TO_REDACT,
    )
