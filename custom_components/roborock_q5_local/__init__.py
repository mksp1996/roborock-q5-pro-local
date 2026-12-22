"""Local integration entry point."""
from homeassistant.const import CONF_HOST, Platform

from .const import CONF_LOCAL_KEY
from .coordinator import RoborockCoordinator
from .protocol import LocalClient

PLATFORMS = [Platform.VACUUM, Platform.SENSOR, Platform.SWITCH, Platform.SELECT]


async def async_setup_entry(hass, entry):
    client = LocalClient(entry.data[CONF_HOST], entry.data[CONF_LOCAL_KEY])
    coordinator = RoborockCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass, entry):
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
