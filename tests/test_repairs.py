"""Tests for the unreachable repair issue."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import MagicMock

from aiostreamdeck_mcp import StreamDeckConnectionError
from freezegun.api import FrozenDateTimeFactory
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from custom_components.streamdeck_mcp.const import DOMAIN


async def _tick(hass: HomeAssistant, freezer: FrozenDateTimeFactory, minutes: float) -> None:
    freezer.tick(timedelta(minutes=minutes))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def test_issue_raised_and_cleared(
    hass: HomeAssistant,
    mock_client: MagicMock,
    mock_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    mock_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()
    issue_id = f"unreachable_{mock_entry.entry_id}"
    registry = ir.async_get(hass)

    mock_client.get_devices.side_effect = StreamDeckConnectionError("down")
    await _tick(hass, freezer, 1.1)
    await _tick(hass, freezer, 10)
    assert registry.async_get_issue(DOMAIN, issue_id) is None  # not yet 15 minutes

    await _tick(hass, freezer, 6)
    issue = registry.async_get_issue(DOMAIN, issue_id)
    assert issue is not None
    assert issue.translation_key == "unreachable"
    assert issue.translation_placeholders["url"] == mock_client.url

    mock_client.get_devices.side_effect = None
    await _tick(hass, freezer, 1.1)
    assert registry.async_get_issue(DOMAIN, issue_id) is None


async def test_issue_removed_with_entry(
    hass: HomeAssistant, mock_client: MagicMock, mock_entry: MockConfigEntry
) -> None:
    mock_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()
    issue_id = f"unreachable_{mock_entry.entry_id}"
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id,
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="unreachable",
    )
    await hass.config_entries.async_remove(mock_entry.entry_id)
    await hass.async_block_till_done()
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None
