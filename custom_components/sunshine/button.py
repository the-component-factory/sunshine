"""Button platform for the Sunshine integration."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from aiosunshine import SunshineClient, SunshineError
from homeassistant.components.button import (
    ButtonDeviceClass,
    ButtonEntity,
    ButtonEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .coordinator import SunshineConfigEntry, SunshineCoordinator
from .entity import SunshineEntity

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class SunshineButtonEntityDescription(ButtonEntityDescription):
    """Describes a Sunshine button."""

    press_fn: Callable[[SunshineClient], Awaitable[None]]


BUTTONS: tuple[SunshineButtonEntityDescription, ...] = (
    SunshineButtonEntityDescription(
        key="close_app",
        translation_key="close_app",
        press_fn=lambda client: client.close_app(),
    ),
    SunshineButtonEntityDescription(
        key="restart",
        device_class=ButtonDeviceClass.RESTART,
        entity_category=EntityCategory.CONFIG,
        press_fn=lambda client: client.restart(),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SunshineConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Sunshine buttons."""
    async_add_entities(
        SunshineButton(entry.runtime_data.coordinator, description)
        for description in BUTTONS
    )


class SunshineButton(SunshineEntity, ButtonEntity):
    """A Sunshine button."""

    entity_description: SunshineButtonEntityDescription

    def __init__(
        self,
        coordinator: SunshineCoordinator,
        description: SunshineButtonEntityDescription,
    ) -> None:
        """Initialize the button."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    async def async_press(self) -> None:
        """Press the button."""
        try:
            await self.entity_description.press_fn(self.coordinator.client)
        except SunshineError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="command_failed"
            ) from err
        await self.coordinator.async_request_refresh()
