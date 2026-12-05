"""Data update coordinator for the Sunshine integration."""

from dataclasses import dataclass
from datetime import timedelta

from aiosunshine import (
    App,
    PairedClient,
    ServerInfo,
    SunshineAuthenticationError,
    SunshineClient,
    SunshineError,
    SystemInfo,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN, LOGGER

type SunshineConfigEntry = ConfigEntry[SunshineCoordinator]


@dataclass(frozen=True)
class SunshineData:
    """Data from the Sunshine host."""

    server_info: ServerInfo
    clients: dict[str, PairedClient]
    current_app: str | None


class SunshineCoordinator(DataUpdateCoordinator[SunshineData]):
    """Poll the Sunshine server state."""

    config_entry: SunshineConfigEntry
    system_info: SystemInfo
    apps: list[App]
    # None marks an ID that is still unknown after a fetch of the apps.
    _app_names: dict[int, str | None]

    def __init__(
        self, hass: HomeAssistant, entry: SunshineConfigEntry, client: SunshineClient
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=10),
        )
        self.client = client

    async def _async_setup(self) -> None:
        try:
            self.system_info = await self.client.get_system_info()
            await self._async_fetch_apps()
        except SunshineAuthenticationError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="invalid_auth"
            ) from err
        except SunshineError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN, translation_key="update_failed"
            ) from err

    async def _async_update_data(self) -> SunshineData:
        try:
            server_info = await self.client.get_server_info()
            clients = await self.client.get_paired_clients()
            app_id = server_info.current_app_id
            # A new name or cover gives an app a new ID.
            if server_info.streaming and app_id not in self._app_names:
                await self._async_fetch_apps()
                # Remember a miss, so that the next polls do not fetch the apps again.
                self._app_names.setdefault(app_id, None)
        except SunshineAuthenticationError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="invalid_auth"
            ) from err
        except SunshineError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN, translation_key="update_failed"
            ) from err
        return SunshineData(
            server_info=server_info,
            clients={client.uuid: client for client in clients},
            current_app=self._app_names.get(app_id) if server_info.streaming else None,
        )

    async def _async_fetch_apps(self) -> None:
        self.apps = await self.client.get_apps()
        self._app_names = {app.id: app.name for app in self.apps}
