"""Tests for the diagnostics download."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import MagicMock

from aiostreamdeck_mcp import StreamDeckConnectionError
from freezegun.api import FrozenDateTimeFactory
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from homeassistant.components.diagnostics import REDACTED
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from .conftest import HOST, PC, XBOX


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    assert await async_setup_component(hass, "diagnostics", {})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_diagnostics(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_client: MagicMock,
    mock_entry: MockConfigEntry,
) -> None:
    mock_client.connected = True
    await _setup(hass, mock_entry)

    result = await get_diagnostics_for_config_entry(hass, hass_client, mock_entry)

    assert HOST not in str(result)
    assert XBOX.title not in str(result)
    assert XBOX.user_description not in str(result)
    assert result["entry"] == {
        "title": REDACTED,
        "unique_id": REDACTED,
        "data": {"host": REDACTED, "port": 29001},
    }
    assert result["connection"] == {
        "url": REDACTED,
        "connected": True,
        "last_update_success": True,
        "last_exception": None,
        "unreachable_since": None,
    }
    assert result["app"] == {
        "name": "Elgato Stream Deck",
        "version": "8.0.0.24582",
        "protocol_version": "2025-06-18",
        "capabilities": {},
    }
    assert result["mcp_deck"]["type"] == "AI Stream Deck"
    actions = {action["id"]: action for action in result["actions"]}
    # Dials and touch strips cannot be executed and are left out.
    assert set(actions) == {XBOX.id, PC.id}
    assert actions[XBOX.id] == {
        "id": XBOX.id,
        "title": REDACTED,
        "type_name": "Hotkey",
        "description": "Run a hotkey",
        "user_description": REDACTED,
        "plugin_id": "",
        "uuid": "",
        "controller": "Keypad",
        "col": 0,
        "row": 0,
        "state_count": 1,
        "current_state": 0,
    }


async def test_diagnostics_while_unreachable(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_client: MagicMock,
    mock_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    await _setup(hass, mock_entry)
    mock_client.connected = False
    mock_client.server_info = None
    mock_client.get_devices.side_effect = StreamDeckConnectionError("down")
    freezer.tick(timedelta(seconds=61))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    result = await get_diagnostics_for_config_entry(hass, hass_client, mock_entry)

    connection = result["connection"]
    assert connection["connected"] is False
    assert connection["last_update_success"] is False
    assert "down" in connection["last_exception"]
    assert connection["unreachable_since"] is not None
    assert result["app"] is None
    # The last known actions stay in the download so they can be compared with Stream Deck.
    assert len(result["actions"]) == 2
