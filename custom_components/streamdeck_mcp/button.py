"""Buttons for the actions on the MCP Deck."""

from __future__ import annotations

from typing import Any

from aiostreamdeck_mcp import ExecutableAction

from homeassistant.components.button import ButtonEntity
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import StreamDeckConfigEntry, StreamDeckCoordinator
from .entity import StreamDeckEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: StreamDeckConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add one button per MCP Deck action; follow actions being added or removed."""
    coordinator = entry.runtime_data
    known: set[str] = set()

    @callback
    def _sync_entities() -> None:
        if not coordinator.last_update_success:
            return
        actions = coordinator.data.actions
        new = [aid for aid in actions if aid not in known]
        if new:
            known.update(new)
            async_add_entities(StreamDeckActionButton(coordinator, aid) for aid in new)

        registry = er.async_get(hass)
        prefix = f"{entry.unique_id}_"
        for registry_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
            if registry_entry.domain != Platform.BUTTON:
                continue
            action_id = registry_entry.unique_id.removeprefix(prefix)
            if action_id not in actions:
                registry.async_remove(registry_entry.entity_id)
                known.discard(action_id)

    _sync_entities()
    entry.async_on_unload(coordinator.async_add_listener(_sync_entities))


class StreamDeckActionButton(StreamDeckEntity, ButtonEntity):
    """Press an action on the MCP Deck."""

    _attr_translation_key = "action"

    def __init__(self, coordinator: StreamDeckCoordinator, action_id: str) -> None:
        """Create the button for one action."""
        super().__init__(coordinator)
        self.action_id = action_id
        self._attr_unique_id = f"{coordinator.config_entry.unique_id}_{action_id}"

    @property
    def _action(self) -> ExecutableAction | None:
        return self.coordinator.data.actions.get(self.action_id)

    @property
    def available(self) -> bool:
        """Available while the app is reachable and the action is still on the MCP Deck."""
        return super().available and self._action is not None

    @property
    def name(self) -> str | None:
        """The key's title, or its type and position when it has no title."""
        action = self._action
        if action is None:
            return None
        if action.title:
            return action.title.replace("\n", " ")
        if action.col is not None and action.row is not None:
            return f"{action.type_name} ({action.col + 1}, {action.row + 1})"
        return action.type_name or None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """The description that was written for the action in Stream Deck."""
        action = self._action
        if action is None:
            return None
        return {
            "action_id": action.id,
            "action_type": action.type_name,
            "description": action.user_description or action.description,
        }

    async def async_press(self) -> None:
        """Execute the action, exactly like a key press on the MCP Deck."""
        await self.coordinator.async_execute(self.action_id)
