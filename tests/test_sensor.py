"""Tests for the Sunshine sensor."""

from datetime import timedelta
from unittest.mock import AsyncMock, patch

from aiosunshine import App, ServerInfo, SunshineConnectionError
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
from syrupy.assertion import SnapshotAssertion

from . import setup_integration
from .conftest import UNIQUE_ID

ENTITY_ID = "sensor.gaming_pc_current_app"


def _server_info(current_app_id: int) -> ServerInfo:
    return ServerInfo(
        unique_id=UNIQUE_ID,
        hostname="gaming-pc",
        current_app_id=current_app_id,
        https_port=47984,
        is_sunshine=True,
    )


async def _poll(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    freezer.tick(timedelta(seconds=10))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


@pytest.mark.usefixtures("mock_sunshine_client")
async def test_entities(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
) -> None:
    """Test the sensor entities."""
    with patch("custom_components.sunshine.PLATFORMS", [Platform.SENSOR]):
        await setup_integration(hass, mock_config_entry)
    await snapshot_platform(hass, entity_registry, snapshot, mock_config_entry.entry_id)


@pytest.mark.parametrize(
    ("current_app_id", "state", "fetches"),
    [
        pytest.param(1520446137, "Desktop", 1, id="cache_hit"),
        pytest.param(42, "Renamed game", 2, id="cache_miss"),
        pytest.param(1234, STATE_UNKNOWN, 2, id="unknown_after_fetch"),
        pytest.param(0, STATE_UNKNOWN, 1, id="no_app"),
    ],
)
async def test_current_app(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    freezer: FrozenDateTimeFactory,
    current_app_id: int,
    state: str,
    fetches: int,
) -> None:
    """Test that the sensor fetches the apps only for an unknown app ID."""
    await setup_integration(hass, mock_config_entry)
    mock_sunshine_client.get_server_info.return_value = _server_info(current_app_id)
    mock_sunshine_client.get_apps.return_value = [
        App(
            name="Renamed game",
            id=42,
            index=0,
            has_cover=False,
            id_uses_index=False,
        )
    ]

    # The second poll makes sure that a miss does not fetch the apps again.
    await _poll(hass, freezer)
    await _poll(hass, freezer)

    assert hass.states.get(ENTITY_ID).state == state
    assert mock_sunshine_client.get_apps.call_count == fetches


async def test_fetch_apps_error(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test that the sensor is unavailable when the apps fetch fails."""
    await setup_integration(hass, mock_config_entry)
    mock_sunshine_client.get_server_info.return_value = _server_info(42)
    mock_sunshine_client.get_apps.side_effect = SunshineConnectionError

    await _poll(hass, freezer)

    assert hass.states.get(ENTITY_ID).state == STATE_UNAVAILABLE
