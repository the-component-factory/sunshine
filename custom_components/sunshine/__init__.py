"""The Sunshine integration."""

from collections.abc import Mapping
from typing import Any

from aiosunshine import ClientIdentity, SunshineClient, SunshineError
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_USERNAME,
    Platform,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .const import (
    CONF_CLIENT_CERTIFICATE,
    CONF_CLIENT_PRIVATE_KEY,
    CONF_CLIENT_UNIQUE_ID,
    CONF_CLIENT_UUID,
    CONF_SERVER_CERTIFICATE,
    DOMAIN,
    LOGGER,
)
from .coordinator import (
    SunshineConfigEntry,
    SunshineCoordinator,
    SunshineRuntimeData,
    SunshineUpdateCoordinator,
)
from .services import async_setup_services

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.EVENT,
    Platform.IMAGE,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.UPDATE,
]

CONFIG_SCHEMA = cv.empty_config_schema(DOMAIN)


def create_client(hass: HomeAssistant, data: Mapping[str, Any]) -> SunshineClient:
    """Create a Sunshine client from config entry data."""
    return SunshineClient(
        data[CONF_HOST],
        data.get(CONF_USERNAME),
        data.get(CONF_PASSWORD),
        session=async_get_clientsession(hass),
        gamestream_port=data[CONF_PORT],
        web_ui_port=data[CONF_PORT] + 1,
    )


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the Sunshine actions."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: SunshineConfigEntry) -> bool:
    """Set up Sunshine from a config entry."""
    client = create_client(hass, entry.data)
    # Entries of a Sunshine version that cannot pair have no pairing data.
    if CONF_CLIENT_CERTIFICATE in entry.data:
        client.set_identity(
            ClientIdentity(
                unique_id=entry.data[CONF_CLIENT_UNIQUE_ID],
                certificate_pem=entry.data[CONF_CLIENT_CERTIFICATE],
                private_key_pem=entry.data[CONF_CLIENT_PRIVATE_KEY],
            ),
            entry.data[CONF_SERVER_CERTIFICATE],
        )
    coordinator = SunshineCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    update_coordinator = SunshineUpdateCoordinator(hass, entry, client)
    # The update check is optional. A GitHub failure must not stop the setup,
    # so a failed refresh only makes the update entity unavailable.
    await update_coordinator.async_refresh()
    entry.runtime_data = SunshineRuntimeData(coordinator, update_coordinator)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SunshineConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: SunshineConfigEntry) -> None:
    """Unpair Home Assistant from Sunshine when the entry is removed."""
    if not (client_uuid := entry.data.get(CONF_CLIENT_UUID)):
        return
    client = create_client(hass, entry.data)
    # Sunshine can be offline or the client can be unpaired already. The
    # removal must still succeed, so the user can unpair by hand.
    try:
        await client.unpair_client(client_uuid)
    except SunshineError as err:
        LOGGER.warning(
            "Could not unpair Home Assistant from Sunshine on %s: %s",
            entry.data[CONF_HOST],
            err,
        )
