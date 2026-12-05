"""Event platform for the Sunshine integration."""

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SunshineConfigEntry, SunshineCoordinator
from .entity import SunshineEntity

# The coordinator does all updates.
PARALLEL_UPDATES = 0

EVENT_REQUESTED = "requested"
ATTR_ADDRESS = "address"
ATTR_CLIENT_NAME = "client_name"
ATTR_PAIRING_ID = "pairing_id"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SunshineConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Sunshine events."""
    async_add_entities([SunshinePairingRequestEvent(entry.runtime_data.coordinator)])


class SunshinePairingRequestEvent(SunshineEntity, EventEntity):
    """Fires when a Moonlight client asks to pair.

    Each pending request fires once, also when it stays pending for many
    polls.
    """

    _attr_translation_key = "pairing_request"

    def __init__(self, coordinator: SunshineCoordinator) -> None:
        """Initialize the event."""
        super().__init__(coordinator, "pairing_request")
        self._attr_event_types = [EVENT_REQUESTED]
        self._announced: set[str] = set()

    async def async_added_to_hass(self) -> None:
        """Remember the request of the restored event."""
        await super().async_added_to_hass()
        # Do not announce the restored request again after a restart. Other
        # pending requests can be new, for example when Moonlight asked to pair
        # while Home Assistant was down. The next poll announces them, because
        # the entity cannot write its state before it is added.
        if (pairing_id := self.state_attributes.get(ATTR_PAIRING_ID)) is not None:
            self._announced.add(pairing_id)

    @callback
    def _handle_coordinator_update(self) -> None:
        self._async_announce_new_requests()
        super()._handle_coordinator_update()

    @callback
    def _async_announce_new_requests(self) -> None:
        pending = self.coordinator.data.pending_pairings
        for pairing in pending.values():
            if pairing.id in self._announced:
                continue
            self._trigger_event(
                EVENT_REQUESTED,
                {
                    ATTR_CLIENT_NAME: pairing.name,
                    ATTR_ADDRESS: pairing.address,
                    ATTR_PAIRING_ID: pairing.id,
                },
            )
            self.async_write_ha_state()
        self._announced = set(pending)
