"""Tests for the Sunshine buttons."""

from unittest.mock import AsyncMock

from homeassistant.components.button import DOMAIN as BUTTON_DOMAIN, SERVICE_PRESS
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.sunshine.api import SunshineError

from . import setup_integration


@pytest.mark.parametrize(
    ("entity_id", "method"),
    [
        pytest.param("button.gaming_pc_close_app", "close_app", id="close_app"),
        pytest.param("button.gaming_pc_restart", "restart", id="restart"),
    ],
)
async def test_press(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    entity_id: str,
    method: str,
) -> None:
    """Test that pressing a button calls Sunshine."""
    await setup_integration(hass, mock_config_entry)
    await hass.services.async_call(
        BUTTON_DOMAIN, SERVICE_PRESS, {ATTR_ENTITY_ID: entity_id}, blocking=True
    )
    getattr(mock_sunshine_client, method).assert_awaited_once()


async def test_press_error(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
) -> None:
    """Test that a failed press raises an error."""
    mock_sunshine_client.close_app.side_effect = SunshineError
    await setup_integration(hass, mock_config_entry)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            BUTTON_DOMAIN,
            SERVICE_PRESS,
            {ATTR_ENTITY_ID: "button.gaming_pc_close_app"},
            blocking=True,
        )
