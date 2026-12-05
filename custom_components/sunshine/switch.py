"""Switch platform for the Sunshine integration."""

from typing import Any

from aiosunshine import SunshineError
from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_CLIENT_UUID, DOMAIN
from .coordinator import SunshineConfigEntry, SunshineCoordinator
from .entity import SunshineEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SunshineConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up a switch for each paired Moonlight client."""
    coordinator = entry.runtime_data.coordinator
    known_clients: set[str] = set()

    @callback
    def _async_update_clients() -> None:
        current_clients = set(coordinator.data.clients)

        if new_clients := current_clients - known_clients:
            known_clients.update(new_clients)
            async_add_entities(
                SunshineClientSwitch(coordinator, uuid) for uuid in new_clients
            )

        # Unpaired clients do not come back with the same UUID.
        if removed_clients := known_clients - current_clients:
            known_clients.difference_update(removed_clients)
            entity_registry = er.async_get(hass)
            for uuid in removed_clients:
                if entity_id := entity_registry.async_get_entity_id(
                    Platform.SWITCH, DOMAIN, client_unique_id(entry.unique_id, uuid)
                ):
                    entity_registry.async_remove(entity_id)

    _async_update_clients()
    entry.async_on_unload(coordinator.async_add_listener(_async_update_clients))


def client_unique_id(entry_unique_id: str | None, uuid: str) -> str:
    """Return the unique ID of the switch for a client."""
    return f"{entry_unique_id}_client_{uuid}"


class SunshineClientSwitch(SunshineEntity, SwitchEntity):
    """Allows or blocks a paired Moonlight client."""

    _attr_translation_key = "client_access"

    def __init__(self, coordinator: SunshineCoordinator, uuid: str) -> None:
        """Initialize the switch."""
        super().__init__(coordinator, f"client_{uuid}")
        self._uuid = uuid
        self._attr_translation_placeholders = {
            "name": coordinator.data.clients[uuid].name
        }
        # The client of Home Assistant itself is a setting of the integration.
        if uuid == coordinator.config_entry.data.get(CONF_CLIENT_UUID):
            self._attr_entity_category = EntityCategory.CONFIG

    @property
    def available(self) -> bool:
        """Return if the client is still paired."""
        return super().available and self._uuid in self.coordinator.data.clients

    @property
    def is_on(self) -> bool:
        """Return true if the client is allowed to stream."""
        return self.coordinator.data.clients[self._uuid].enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Allow the client to stream."""
        await self._async_set_enabled(enabled=True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Block the client and end its stream."""
        await self._async_set_enabled(enabled=False)

    async def _async_set_enabled(self, *, enabled: bool) -> None:
        try:
            await self.coordinator.client.set_client_enabled(
                self._uuid, enabled=enabled
            )
        except SunshineError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="command_failed"
            ) from err
        await self.coordinator.async_request_refresh()
