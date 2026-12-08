"""Base entity for the Sunshine integration."""

from homeassistant.helpers.device_registry import (
    CONNECTION_NETWORK_MAC,
    DeviceInfo,
    format_mac,
)
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_MAC, DOMAIN
from .coordinator import SunshineCoordinator


class SunshineEntity(CoordinatorEntity[SunshineCoordinator]):
    """Base class for Sunshine entities."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: SunshineCoordinator, key: str) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        unique_id = coordinator.config_entry.unique_id
        # Every config flow step sets the unique ID before it creates the entry.
        assert unique_id is not None  # noqa: S101
        self._attr_unique_id = f"{unique_id}_{key}"
        mac_address = coordinator.config_entry.data.get(CONF_MAC)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, unique_id)},
            connections=(
                {(CONNECTION_NETWORK_MAC, format_mac(mac_address))}
                if mac_address
                else set()
            ),
            name=coordinator.data.server_info.hostname,
            manufacturer="LizardByte",
            model="Sunshine",
            sw_version=coordinator.system_info.version,
            configuration_url=str(coordinator.client.web_ui_url),
        )
