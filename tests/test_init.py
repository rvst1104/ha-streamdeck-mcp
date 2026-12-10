"""Tests for setup, unload and push updates."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import MagicMock

from aiostreamdeck_mcp import NOTIFICATION_RESOURCES_LIST_CHANGED, StreamDeckConnectionError
from freezegun.api import FrozenDateTimeFactory
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from custom_components.streamdeck_mcp.const import DOMAIN

from .conftest import UNIQUE_ID

XBOX_ENTITY = "button.mcp_deck_ctrl_alt_8"


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_setup_and_unload(
    hass: HomeAssistant, mock_client: MagicMock, mock_entry: MockConfigEntry
) -> None:
    await _setup(hass, mock_entry)
    assert mock_entry.state is ConfigEntryState.LOADED
    host, port = mock_client.factory.call_args.args
    assert (host, port) == ("192.168.1.50", 29001)
    assert "Home automation" in mock_client.factory.call_args.kwargs["task_description"]
    mock_client.listen.assert_called_once()
    assert len(mock_client.listeners) == 1

    devices = dr.async_entries_for_config_entry(dr.async_get(hass), mock_entry.entry_id)
    assert len(devices) == 1
    device = devices[0]
    assert device.identifiers == {(DOMAIN, UNIQUE_ID)}
    assert device.name == "MCP Deck"
    assert device.manufacturer == "Elgato"
    assert device.sw_version == "8.0.0.24582"

    assert await hass.config_entries.async_unload(mock_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_entry.state is ConfigEntryState.NOT_LOADED
    mock_client.close.assert_awaited()
    assert mock_client.listeners == []


async def test_setup_retries_when_unreachable(
    hass: HomeAssistant, mock_client: MagicMock, mock_entry: MockConfigEntry
) -> None:
    mock_client.get_devices.side_effect = StreamDeckConnectionError("down")
    await _setup(hass, mock_entry)
    assert mock_entry.state is ConfigEntryState.SETUP_RETRY


async def test_unavailable_and_back(
    hass: HomeAssistant,
    mock_client: MagicMock,
    mock_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    await _setup(hass, mock_entry)
    assert hass.states.get(XBOX_ENTITY).state != STATE_UNAVAILABLE

    mock_client.get_devices.side_effect = StreamDeckConnectionError("down")
    freezer.tick(timedelta(seconds=61))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(XBOX_ENTITY).state == STATE_UNAVAILABLE

    # The notification stream reconnecting triggers a refresh right away.
    mock_client.get_devices.side_effect = None
    mock_client.stream_callbacks["on_connected"]()
    await hass.async_block_till_done(wait_background_tasks=True)
    freezer.tick(timedelta(seconds=11))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(XBOX_ENTITY).state != STATE_UNAVAILABLE


async def test_stream_connected_while_healthy_does_not_refresh(
    hass: HomeAssistant, mock_client: MagicMock, mock_entry: MockConfigEntry
) -> None:
    await _setup(hass, mock_entry)
    calls = mock_client.get_executable_actions.await_count
    mock_client.stream_callbacks["on_connected"]()
    await hass.async_block_till_done()
    assert mock_client.get_executable_actions.await_count == calls


async def test_notification_refreshes(
    hass: HomeAssistant,
    mock_client: MagicMock,
    mock_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    await _setup(hass, mock_entry)
    calls = mock_client.get_executable_actions.await_count
    mock_client.notify("notifications/message")  # not relevant: ignored
    mock_client.notify(NOTIFICATION_RESOURCES_LIST_CHANGED)
    freezer.tick(timedelta(seconds=11))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert mock_client.get_executable_actions.await_count == calls + 1
