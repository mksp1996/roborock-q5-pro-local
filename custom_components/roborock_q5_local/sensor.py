"""Battery, cleaning statistics, error code and optional wear counters."""
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription
from homeassistant.const import PERCENTAGE, UnitOfArea, UnitOfTime
from homeassistant.helpers.entity import EntityCategory

from .entity import RoborockEntity

SENSORS = (
    (SensorEntityDescription(key="battery", translation_key="battery",
                             device_class=SensorDeviceClass.BATTERY, native_unit_of_measurement=PERCENTAGE), "status", 1),
    (SensorEntityDescription(key="clean_area", translation_key="clean_area",
                             device_class=SensorDeviceClass.AREA, native_unit_of_measurement=UnitOfArea.SQUARE_METERS), "status", 1_000_000),
    (SensorEntityDescription(key="clean_time", translation_key="clean_time",
                             device_class=SensorDeviceClass.DURATION, native_unit_of_measurement=UnitOfTime.MINUTES), "status", 60),
    (SensorEntityDescription(key="error_code", translation_key="error_code",
                             entity_category=EntityCategory.DIAGNOSTIC), "status", 1),
    (SensorEntityDescription(key="main_brush_work_time", translation_key="main_brush_work_time",
                             device_class=SensorDeviceClass.DURATION, native_unit_of_measurement=UnitOfTime.HOURS,
                             entity_category=EntityCategory.DIAGNOSTIC), "consumables", 3600),
    (SensorEntityDescription(key="side_brush_work_time", translation_key="side_brush_work_time",
                             device_class=SensorDeviceClass.DURATION, native_unit_of_measurement=UnitOfTime.HOURS,
                             entity_category=EntityCategory.DIAGNOSTIC), "consumables", 3600),
    (SensorEntityDescription(key="filter_work_time", translation_key="filter_work_time",
                             device_class=SensorDeviceClass.DURATION, native_unit_of_measurement=UnitOfTime.HOURS,
                             entity_category=EntityCategory.DIAGNOSTIC), "consumables", 3600),
    (SensorEntityDescription(key="sensor_dirty_time", translation_key="sensor_dirty_time",
                             device_class=SensorDeviceClass.DURATION, native_unit_of_measurement=UnitOfTime.HOURS,
                             entity_category=EntityCategory.DIAGNOSTIC), "consumables", 3600),
)


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([RoborockSensor(entry.runtime_data, entry, desc, source, divisor)
                        for desc, source, divisor in SENSORS])


class RoborockSensor(RoborockEntity, SensorEntity):
    def __init__(self, coordinator, entry, desc, source, divisor):
        super().__init__(coordinator, entry, desc.key)
        self.entity_description = desc
        self.source = source
        self.divisor = divisor

    @property
    def native_value(self):
        value = self.coordinator.data.get(self.source, {}).get(self.entity_description.key)
        if type(value) not in (int, float):
            return None
        return value if self.divisor == 1 else round(value / self.divisor, 2)

    @property
    def available(self):
        return super().available and self.native_value is not None
