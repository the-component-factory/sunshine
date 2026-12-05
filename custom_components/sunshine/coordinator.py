"""Data update coordinator for the Sunshine integration."""

from datetime import timedelta

from aiosunshine import (
    ServerInfo,
    SunshineAuthenticationError,
    SunshineClient,
    SunshineError,
    SystemInfo,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN, LOGGER

type SunshineConfigEntry = ConfigEntry[SunshineCoordinator]


class SunshineCoordinator(DataUpdateCoordinator[ServerInfo]):
    """Poll the Sunshine server state."""

    config_entry: SunshineConfigEntry
    system_info: SystemInfo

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
        except SunshineAuthenticationError as err:
            raise ConfigEntryError(str(err)) from err
        except SunshineError as err:
            raise UpdateFailed(str(err)) from err

    async def _async_update_data(self) -> ServerInfo:
        try:
            return await self.client.get_server_info()
        except SunshineError as err:
            raise UpdateFailed(str(err)) from err
