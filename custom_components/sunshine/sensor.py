"""Sensor platform for the Sunshine integration."""

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SunshineConfigEntry, SunshineCoordinator
from .entity import SunshineEntity

# The coordinator does all updates.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SunshineConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Sunshine sensors."""
    async_add_entities([SunshineCurrentAppSensor(entry.runtime_data.coordinator)])


class SunshineCurrentAppSensor(SunshineEntity, SensorEntity):
    """Shows the name of the app that Sunshine runs."""

    _attr_translation_key = "current_app"

    def __init__(self, coordinator: SunshineCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, "current_app")

    @property
    def native_value(self) -> str | None:
        """Return the name of the running app."""
        if (app := self.coordinator.data.current_app) is None:
            return None
        return app.name
