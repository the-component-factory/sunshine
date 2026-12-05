"""Data update coordinator for the Sunshine integration."""

from dataclasses import dataclass
from datetime import timedelta

from aiosunshine import (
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


class SunshineCoordinator(DataUpdateCoordinator[SunshineData]):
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
        )
