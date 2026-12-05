"""Update platform for the Sunshine integration."""

from homeassistant.components.update import UpdateEntity, UpdateEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import (
    SunshineConfigEntry,
    SunshineCoordinator,
    SunshineUpdateCoordinator,
)
from .entity import SunshineEntity

# The coordinators do all updates.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SunshineConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Sunshine update entity."""
    async_add_entities(
        [
            SunshineUpdateEntity(
                entry.runtime_data.coordinator,
                entry.runtime_data.update_coordinator,
            )
        ]
    )


class SunshineUpdateEntity(SunshineEntity, UpdateEntity):
    """Shows if a newer Sunshine release is available on GitHub."""

    _attr_supported_features = UpdateEntityFeature.RELEASE_NOTES
    _attr_title = "Sunshine"
    _attr_translation_key = "update"

    def __init__(
        self,
        coordinator: SunshineCoordinator,
        update_coordinator: SunshineUpdateCoordinator,
    ) -> None:
        """Initialize the update entity."""
        super().__init__(coordinator, "update")
        self.update_coordinator = update_coordinator

    async def async_added_to_hass(self) -> None:
        """Listen to the update coordinator too."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self.update_coordinator.async_add_listener(self._handle_coordinator_update)
        )

    @property
    def available(self) -> bool:
        """Return if the host and the update check are available."""
        return super().available and self.update_coordinator.last_update_success

    @property
    def installed_version(self) -> str:
        """Return the installed Sunshine version."""
        return self.update_coordinator.data.system_info.version

    @property
    def latest_version(self) -> str:
        """Return the latest Sunshine release."""
        return self.update_coordinator.data.latest_release.version

    @property
    def release_url(self) -> str:
        """Return the URL of the latest release."""
        return self.update_coordinator.data.latest_release.url

    async def async_release_notes(self) -> str | None:
        """Return the release notes of the latest release."""
        return self.update_coordinator.data.latest_release.notes
