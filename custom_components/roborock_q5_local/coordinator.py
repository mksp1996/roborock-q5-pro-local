"""Periodic local status and optional metadata polling."""
from datetime import timedelta
import logging
import time

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN
from .protocol import LocalError

_LOGGER = logging.getLogger(__name__)


class RoborockCoordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry, client):
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN,
                         update_interval=timedelta(seconds=30))
        self.client = client
        self._metadata = {}
        self._metadata_at = 0

    async def _async_update_data(self):
        try:
            status = await self.client.status()
        except LocalError as exc:
            raise UpdateFailed(str(exc)) from exc

        # A missing optional RPC must never make the entire robot unavailable.
        if not self._metadata_at or time.monotonic() - self._metadata_at >= 300:
            metadata = {}
            for name, method in (("consumables", "get_consumable"),
                                 ("maps", "get_multi_maps_list"), ("dnd", "get_dnd_timer")):
                try:
                    result = await self.client.call(method)
                    if isinstance(result, dict):
                        metadata[name] = result
                except LocalError:
                    _LOGGER.debug("Optional local RPC unavailable: %s", method)
            self._metadata = metadata
            self._metadata_at = time.monotonic()
        return {"status": status, **self._metadata}

    async def command(self, method, params=None, *, refresh_metadata=False):
        try:
            await self.client.call(method, params)
        except LocalError as exc:
            raise HomeAssistantError(f"Local Roborock command failed: {exc}") from exc
        if refresh_metadata:
            self._metadata_at = 0
        await self.async_request_refresh()
