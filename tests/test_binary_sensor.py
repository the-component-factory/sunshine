"""Tests for the Sunshine binary sensor."""

from datetime import timedelta
from unittest.mock import AsyncMock

from aiosunshine import ServerInfo, SunshineConnectionError
from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from . import setup_integration

ENTITY_ID = "binary_sensor.gaming_pc_streaming"


async def test_streaming(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test that the binary sensor follows the stream state."""
    await setup_integration(hass, mock_config_entry)
    assert hass.states.get(ENTITY_ID).state == STATE_ON

    mock_sunshine_client.get_server_info.return_value = ServerInfo(
        unique_id="0123456789ABCDEF",
        hostname="gaming-pc",
        current_app_id=0,
        is_sunshine=True,
    )
    freezer.tick(timedelta(seconds=10))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID).state == STATE_OFF

    mock_sunshine_client.get_server_info.side_effect = SunshineConnectionError
    freezer.tick(timedelta(seconds=10))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID).state == STATE_UNAVAILABLE
