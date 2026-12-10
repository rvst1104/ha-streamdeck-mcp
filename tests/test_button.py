"""Tests for the action buttons."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import MagicMock

from aiostreamdeck_mcp import (
    ExecutableAction,
    StreamDeckActionNotFoundError,
    StreamDeckConnectionError,
)
from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from homeassistant.components.button import DOMAIN as BUTTON_DOMAIN, SERVICE_PRESS
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from .conftest import PC, UNIQUE_ID, XBOX

XBOX_ENTITY = "button.mcp_deck_ctrl_alt_8"
PC_ENTITY = "button.mcp_deck_hotkey_2_1"


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _press(hass: HomeAssistant, entity_id: str) -> None:
    await hass.services.async_call(
        BUTTON_DOMAIN, SERVICE_PRESS, {ATTR_ENTITY_ID: entity_id}, blocking=True
    )


async def _refresh(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    freezer.tick(timedelta(seconds=61))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def test_buttons(
    hass: HomeAssistant, mock_client: MagicMock, mock_entry: MockConfigEntry
) -> None:
    await _setup(hass, mock_entry)
    registry = er.async_get(hass)
    entries = er.async_entries_for_config_entry(registry, mock_entry.entry_id)
    # The encoder action cannot be executed, so it gets no button.
    assert {e.unique_id for e in entries} == {f"{UNIQUE_ID}_{XBOX.id}", f"{UNIQUE_ID}_{PC.id}"}

    xbox = hass.states.get(XBOX_ENTITY)
    assert xbox.attributes["friendly_name"] == "MCP Deck Ctrl+Alt+8"
    assert xbox.attributes["action_id"] == XBOX.id
    assert xbox.attributes["action_type"] == "Hotkey"
    assert xbox.attributes["description"] == "Switch the main monitor's input to the Xbox."
    pc = hass.states.get(PC_ENTITY)
    assert pc.attributes["friendly_name"] == "MCP Deck Hotkey (2, 1)"
    assert pc.attributes["description"] == "Run a hotkey"


async def test_press(
    hass: HomeAssistant, mock_client: MagicMock, mock_entry: MockConfigEntry
) -> None:
    await _setup(hass, mock_entry)
    await _press(hass, XBOX_ENTITY)
    mock_client.execute_action.assert_awaited_once_with(XBOX.id)


async def test_press_errors(
    hass: HomeAssistant, mock_client: MagicMock, mock_entry: MockConfigEntry
) -> None:
    await _setup(hass, mock_entry)
    mock_client.execute_action.side_effect = StreamDeckConnectionError("down")
    with pytest.raises(HomeAssistantError) as err:
        await _press(hass, XBOX_ENTITY)
    assert err.value.translation_key == "execute_failed"

    mock_client.execute_action.side_effect = StreamDeckActionNotFoundError(
        "action_execute", "Action not found"
    )
    calls = mock_client.get_executable_actions.await_count
    with pytest.raises(HomeAssistantError) as err:
        await _press(hass, XBOX_ENTITY)
    assert err.value.translation_key == "action_not_found"
    await hass.async_block_till_done()
    assert mock_client.get_executable_actions.await_count > calls


async def test_actions_added_and_removed(
    hass: HomeAssistant,
    mock_client: MagicMock,
    mock_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    await _setup(hass, mock_entry)
    new = ExecutableAction.from_dict(
        {"id": "new", "title": "Lights\nOff", "type_name": "Hotkey", "controller": "Keypad"}
    )
    mock_client.get_executable_actions.return_value = [XBOX, new]
    await _refresh(hass, freezer)

    registry = er.async_get(hass)
    ids = {e.unique_id for e in er.async_entries_for_config_entry(registry, mock_entry.entry_id)}
    assert ids == {f"{UNIQUE_ID}_{XBOX.id}", f"{UNIQUE_ID}_new"}
    assert hass.states.get(PC_ENTITY) is None
    assert hass.states.get("button.mcp_deck_lights_off").attributes["friendly_name"] == (
        "MCP Deck Lights Off"
    )

    # An action that comes back gets its button again.
    mock_client.get_executable_actions.return_value = [XBOX, PC, new]
    await _refresh(hass, freezer)
    assert hass.states.get(PC_ENTITY) is not None


async def test_action_without_position_or_title(
    hass: HomeAssistant, mock_client: MagicMock, mock_entry: MockConfigEntry
) -> None:
    odd = ExecutableAction.from_dict({"id": "odd", "type_name": "Timer", "controller": "Keypad"})
    mock_client.get_executable_actions.return_value = [odd]
    await _setup(hass, mock_entry)
    assert hass.states.get("button.mcp_deck_timer") is not None


async def test_buttons_unavailable_when_app_unreachable(
    hass: HomeAssistant,
    mock_client: MagicMock,
    mock_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    await _setup(hass, mock_entry)
    mock_client.get_executable_actions.side_effect = StreamDeckConnectionError("down")
    await _refresh(hass, freezer)
    assert hass.states.get(XBOX_ENTITY).state == "unavailable"
    # Entities are kept while unreachable.
    registry = er.async_get(hass)
    assert len(er.async_entries_for_config_entry(registry, mock_entry.entry_id)) == 2
