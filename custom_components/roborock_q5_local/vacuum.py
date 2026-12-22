"""Home Assistant vacuum control using only local RPCs."""
from homeassistant.components.vacuum import StateVacuumEntity, VacuumActivity, VacuumEntityFeature
from homeassistant.exceptions import HomeAssistantError

from .const import FAN_SPEEDS
from .entity import RoborockEntity

ACTIVITIES = {
    2: VacuumActivity.IDLE, 3: VacuumActivity.IDLE, 5: VacuumActivity.CLEANING,
    6: VacuumActivity.RETURNING, 8: VacuumActivity.DOCKED, 9: VacuumActivity.ERROR,
    10: VacuumActivity.PAUSED, 11: VacuumActivity.CLEANING, 12: VacuumActivity.ERROR,
    15: VacuumActivity.RETURNING, 17: VacuumActivity.CLEANING,
    18: VacuumActivity.CLEANING, 22: VacuumActivity.DOCKED, 100: VacuumActivity.DOCKED,
}


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([RoborockVacuum(entry.runtime_data, entry)])


class RoborockVacuum(RoborockEntity, StateVacuumEntity):
    _attr_name = None
    _attr_supported_features = (
        VacuumEntityFeature.STATE | VacuumEntityFeature.START | VacuumEntityFeature.PAUSE | VacuumEntityFeature.STOP
        | VacuumEntityFeature.RETURN_HOME | VacuumEntityFeature.FAN_SPEED
        | VacuumEntityFeature.LOCATE | VacuumEntityFeature.CLEAN_SPOT
        | VacuumEntityFeature.SEND_COMMAND
    )
    _attr_fan_speed_list = list(FAN_SPEEDS)

    def __init__(self, coordinator, entry):
        super().__init__(coordinator, entry, "vacuum")

    @property
    def activity(self):
        if self.status.get("error_code", 0):
            return VacuumActivity.ERROR
        return ACTIVITIES.get(self.status.get("state"))

    @property
    def fan_speed(self):
        return next((name for name, code in FAN_SPEEDS.items()
                     if code == self.status.get("fan_power")), None)

    async def async_start(self):
        await self.coordinator.command("app_start")

    async def async_pause(self):
        await self.coordinator.command("app_pause")

    async def async_stop(self, **kwargs):
        await self.coordinator.command("app_stop")

    async def async_return_to_base(self, **kwargs):
        await self.coordinator.command("app_charge")

    async def async_locate(self, **kwargs):
        await self.coordinator.command("find_me")

    async def async_clean_spot(self, **kwargs):
        await self.coordinator.command("app_spot")

    async def async_set_fan_speed(self, fan_speed, **kwargs):
        if fan_speed not in FAN_SPEEDS:
            raise HomeAssistantError("Unknown fan speed")
        await self.coordinator.command("set_custom_mode", [FAN_SPEEDS[fan_speed]])

    async def async_send_command(self, command, params=None, **kwargs):
        # Deliberately allow only documented cleaning controls, not arbitrary
        # configuration, maintenance or firmware commands.
        if command not in {"app_segment_clean", "app_zoned_clean", "app_goto_target"}:
            raise HomeAssistantError("Unsupported local command")
        await self.coordinator.command(command, params)
