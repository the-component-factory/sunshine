"""Tests for the Sunshine image."""

from collections.abc import Generator
from dataclasses import replace
from datetime import timedelta
from http import HTTPStatus
from unittest.mock import AsyncMock, patch

from aiosunshine import (
    App,
    ServerInfo,
    SunshineAppChangedError,
    SunshineConnectionError,
    SunshineError,
)
from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
    snapshot_platform,
)
from pytest_homeassistant.typing import ClientSessionGenerator
from syrupy.assertion import SnapshotAssertion

from . import setup_integration
from .conftest import COVER, UNIQUE_ID

ENTITY_ID = "image.gaming_pc_current_app_cover"
SENSOR_ENTITY_ID = "sensor.gaming_pc_current_app"
STEAM_BIG_PICTURE_ID = 881448767
DESKTOP_ID = 1520446137


@pytest.fixture(autouse=True)
def mock_getrandbits() -> Generator[None]:
    """Mock the image access token, which is random."""
    with patch(
        "homeassistant.components.image.entity.SystemRandom.getrandbits",
        return_value=1,
    ):
        yield


def _server_info(current_app_id: int) -> ServerInfo:
    return ServerInfo(
        unique_id=UNIQUE_ID,
        hostname="gaming-pc",
        current_app_id=current_app_id,
        https_port=47984,
        is_sunshine=True,
    )


def _app(name: str, app_id: int, index: int) -> App:
    return App(name=name, id=app_id, index=index, has_cover=True, id_uses_index=False)


COVER_APP = _app("Steam Big Picture", STEAM_BIG_PICTURE_ID, 1)
NO_COVER_APP = replace(COVER_APP, has_cover=False)


