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
    async_add_entities([SunshineStreamingBinarySensor(entry.runtime_data)])


class SunshineStreamingBinarySensor(SunshineEntity, BinarySensorEntity):
    """Shows if an app is streaming."""

    _attr_device_class = BinarySensorDeviceClass.RUNNING
    _attr_translation_key = "streaming"

    def __init__(self, coordinator: SunshineCoordinator) -> None:
        """Initialize the binary sensor."""
        super().__init__(coordinator, "streaming")

    @property
    def is_on(self) -> bool:
        """Return true if an app is streaming."""
        return self.coordinator.data.streaming
