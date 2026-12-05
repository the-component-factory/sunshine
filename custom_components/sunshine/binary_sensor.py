"""Binary sensor platform for the Sunshine integration."""

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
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
    """Set up the Sunshine binary sensors."""
    async_add_entities([SunshineAppRunningBinarySensor(entry.runtime_data.coordinator)])


class SunshineAppRunningBinarySensor(SunshineEntity, BinarySensorEntity):
    """Shows if Sunshine runs an app.

    The app keeps running after the Moonlight client disconnects, until it
    quits or is closed. Sunshine does not report if a stream is active.
    """

    _attr_device_class = BinarySensorDeviceClass.RUNNING
    _attr_translation_key = "app_running"

    def __init__(self, coordinator: SunshineCoordinator) -> None:
        """Initialize the binary sensor."""
        super().__init__(coordinator, "app_running")

    @property
    def is_on(self) -> bool:
        """Return true if an app is running."""
        return self.coordinator.data.server_info.streaming
