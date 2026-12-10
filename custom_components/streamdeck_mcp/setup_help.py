"""Help for making the Stream Deck app reachable from Home Assistant."""

from __future__ import annotations

from ipaddress import IPv4Address, ip_address

from aiohttp import ClientConnectorError, ClientOSError, ServerDisconnectedError
from aiostreamdeck_mcp import StreamDeckConnectionError, StreamDeckError

from homeassistant.components import network
from homeassistant.core import HomeAssistant

REPO_URL = "https://github.com/rvst1104/ha-streamdeck-mcp"
DOCS_URL = f"{REPO_URL}#quick-start"
TROUBLESHOOTING_URL = f"{REPO_URL}#troubleshooting"
WINDOWS_SCRIPT_URL = f"{REPO_URL}/releases/latest/download/setup-streamdeck-mcp.ps1"

#: Interfaces that never carry Home Assistant's traffic to the LAN.
_SKIPPED_INTERFACES = ("lo", "docker", "hassio", "veth", "br-", "tailscale", "zt", "wg")
_PLACEHOLDER = "<home-assistant-ip>"

ERROR_NO_RESPONSE = "no_response"
ERROR_REFUSED = "connection_refused"
ERROR_NOT_ANSWERING = "streamdeck_not_answering"
ERROR_NOT_STREAMDECK = "not_streamdeck"
ERROR_CANNOT_CONNECT = "cannot_connect"


async def async_get_ha_addresses(hass: HomeAssistant) -> list[str]:
    """Return the LAN IPv4 addresses Home Assistant may connect from."""
    addresses: list[str] = []
    for adapter in await network.async_get_adapters(hass):
        if adapter["name"].lower().startswith(_SKIPPED_INTERFACES):
            continue
        for configured in adapter["ipv4"]:
            address = ip_address(configured["address"])
            if (
                isinstance(address, IPv4Address)
                and address.is_private
                and not (address.is_loopback or address.is_link_local)
                and str(address) not in addresses
            ):
                addresses.append(str(address))
    return addresses


def windows_command(addresses: list[str]) -> str:
    """Build the PowerShell one-liner that sets up forwarding and firewall on Windows."""
    allowed = ",".join(addresses) or _PLACEHOLDER
    return f"& ([scriptblock]::Create((irm {WINDOWS_SCRIPT_URL}))) -HomeAssistant {allowed}"


def classify_connection_error(err: StreamDeckError) -> str:
    """Map a connection error to the config flow error that explains what is missing."""
    cause = err.__cause__ if isinstance(err, StreamDeckConnectionError) else None
    if cause is None:
        # A protocol error or an HTTP error status: something answers, but not Stream Deck.
        return ERROR_NOT_STREAMDECK
    if isinstance(cause, TimeoutError):
        return ERROR_NO_RESPONSE
    if isinstance(cause, ClientConnectorError):
        if isinstance(cause.os_error, ConnectionRefusedError):
            return ERROR_REFUSED
        return ERROR_NO_RESPONSE
    if isinstance(cause, (ServerDisconnectedError, ClientOSError)):
        # The forwarding accepted the connection but nothing answered behind it.
        return ERROR_NOT_ANSWERING
    return ERROR_CANNOT_CONNECT
