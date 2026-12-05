"""Select platform for the Sunshine integration."""

from aiosunshine import (
    SunshineAppRunningError,
    SunshineCertificateMismatchError,
    SunshineClientNotAuthorizedError,
    SunshineError,
)
from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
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
    """Set up the Sunshine app select."""
    coordinator = entry.runtime_data.coordinator
    # Only a paired client can launch apps.
    if coordinator.paired:
        async_add_entities([SunshineAppSelect(coordinator)])


class SunshineAppSelect(SunshineEntity, SelectEntity):
    """Shows the running app and launches the selected app."""

    _attr_translation_key = "app"

    def __init__(self, coordinator: SunshineCoordinator) -> None:
        """Initialize the select."""
        super().__init__(coordinator, "app")

    @property
    def options(self) -> list[str]:
        """Return the names of the apps."""
        return [app.name for app in self.coordinator.apps]

    @property
    def current_option(self) -> str | None:
        """Return the name of the running app."""
        if (app := self.coordinator.data.current_app) is None:
            return None
        return app.name

    async def async_select_option(self, option: str) -> None:
        """Launch the app."""
        # The Web UI app list does not need the pairing. A launch then reaches
        # Sunshine also when Sunshine blocks Home Assistant, and the error can
        # explain that its access is turned off.
        app = next(app for app in self.coordinator.apps if app.name == option)
        try:
            await self.coordinator.client.launch_app(app.id)
        except SunshineClientNotAuthorizedError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key=self._not_authorized_reason(),
            ) from err
        except SunshineCertificateMismatchError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="certificate_changed"
            ) from err
        except SunshineAppRunningError as err:
            # Sunshine launches only when no app runs. Do not close the
            # running app first, because someone can play it.
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="app_running"
            ) from err
        except SunshineError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="launch_failed",
                translation_placeholders={"app": option},
            ) from err
        await self.coordinator.async_request_refresh()

    def _not_authorized_reason(self) -> str:
        # Sunshine rejects a blocked client and an unpaired client the same
        # way. Only the client list tells them apart.
        uuid = self.coordinator.config_entry.data.get(CONF_CLIENT_UUID)
        client = self.coordinator.data.clients.get(uuid) if uuid else None
        if client is not None and not client.enabled:
            return "access_turned_off"
        return "not_paired"
