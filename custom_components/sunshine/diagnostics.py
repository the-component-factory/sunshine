"""Diagnostics support for the Sunshine integration."""

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant

from .const import (
    CONF_CLIENT_CERTIFICATE,
    CONF_CLIENT_PRIVATE_KEY,
    CONF_CLIENT_UNIQUE_ID,
    CONF_MAC,
    CONF_SERVER_CERTIFICATE,
)
from .coordinator import SunshineConfigEntry

TO_REDACT = {
    CONF_CLIENT_CERTIFICATE,
    CONF_CLIENT_PRIVATE_KEY,
    CONF_CLIENT_UNIQUE_ID,
    CONF_MAC,
    CONF_PASSWORD,
    CONF_SERVER_CERTIFICATE,
    CONF_USERNAME,
    "mac_address",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: SunshineConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data.coordinator
    update_data = entry.runtime_data.update_coordinator.data
    return {
        "entry_data": async_redact_data(entry.data, TO_REDACT),
        "system_info": asdict(coordinator.system_info),
        "server_info": async_redact_data(
            asdict(coordinator.data.server_info), TO_REDACT
        ),
        "clients": [asdict(client) for client in coordinator.data.clients.values()],
        "apps": [asdict(app) for app in coordinator.apps],
        "paired_apps": [asdict(app) for app in coordinator.data.paired_apps],
        "update": asdict(update_data) if update_data is not None else None,
        "pending_pairings": [
            asdict(pairing) for pairing in coordinator.data.pending_pairings.values()
        ],
    }
