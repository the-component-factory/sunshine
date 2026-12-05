"""Data update coordinator for the Sunshine integration."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import timedelta

from aiosunshine import (
    App,
    PairedClient,
    PendingPairing,
    Release,
    ServerInfo,
    SunshineAuthenticationError,
    SunshineCertificateMismatchError,
    SunshineClient,
    SunshineClientNotAuthorizedError,
    SunshineError,
    SystemInfo,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import device_registry as dr, issue_registry as ir
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_CLIENT_CERTIFICATE,
    CONF_CLIENT_UUID,
    CONF_MAC,
    DOMAIN,
    ISSUE_PAIRING,
    LOGGER,
)

type SunshineConfigEntry = ConfigEntry[SunshineRuntimeData]


@dataclass(frozen=True)
class SunshineRuntimeData:
    """Runtime data of a Sunshine config entry."""

    coordinator: SunshineCoordinator
    update_coordinator: SunshineUpdateCoordinator


@dataclass(frozen=True)
class SunshineData:
    """Data from the Sunshine host."""

    server_info: ServerInfo
    clients: dict[str, PairedClient]
    current_app: App | None
    pending_pairings: dict[str, PendingPairing]


class SunshineCoordinator(DataUpdateCoordinator[SunshineData]):
    """Poll the Sunshine server state."""

    config_entry: SunshineConfigEntry
    system_info: SystemInfo
    apps: list[App]
    # None marks an ID that is still unknown after a fetch of the apps.
    _apps_by_id: dict[int, App | None]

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
        self.paired = CONF_CLIENT_CERTIFICATE in entry.data

    async def _async_setup(self) -> None:
        try:
            self.system_info = await self.client.get_system_info()
            await self._async_fetch_apps()
            if self.paired:
                await self._async_check_pairing()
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
            pending_pairings = await self.client.get_pending_pairings()
            app_id = server_info.current_app_id
            # A new name or cover gives an app a new ID.
            if server_info.streaming and app_id not in self._apps_by_id:
                await self._async_fetch_apps()
                # Remember a miss, so that the next polls do not fetch the apps again.
                self._apps_by_id.setdefault(app_id, None)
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
            current_app=self._current_app(server_info),
            pending_pairings={pairing.id: pairing for pairing in pending_pairings},
        )

    async def _async_check_pairing(self) -> None:
        # Sunshine sends the MAC address only to a paired client. Store it, so
        # the device keeps its MAC connection while the host is off.
        try:
            server_info = await self.client.get_paired_server_info()
        except SunshineClientNotAuthorizedError:
            # The first refresh fetches the client list after this setup step,
            # so fetch it here to tell a lost pairing from turned off access.
            clients = await self.client.get_paired_clients()
            if not self.access_turned_off({client.uuid: client for client in clients}):
                self.async_create_pairing_issue("not_paired")
            return
        except SunshineCertificateMismatchError:
            self.async_create_pairing_issue("certificate_changed")
            return
        except SunshineError as err:
            LOGGER.debug("Could not fetch the paired server info: %s", err)
            return
        self.async_delete_pairing_issue()
        mac_address = server_info.mac_address
        if mac_address and mac_address != self.config_entry.data.get(CONF_MAC):
            self.hass.config_entries.async_update_entry(
                self.config_entry,
                data={**self.config_entry.data, CONF_MAC: mac_address},
            )

    def access_turned_off(self, clients: Mapping[str, PairedClient]) -> bool:
        """Return if the user turned off the access of Home Assistant.

        Sunshine rejects a blocked client and an unpaired client the same way.
        Only the client list tells them apart.
        """
        uuid = self.config_entry.data.get(CONF_CLIENT_UUID)
        client = clients.get(uuid) if uuid else None
        return client is not None and not client.enabled

    def async_create_pairing_issue(self, translation_key: str) -> None:
        """Create the repair issue that pairs Home Assistant again."""
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            # The fix flow reads the entry ID from the issue ID.
            f"{ISSUE_PAIRING}_{self.config_entry.entry_id}",
            config_entry_id=self.config_entry.entry_id,
            is_fixable=True,
            severity=ir.IssueSeverity.ERROR,
            translation_key=translation_key,
            translation_placeholders={"name": self.config_entry.title},
        )

    def async_delete_pairing_issue(self) -> None:
        """Delete the repair issue after the pairing worked."""
        ir.async_delete_issue(
            self.hass, DOMAIN, f"{ISSUE_PAIRING}_{self.config_entry.entry_id}"
        )

    async def async_refresh_apps(self) -> None:
        """Fetch the apps again and update the current app.

        Call this when Sunshine reports that the app list changed.
        """
        await self._async_fetch_apps()
        self.async_set_updated_data(
            replace(self.data, current_app=self._current_app(self.data.server_info))
        )

    async def _async_fetch_apps(self) -> None:
        self.apps = await self.client.get_apps()
        self._apps_by_id = {app.id: app for app in self.apps}

    def _current_app(self, server_info: ServerInfo) -> App | None:
        if not server_info.streaming:
            return None
        return self._apps_by_id.get(server_info.current_app_id)


@dataclass(frozen=True)
class SunshineUpdateData:
    """Installed and latest version of Sunshine."""

    system_info: SystemInfo
    latest_release: Release


class SunshineUpdateCoordinator(DataUpdateCoordinator[SunshineUpdateData]):
    """Poll the installed version and the latest release of Sunshine."""

    config_entry: SunshineConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: SunshineConfigEntry, client: SunshineClient
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_update",
            # GitHub allows 60 unauthenticated requests per hour for each IP
            # address. One request every 3 hours for each host stays far below it.
            update_interval=timedelta(hours=3),
        )
        self.client = client

    async def _async_update_data(self) -> SunshineUpdateData:
        try:
            system_info = await self.client.get_system_info()
        except SunshineError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN, translation_key="update_failed"
            ) from err
        try:
            latest_release = await self.client.get_latest_release()
        except SunshineError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN, translation_key="latest_release_failed"
            ) from err
        # The entities set the device version only at setup. This keeps it
        # correct after the user updates Sunshine.
        device_registry = dr.async_get(self.hass)
        for device in dr.async_entries_for_config_entry(
            device_registry, self.config_entry.entry_id
        ):
            device_registry.async_update_device(
                device.id, sw_version=system_info.version
            )
        return SunshineUpdateData(
            system_info=system_info, latest_release=latest_release
        )
