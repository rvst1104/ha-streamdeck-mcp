"""Tests for the execute_action action."""

from __future__ import annotations

from unittest.mock import MagicMock

from aiostreamdeck_mcp import StreamDeckConnectionError
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.setup import async_setup_component

from custom_components.streamdeck_mcp.const import DOMAIN, SERVICE_EXECUTE_ACTION

from .conftest import XBOX


async def test_execute_action(
    hass: HomeAssistant, mock_client: MagicMock, mock_entry: MockConfigEntry
) -> None:
    mock_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()
    await hass.services.async_call(
        DOMAIN,
        SERVICE_EXECUTE_ACTION,
        {"config_entry_id": mock_entry.entry_id, "action_id": XBOX.id},
        blocking=True,
    )
    mock_client.execute_action.assert_awaited_once_with(XBOX.id)


async def test_execute_action_unknown_entry(hass: HomeAssistant) -> None:
    assert await async_setup_component(hass, DOMAIN, {})
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(
            DOMAIN,
            SERVICE_EXECUTE_ACTION,
            {"config_entry_id": "missing", "action_id": XBOX.id},
            blocking=True,
        )
    assert err.value.translation_key == "entry_not_found"


async def test_execute_action_entry_not_loaded(
    hass: HomeAssistant, mock_client: MagicMock, mock_entry: MockConfigEntry
) -> None:
    mock_client.get_devices.side_effect = StreamDeckConnectionError("down")
    mock_entry.add_to_hass(hass)
    assert await async_setup_component(hass, DOMAIN, {})
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(
            DOMAIN,
            SERVICE_EXECUTE_ACTION,
            {"config_entry_id": mock_entry.entry_id, "action_id": XBOX.id},
            blocking=True,
        )
    assert err.value.translation_key == "entry_not_loaded"
