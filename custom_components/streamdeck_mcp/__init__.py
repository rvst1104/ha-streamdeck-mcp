"""The Stream Deck (MCP) integration."""

from __future__ import annotations

from aiostreamdeck_mcp import StreamDeckMCPClient

from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv, issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN, TASK_DESCRIPTION
from .coordinator import StreamDeckConfigEntry, StreamDeckCoordinator
from .services import async_setup_services

PLATFORMS: list[Platform] = [Platform.BUTTON]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


def create_client(hass: HomeAssistant, host: str, port: int) -> StreamDeckMCPClient:
    """Create a client that uses Home Assistant's shared HTTP session."""
    return StreamDeckMCPClient(
        host,
        port,
        session=async_get_clientsession(hass),
        task_description=TASK_DESCRIPTION,
        client_name="home-assistant-streamdeck-mcp",
    )


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the integration's actions."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: StreamDeckConfigEntry) -> bool:
    """Connect to the Stream Deck app and set up its entities."""
    client = create_client(hass, entry.data[CONF_HOST], entry.data[CONF_PORT])
    entry.async_on_unload(client.close)
    coordinator = StreamDeckCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    coordinator.async_start_push()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: StreamDeckConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: StreamDeckConfigEntry) -> None:
    """Drop the entry's repair issue when it is deleted."""
    ir.async_delete_issue(hass, DOMAIN, f"unreachable_{entry.entry_id}")
