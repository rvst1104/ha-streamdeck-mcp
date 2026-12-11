"""Coordinator for the Stream Deck (MCP) integration."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import logging

from aiostreamdeck_mcp import (
    NOTIFICATION_RESOURCES_LIST_CHANGED,
    NOTIFICATION_RESOURCES_UPDATED,
    NOTIFICATION_TOOLS_LIST_CHANGED,
    Device,
    ExecutableAction,
    Notification,
    StreamDeckActionNotFoundError,
    StreamDeckError,
    StreamDeckMCPClient,
)

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import DOMAIN, POLL_INTERVAL, UNREACHABLE_ISSUE_AFTER
from .setup_help import TROUBLESHOOTING_URL

_LOGGER = logging.getLogger(__name__)

_REFRESH_ON = {
    NOTIFICATION_RESOURCES_LIST_CHANGED,
    NOTIFICATION_RESOURCES_UPDATED,
    NOTIFICATION_TOOLS_LIST_CHANGED,
}

type StreamDeckConfigEntry = ConfigEntry[StreamDeckCoordinator]


@dataclass(frozen=True, slots=True)
class StreamDeckData:
    """What the coordinator knows about the Stream Deck app."""

    actions: dict[str, ExecutableAction]
    mcp_deck: Device | None
    app_version: str


class StreamDeckCoordinator(DataUpdateCoordinator[StreamDeckData]):
    """Keep the list of MCP Deck actions up to date (push, with a fallback poll)."""

    config_entry: StreamDeckConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: StreamDeckConfigEntry, client: StreamDeckMCPClient
    ) -> None:
        """Set up the coordinator for one Stream Deck app."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=POLL_INTERVAL,
        )
        self.client = client
        self._unreachable_since: datetime | None = None
        self._issue_id = f"unreachable_{entry.entry_id}"

    @property
    def unreachable_since(self) -> datetime | None:
        """When the app stopped answering, or ``None`` while it is reachable."""
        return self._unreachable_since

    async def _async_update_data(self) -> StreamDeckData:
        try:
            devices = await self.client.get_devices()
            actions = await self.client.get_executable_actions()
        except StreamDeckError as err:
            self._track_unreachable()
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                translation_placeholders={"error": str(err)},
            ) from err
        self._track_reachable()
        info = self.client.server_info
        return StreamDeckData(
            actions={action.id: action for action in actions if action.is_executable},
            mcp_deck=next((device for device in devices if device.is_mcp_deck), None),
            app_version=info.version if info else "",
        )

    def _track_unreachable(self) -> None:
        now = dt_util.utcnow()
        if self._unreachable_since is None:
            self._unreachable_since = now
        elif now - self._unreachable_since >= UNREACHABLE_ISSUE_AFTER:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                self._issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="unreachable",
                translation_placeholders={
                    "title": self.config_entry.title,
                    "url": self.client.url,
                    "troubleshooting_url": TROUBLESHOOTING_URL,
                },
                learn_more_url=TROUBLESHOOTING_URL,
            )

    def _track_reachable(self) -> None:
        if self._unreachable_since is not None:
            self._unreachable_since = None
            ir.async_delete_issue(self.hass, DOMAIN, self._issue_id)

    @callback
    def async_start_push(self) -> None:
        """Listen for server notifications for as long as the config entry is loaded."""
        self.config_entry.async_on_unload(
            self.client.add_notification_listener(self._handle_notification)
        )
        self.config_entry.async_create_background_task(
            self.hass,
            self.client.listen(on_connected=self._handle_stream_connected),
            name=f"{DOMAIN} notifications {self.config_entry.title}",
        )

    @callback
    def _handle_notification(self, notification: Notification) -> None:
        if notification.method in _REFRESH_ON:
            _LOGGER.debug("Refreshing after %s", notification.method)
            self.config_entry.async_create_task(self.hass, self.async_request_refresh())

    @callback
    def _handle_stream_connected(self) -> None:
        if not self.last_update_success:
            self.config_entry.async_create_task(self.hass, self.async_request_refresh())

    async def async_execute(self, action_id: str) -> None:
        """Press an action on the MCP Deck."""
        try:
            await self.client.execute_action(action_id)
        except StreamDeckActionNotFoundError as err:
            await self.async_request_refresh()
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="action_not_found",
                translation_placeholders={"action_id": action_id},
            ) from err
        except StreamDeckError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="execute_failed",
                translation_placeholders={"error": str(err)},
            ) from err