async def _poll(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    freezer.tick(timedelta(seconds=10))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def _fetch_image(
    hass_client: ClientSessionGenerator,
) -> tuple[HTTPStatus, bytes]:
    client = await hass_client()
    resp = await client.get(f"/api/image_proxy/{ENTITY_ID}")
    return HTTPStatus(resp.status), await resp.read()


@pytest.mark.freeze_time("2026-12-05 12:00:00+00:00")
@pytest.mark.usefixtures("mock_sunshine_client")
async def test_entities(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
) -> None:
    """Test the image entities."""
    with patch("custom_components.sunshine.PLATFORMS", [Platform.IMAGE]):
        await setup_integration(hass, mock_config_entry)
    await snapshot_platform(hass, entity_registry, snapshot, mock_config_entry.entry_id)


async def test_cover(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
) -> None:
    """Test that the image serves the cached cover of the running app."""
    await setup_integration(hass, mock_config_entry)

    client = await hass_client()
    for _ in range(2):
        resp = await client.get(f"/api/image_proxy/{ENTITY_ID}")
        assert resp.status == HTTPStatus.OK
        assert resp.content_type == "image/png"
        assert await resp.read() == COVER

    mock_sunshine_client.get_cover.assert_awaited_once_with(
        _app("Steam Big Picture", STEAM_BIG_PICTURE_ID, 1)
    )


@pytest.mark.parametrize(
    ("current_app_id", "steam_big_picture"),
    [
        pytest.param(STEAM_BIG_PICTURE_ID, NO_COVER_APP, id="default_image"),
        pytest.param(0, COVER_APP, id="no_app"),
        pytest.param(1234, COVER_APP, id="unknown_app"),
    ],
)
async def test_unavailable_without_cover(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    freezer: FrozenDateTimeFactory,
    current_app_id: int,
    steam_big_picture: App,
) -> None:
    """Test that the image is unavailable until an app with a cover runs."""
    mock_sunshine_client.get_server_info.return_value = _server_info(current_app_id)
    mock_sunshine_client.get_apps.return_value = [
        _app("Desktop", DESKTOP_ID, 0),
        steam_big_picture,
    ]
    mock_sunshine_client.get_cover.return_value = None
    await setup_integration(hass, mock_config_entry)

    assert hass.states.get(ENTITY_ID).state == STATE_UNAVAILABLE
    status, _ = await _fetch_image(hass_client)
    assert status == HTTPStatus.INTERNAL_SERVER_ERROR

    mock_sunshine_client.get_server_info.return_value = _server_info(DESKTOP_ID)
    mock_sunshine_client.get_cover.return_value = b"desktop"
    await _poll(hass, freezer)

    assert hass.states.get(ENTITY_ID).state != STATE_UNAVAILABLE
    assert await _fetch_image(hass_client) == (HTTPStatus.OK, b"desktop")


async def test_missing_cover(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
) -> None:
    """Test that the image has no content when Sunshine cannot find the cover."""
    mock_sunshine_client.get_cover.return_value = None
    await setup_integration(hass, mock_config_entry)

    status, _ = await _fetch_image(hass_client)

    assert status == HTTPStatus.INTERNAL_SERVER_ERROR
    mock_sunshine_client.get_cover.assert_awaited_once()


async def test_app_change(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test that a new app updates the image and clears the cached cover."""
    await setup_integration(hass, mock_config_entry)
    assert await _fetch_image(hass_client) == (HTTPStatus.OK, COVER)
    state = hass.states.get(ENTITY_ID).state

    # A poll without an app change keeps the image.
    await _poll(hass, freezer)
    assert hass.states.get(ENTITY_ID).state == state

    mock_sunshine_client.get_server_info.return_value = _server_info(DESKTOP_ID)
    mock_sunshine_client.get_cover.return_value = b"desktop"
    await _poll(hass, freezer)

    assert hass.states.get(ENTITY_ID).state != state
    assert await _fetch_image(hass_client) == (HTTPStatus.OK, b"desktop")
    mock_sunshine_client.get_cover.assert_awaited_with(_app("Desktop", DESKTOP_ID, 0))
    assert mock_sunshine_client.get_cover.await_count == 2


async def test_app_list_changed(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
) -> None:
    """Test that a stale app list is fetched again before a retry."""
    await setup_integration(hass, mock_config_entry)
    moved_app = _app("Steam Big Picture", STEAM_BIG_PICTURE_ID, 0)
    mock_sunshine_client.get_apps.return_value = [moved_app]
    mock_sunshine_client.get_cover.side_effect = [SunshineAppChangedError, COVER]

    assert await _fetch_image(hass_client) == (HTTPStatus.OK, COVER)
    assert mock_sunshine_client.get_apps.await_count == 2
    mock_sunshine_client.get_cover.assert_awaited_with(moved_app)


async def test_app_removed(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test that the image and the sensor agree when the running app is gone."""
    await setup_integration(hass, mock_config_entry)
    state = hass.states.get(ENTITY_ID).state
    freezer.tick(timedelta(seconds=1))
    mock_sunshine_client.get_apps.return_value = []
    mock_sunshine_client.get_cover.side_effect = SunshineAppChangedError

    status, _ = await _fetch_image(hass_client)

    assert status == HTTPStatus.INTERNAL_SERVER_ERROR
    assert mock_sunshine_client.get_cover.await_count == 1
    assert hass.states.get(ENTITY_ID).state != state
    assert hass.states.get(SENSOR_ENTITY_ID).state == STATE_UNKNOWN


@pytest.mark.parametrize(
    ("cover_side_effect", "apps_side_effect"),
    [
        pytest.param(SunshineConnectionError, None, id="cover_error"),
        pytest.param(SunshineAppChangedError, SunshineError, id="apps_error"),
        pytest.param(
            [SunshineAppChangedError, SunshineAppChangedError],
            None,
            id="changed_twice",
        ),
    ],
)
async def test_cover_error(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    cover_side_effect: type[SunshineError] | list[type[SunshineError]],
    apps_side_effect: type[SunshineError] | None,
) -> None:
    """Test that a failed fetch serves no image and is not cached."""
    await setup_integration(hass, mock_config_entry)
    mock_sunshine_client.get_cover.side_effect = cover_side_effect
    mock_sunshine_client.get_apps.side_effect = apps_side_effect

    status, _ = await _fetch_image(hass_client)
    assert status == HTTPStatus.INTERNAL_SERVER_ERROR

    mock_sunshine_client.get_cover.side_effect = None
    mock_sunshine_client.get_apps.side_effect = None
    assert await _fetch_image(hass_client) == (HTTPStatus.OK, COVER)


async def test_app_change_during_fetch(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
) -> None:
    """Test that a cover is not cached when the app changes during the fetch."""
    await setup_integration(hass, mock_config_entry)
    coordinator = mock_config_entry.runtime_data.coordinator

    async def _change_app(app: App) -> bytes:
        mock_sunshine_client.get_server_info.return_value = _server_info(DESKTOP_ID)
        await coordinator.async_refresh()
        mock_sunshine_client.get_cover.side_effect = None
        return COVER

    mock_sunshine_client.get_cover.side_effect = _change_app
    mock_sunshine_client.get_cover.return_value = b"desktop"

    assert await _fetch_image(hass_client) == (HTTPStatus.OK, COVER)
    assert await _fetch_image(hass_client) == (HTTPStatus.OK, b"desktop")
    mock_sunshine_client.get_cover.assert_awaited_with(_app("Desktop", DESKTOP_ID, 0))
    assert mock_sunshine_client.get_cover.await_count == 2
