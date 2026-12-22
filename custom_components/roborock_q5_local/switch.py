"""Do-not-disturb switch, preserving the existing schedule."""
from homeassistant.components.switch import SwitchEntity
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import EntityCategory

from .entity import RoborockEntity
from .protocol import LocalError


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([DndSwitch(entry.runtime_data, entry)])


class DndSwitch(RoborockEntity, SwitchEntity):
    _attr_translation_key = "dnd"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:bell-off"

    def __init__(self, coordinator, entry):
        super().__init__(coordinator, entry, "dnd")

    @property
    def is_on(self):
        value = self.coordinator.data.get("dnd", {}).get("enabled")
        return bool(value) if value in (0, 1) else None

    @property
    def available(self):
        return super().available and self.is_on is not None

    async def async_turn_off(self, **kwargs):
        await self.coordinator.command("close_dnd_timer", refresh_metadata=True)

    async def async_turn_on(self, **kwargs):
        try:
            schedule = await self.coordinator.client.call("get_dnd_timer")
        except LocalError as exc:
            raise HomeAssistantError("Existing DND schedule could not be read") from exc
        fields = ("start_hour", "start_minute", "end_hour", "end_minute")
        if not isinstance(schedule, dict) or any(type(schedule.get(x)) is not int for x in fields):
            raise HomeAssistantError("No valid DND schedule found. Set the schedule in the robot app first.")
        await self.coordinator.command("set_dnd_timer", [schedule[x] for x in fields], refresh_metadata=True)
