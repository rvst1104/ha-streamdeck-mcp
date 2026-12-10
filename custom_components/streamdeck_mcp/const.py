"""Constants for the Stream Deck (MCP) integration."""

from datetime import timedelta
from typing import Final

DOMAIN: Final = "streamdeck_mcp"
DEFAULT_PORT: Final = 29001
MANUFACTURER: Final = "Elgato"

#: Fallback poll; changes normally arrive as push notifications.
POLL_INTERVAL: Final = timedelta(seconds=60)
#: Raise a repair issue when Stream Deck has been unreachable this long.
UNREACHABLE_ISSUE_AFTER: Final = timedelta(minutes=15)

#: Sent to Stream Deck's ``generation_start``. Elgato stores it for analytics: keep it generic.
TASK_DESCRIPTION: Final = (
    "Home automation integration that lists the actions on the MCP Deck and executes them "
    "when the user asks."
)

ATTR_ACTION_ID: Final = "action_id"
ATTR_CONFIG_ENTRY_ID: Final = "config_entry_id"
SERVICE_EXECUTE_ACTION: Final = "execute_action"
