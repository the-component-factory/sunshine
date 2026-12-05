"""Diagnostics support for the Sunshine integration."""

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant

from .coordinator import SunshineConfigEntry

TO_REDACT = {CONF_PASSWORD, CONF_USERNAME}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: SunshineConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data.coordinator
    update_data = entry.runtime_data.update_coordinator.data
    return {
        "entry_data": async_redact_data(entry.data, TO_REDACT),
        "system_info": asdict(coordinator.system_info),
        "server_info": asdict(coordinator.data.server_info),
        "clients": [asdict(client) for client in coordinator.data.clients.values()],
        "apps": [asdict(app) for app in coordinator.apps],
        "update": asdict(update_data) if update_data is not None else None,
        "pending_pairings": [
            asdict(pairing) for pairing in coordinator.data.pending_pairings.values()
        ],
    }
