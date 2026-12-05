"""Image platform for the Sunshine integration."""

from typing import override

from aiosunshine import SunshineAppChangedError, SunshineError
from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import SunshineConfigEntry, SunshineCoordinator
from .entity import SunshineEntity

# The coordinator does all updates.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SunshineConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Sunshine images."""
    async_add_entities([SunshineCurrentAppCoverImage(entry.runtime_data.coordinator)])


class SunshineCurrentAppCoverImage(SunshineEntity, ImageEntity):
    """Shows the cover of the app that Sunshine runs."""

    _attr_translation_key = "current_app_cover"
    # Sunshine serves only PNG covers.
    _attr_content_type = "image/png"

    def __init__(self, coordinator: SunshineCoordinator) -> None:
        """Initialize the image."""
        SunshineEntity.__init__(self, coordinator, "current_app_cover")
        ImageEntity.__init__(self, coordinator.hass)
        self._attr_image_last_updated = dt_util.utcnow()
        self._app_id = self._current_app_id()
        self._cover: bytes | None = None

    def _current_app_id(self) -> int | None:
        if (app := self.coordinator.data.current_app) is None:
            return None
        return app.id

    @property
    @override
    def available(self) -> bool:
        """Return if the running app has a cover."""
        app = self.coordinator.data.current_app
        return super().available and app is not None and app.has_cover

    @callback
    @override
    def _handle_coordinator_update(self) -> None:
        # The app ID depends on the cover, so the cover changes only with the ID.
        if (app_id := self._current_app_id()) != self._app_id:
            self._app_id = app_id
            self._cover = None
            self._attr_image_last_updated = dt_util.utcnow()
        super()._handle_coordinator_update()

    @override
    async def async_image(self) -> bytes | None:
        """Return the cover of the running app."""
        if self._cover is not None:
            return self._cover
        app_id = self._app_id
        cover = await self._async_fetch_cover()
        # A poll can change the app while the fetch runs. Do not keep the
        # cover of the old app for the new one.
        if self._app_id == app_id:
            self._cover = cover
        return cover

    async def _async_fetch_cover(self) -> bytes | None:
        try:
            try:
                return await self._async_get_cover()
            except SunshineAppChangedError:
                # The cached app list is stale. Fetch it again and retry once.
                await self.coordinator.async_refresh_apps()
                return await self._async_get_cover()
        except SunshineError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="cover_failed"
            ) from err

    async def _async_get_cover(self) -> bytes | None:
        if (app := self.coordinator.data.current_app) is None:
            return None
        return await self.coordinator.client.get_cover(app)
