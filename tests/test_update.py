"""Tests for the Sunshine update entity."""

from datetime import timedelta
from unittest.mock import AsyncMock, patch

from aiosunshine import Release, SunshineConnectionError, SunshineError, SystemInfo
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.update import ATTR_INSTALLED_VERSION
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
    snapshot_platform,
)
from pytest_homeassistant.typing import WebSocketGenerator
from syrupy.assertion import SnapshotAssertion

from . import setup_integration
from .conftest import UNIQUE_ID

ENTITY_ID = "update.gaming_pc_sunshine_version"
APP_RUNNING_ENTITY_ID = "binary_sensor.gaming_pc_app_running"
UPDATE_INTERVAL = timedelta(hours=3)


@pytest.mark.usefixtures("mock_sunshine_client")
async def test_entities(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
) -> None:
    """Test the update entity."""
    with patch("custom_components.sunshine.PLATFORMS", [Platform.UPDATE]):
        await setup_integration(hass, mock_config_entry)
    await snapshot_platform(hass, entity_registry, snapshot, mock_config_entry.entry_id)


@pytest.mark.usefixtures("mock_sunshine_client")
async def test_release_notes(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    hass_ws_client: WebSocketGenerator,
) -> None:
    """Test that the update entity returns the release notes."""
    await setup_integration(hass, mock_config_entry)

    client = await hass_ws_client(hass)
    await client.send_json_auto_id(
        {"type": "update/release_notes", "entity_id": ENTITY_ID}
    )
    result = await client.receive_json()
    assert (
        result["result"]["release_notes"]
        == "## What's Changed\n- Fix the stream on Wayland."
    )


async def test_sunshine_updated(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    device_registry: dr.DeviceRegistry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test that the entity and the device follow an update of Sunshine."""
    await setup_integration(hass, mock_config_entry)
    assert hass.states.get(ENTITY_ID).state == STATE_ON

    mock_sunshine_client.get_system_info.return_value = SystemInfo(
        version="2026.914.233613", platform="windows"
    )
    freezer.tick(UPDATE_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    state = hass.states.get(ENTITY_ID)
    assert state.state == STATE_OFF
    assert state.attributes[ATTR_INSTALLED_VERSION] == "2026.914.233613"
    device = device_registry.async_get_device_by_identifier(
        ("sunshine", UNIQUE_ID), mock_config_entry.entry_id
    )
    assert device.sw_version == "2026.914.233613"


async def test_older_release(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
) -> None:
    """Test that a build newer than the latest release is up to date."""
    mock_sunshine_client.get_latest_release.return_value = Release(
        version="2025.122.141614",
        url="https://github.com/SunshineStream/Sunshine/releases/tag/v2025.122.141614",
    )
    await setup_integration(hass, mock_config_entry)
    assert hass.states.get(ENTITY_ID).state == STATE_OFF


@pytest.mark.parametrize(
    "exception",
    [
        pytest.param(SunshineConnectionError, id="offline"),
        pytest.param(
            SunshineError("Unexpected status 403 from GitHub: API rate limit exceeded"),
            id="rate_limit",
        ),
    ],
)
async def test_github_error_at_setup(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    freezer: FrozenDateTimeFactory,
    exception: Exception,
) -> None:
    """Test that a GitHub error does not stop the setup."""
    mock_sunshine_client.get_latest_release.side_effect = exception
    await setup_integration(hass, mock_config_entry)

    assert mock_config_entry.state is ConfigEntryState.LOADED
    assert hass.states.get(ENTITY_ID).state == STATE_UNAVAILABLE
    assert hass.states.get(APP_RUNNING_ENTITY_ID).state == STATE_ON

    mock_sunshine_client.get_latest_release.side_effect = None
    freezer.tick(UPDATE_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID).state == STATE_ON


@pytest.mark.parametrize(
    ("method", "exception"),
    [
        pytest.param("get_system_info", SunshineConnectionError, id="system_info"),
        pytest.param("get_latest_release", SunshineConnectionError, id="offline"),
        pytest.param(
            "get_latest_release",
            SunshineError("Unexpected status 403 from GitHub: API rate limit exceeded"),
            id="rate_limit",
        ),
    ],
)
async def test_update_check_error(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    freezer: FrozenDateTimeFactory,
    method: str,
    exception: Exception,
) -> None:
    """Test that a failed update check only makes the update entity unavailable."""
    await setup_integration(hass, mock_config_entry)

    getattr(mock_sunshine_client, method).side_effect = exception
    freezer.tick(UPDATE_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    assert hass.states.get(ENTITY_ID).state == STATE_UNAVAILABLE
    assert hass.states.get(APP_RUNNING_ENTITY_ID).state == STATE_ON
