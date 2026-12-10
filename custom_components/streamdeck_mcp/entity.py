"""Base entity for the Stream Deck (MCP) integration."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import StreamDeckCoordinator


class StreamDeckEntity(CoordinatorEntity[StreamDeckCoordinator]):
    """An entity that belongs to the MCP Deck of one Stream Deck app."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: StreamDeckCoordinator) -> None:
        """Attach the entity to the MCP Deck device."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        mcp_deck = coordinator.data.mcp_deck
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.unique_id or entry.entry_id)},
            name=mcp_deck.name if mcp_deck and mcp_deck.name else "MCP Deck",
            manufacturer=MANUFACTURER,
            model="MCP Deck",
            sw_version=coordinator.data.app_version or None,
        )
