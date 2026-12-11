"""Fixtures for the Stream Deck (MCP) tests."""

from __future__ import annotations

from collections.abc import Generator
from unittest.mock import AsyncMock, MagicMock, patch

from aiostreamdeck_mcp import Device, ExecutableAction, Notification, ServerInfo
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.const import CONF_HOST, CONF_PORT

from custom_components.streamdeck_mcp.const import DOMAIN

HOST = "192.168.1.50"
PORT = 29001
UNIQUE_ID = f"{HOST}:{PORT}"

XBOX = ExecutableAction.from_dict(
    {
        "id": "11111111-2222-4333-8444-555555555555",
        "title": "Ctrl+Alt+8",
        "type_name": "Hotkey",
        "description": "Run a hotkey",
        "user_description": "Switch the main monitor's input to the Xbox.",
        "controller": "Keypad",
        "col": 0,
        "row": 0,
    }
)
PC = ExecutableAction.from_dict(
    {
        "id": "66666666-7777-4888-9999-aaaaaaaaaaaa",
        "title": "",
        "type_name": "Hotkey",
        "description": "Run a hotkey",
        "user_description": "",
        "controller": "Keypad",
        "col": 1,
        "row": 0,
    }
)
DIAL = ExecutableAction.from_dict(
    {"id": "dial", "title": "Volume", "type_name": "Volume", "controller": "Encoder"}
)
MCP_DECK = Device.from_dict(
    {"id": "0f0e33aa", "name": "MCP Deck", "type": "AI Stream Deck", "button_layout": {}}
)
SERVER_INFO = ServerInfo.from_initialize(
    {
        "protocolVersion": "2025-06-18",
        "serverInfo": {"name": "Elgato Stream Deck", "version": "8.0.0.24582"},
    }
)


ADAPTERS = [
    {
        "name": "lo",
        "enabled": True,
        "ipv4": [{"address": "127.0.0.1", "network_prefix": 8}],
        "ipv6": [],
    },
    {
        "name": "hassio",
        "enabled": True,
        "ipv4": [{"address": "172.30.32.1", "network_prefix": 23}],
        "ipv6": [],
    },
    {
        "name": "end0",
        "enabled": True,
        "ipv4": [{"address": "192.168.1.10", "network_prefix": 24}],
        "ipv6": [],
    },
    {
        "name": "wlan0",
        "enabled": True,
        "ipv4": [
            {"address": "192.168.1.11", "network_prefix": 24},
            {"address": "169.254.3.4", "network_prefix": 16},
            {"address": "192.168.1.10", "network_prefix": 24},
        ],
        "ipv6": [],
    },
]


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Load custom_components in every test."""


@pytest.fixture(autouse=True)
def mock_adapters() -> Generator[AsyncMock]:
    """Network adapters of the Home Assistant host."""
    with patch(
        "custom_components.streamdeck_mcp.setup_help.network.async_get_adapters",
        AsyncMock(return_value=ADAPTERS),
    ) as adapters:
        yield adapters


@pytest.fixture
def mock_client() -> Generator[MagicMock]:
    """Patch the client used by the integration and the config flow."""
    client = MagicMock()
    client.url = f"http://{HOST}:{PORT}/mcp"
    client.server_info = SERVER_INFO
    client.connect = AsyncMock(return_value=SERVER_INFO)
    client.close = AsyncMock()
    client.get_executable_actions = AsyncMock(return_value=[XBOX, PC, DIAL])
    client.get_devices = AsyncMock(return_value=[MCP_DECK])
    client.execute_action = AsyncMock()
    client.listeners = []
    client.stream_callbacks = {}

    def add_listener(callback):  # type: ignore[no-untyped-def]
        client.listeners.append(callback)
        return lambda: client.listeners.remove(callback)

    async def listen(**kwargs):  # type: ignore[no-untyped-def]
        client.stream_callbacks.update(kwargs)

    client.add_notification_listener = MagicMock(side_effect=add_listener)
    client.listen = MagicMock(side_effect=listen)

    def notify(method: str) -> None:
        for callback in list(client.listeners):
            callback(Notification(method, {}))

    client.notify = notify
    with patch(
        "custom_components.streamdeck_mcp.StreamDeckMCPClient", return_value=client
    ) as factory:
        client.factory = factory
        yield client


@pytest.fixture
def mock_entry() -> MockConfigEntry:
    """A config entry for the Stream Deck app at HOST."""
    return MockConfigEntry(
        domain=DOMAIN,
        title=f"Elgato Stream Deck ({HOST})",
        unique_id=UNIQUE_ID,
        data={CONF_HOST: HOST, CONF_PORT: PORT},
    )
