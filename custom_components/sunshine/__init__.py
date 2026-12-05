"""The Sunshine integration."""

from collections.abc import Mapping
from typing import Any

from aiosunshine import SunshineClient
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_USERNAME,
    Platform,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .coordinator import SunshineConfigEntry, SunshineCoordinator

PLATFORMS = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.SENSOR, Platform.SWITCH]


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


async def async_setup_entry(hass: HomeAssistant, entry: SunshineConfigEntry) -> bool:
    """Set up Sunshine from a config entry."""
    coordinator = SunshineCoordinator(hass, entry, create_client(hass, entry.data))
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SunshineConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
