"""Select one saved floor map; map image is not fetched."""
from homeassistant.components.select import SelectEntity
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import EntityCategory

from .entity import RoborockEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([MapSelect(entry.runtime_data, entry)])


class MapSelect(RoborockEntity, SelectEntity):
    _attr_translation_key = "selected_map"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:map"

    def __init__(self, coordinator, entry):
        super().__init__(coordinator, entry, "selected_map")

    @property
    def maps(self):
        items = self.coordinator.data.get("maps", {}).get("map_info", [])
        if not isinstance(items, list):
            return {}
        return {f"Map {item['mapFlag']}" + (f" – {item['name']}" if item.get("name") else ""): item["mapFlag"]
                for item in items if isinstance(item, dict) and type(item.get("mapFlag")) is int}

    @property
    def options(self):
        return list(self.maps)

    @property
    def current_option(self):
        status = self.status.get("map_status")
        if type(status) is not int:
            return None
        flag = status >> 2
        return next((name for name, value in self.maps.items() if value == flag), None)

    @property
    def available(self):
        return super().available and bool(self.maps)

    async def async_select_option(self, option):
        if option not in self.maps:
            raise HomeAssistantError("Unknown saved map")
        if self.status.get("state") not in (3, 8, 100):
            raise HomeAssistantError("Select maps only when idle or docked")
        await self.coordinator.command("load_multi_map", [self.maps[option]], refresh_metadata=True)
