"""Tests for the config flow."""

from __future__ import annotations

from unittest.mock import MagicMock

from aiohttp import ClientConnectorError, ServerDisconnectedError
from aiohttp.client_reqrep import ConnectionKey
from aiostreamdeck_mcp import StreamDeckConnectionError, StreamDeckProtocolError
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.streamdeck_mcp.const import DOMAIN

from .conftest import HOST, PORT, UNIQUE_ID


async def test_user_flow(hass: HomeAssistant, mock_client: MagicMock) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {}
    placeholders = result["description_placeholders"]
    assert placeholders["ha_addresses"] == "192.168.1.10, 192.168.1.11"
    assert placeholders["windows_command"].endswith("-HomeAssistant 192.168.1.10,192.168.1.11")

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: f" {HOST.upper()} ", CONF_PORT: PORT}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == f"Elgato Stream Deck ({HOST})"
    assert result["data"] == {CONF_HOST: HOST, CONF_PORT: PORT}
    assert result["result"].unique_id == UNIQUE_ID
    mock_client.close.assert_awaited()


def _wrapped(cause: Exception) -> StreamDeckConnectionError:
    err = StreamDeckConnectionError("failed")
    err.__cause__ = cause
    return err


_CONNECTOR_KEY = ConnectionKey("192.168.1.50", 29001, False, True, None, None, None)


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (_wrapped(TimeoutError()), "no_response"),
        (
            _wrapped(ClientConnectorError(_CONNECTOR_KEY, ConnectionRefusedError(111, "refused"))),
            "connection_refused",
        ),
        (_wrapped(ClientConnectorError(_CONNECTOR_KEY, OSError(113, "no route"))), "no_response"),
        (_wrapped(ServerDisconnectedError()), "streamdeck_not_answering"),
        (_wrapped(ValueError("odd")), "cannot_connect"),
        (StreamDeckConnectionError("answered HTTP 500"), "not_streamdeck"),
        (StreamDeckProtocolError("no session id"), "not_streamdeck"),
        (RuntimeError("bug"), "unknown"),
    ],
)
async def test_user_flow_errors_recover(
    hass: HomeAssistant, mock_client: MagicMock, error: Exception, expected: str
) -> None:
    mock_client.connect.side_effect = error
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data={CONF_HOST: HOST, CONF_PORT: PORT}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": expected}

    mock_client.connect.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_PORT: PORT}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_already_configured(
    hass: HomeAssistant, mock_client: MagicMock, mock_entry: MockConfigEntry
) -> None:
    mock_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data={CONF_HOST: HOST, CONF_PORT: PORT}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reconfigure(
    hass: HomeAssistant, mock_client: MagicMock, mock_entry: MockConfigEntry
) -> None:
    mock_entry.add_to_hass(hass)
    result = await mock_entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"

    mock_client.connect.side_effect = StreamDeckConnectionError("down")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "192.168.1.50", CONF_PORT: 29002}
    )
    assert result["errors"] == {"base": "not_streamdeck"}

    mock_client.connect.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "192.168.1.50", CONF_PORT: 29002}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert mock_entry.data == {CONF_HOST: "192.168.1.50", CONF_PORT: 29002}
    # The unique id stays, so entity ids and unique ids survive an address change.
    assert mock_entry.unique_id == UNIQUE_ID


async def test_reconfigure_same_address(
    hass: HomeAssistant, mock_client: MagicMock, mock_entry: MockConfigEntry
) -> None:
    mock_entry.add_to_hass(hass)
    result = await mock_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_PORT: PORT}
    )
    assert result["reason"] == "reconfigure_successful"


async def test_reconfigure_to_other_configured_address(
    hass: HomeAssistant, mock_client: MagicMock, mock_entry: MockConfigEntry
) -> None:
    mock_entry.add_to_hass(hass)
    MockConfigEntry(
        domain=DOMAIN, unique_id="10.0.0.2:29001", data={CONF_HOST: "10.0.0.2", CONF_PORT: 29001}
    ).add_to_hass(hass)
    result = await mock_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "10.0.0.2", CONF_PORT: 29001}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_no_lan_address_found(
    hass: HomeAssistant, mock_client: MagicMock, mock_adapters: MagicMock
) -> None:
    mock_adapters.return_value = []
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["description_placeholders"]["ha_addresses"] == "?"
    assert result["description_placeholders"]["windows_command"].endswith(
        "-HomeAssistant <home-assistant-ip>"
    )
