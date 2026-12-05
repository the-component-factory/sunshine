"""Tests for the Sunshine integration setup."""

from unittest.mock import AsyncMock

from aiosunshine import SunshineAuthenticationError, SunshineConnectionError
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant.common import MockConfigEntry

from . import setup_integration


@pytest.mark.usefixtures("mock_sunshine_client")
async def test_setup_and_unload(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """Test setting up and unloading the integration."""
    await setup_integration(hass, mock_config_entry)
    assert mock_config_entry.state is ConfigEntryState.LOADED

    await hass.config_entries.async_unload(mock_config_entry.entry_id)
    assert mock_config_entry.state is ConfigEntryState.NOT_LOADED


@pytest.mark.parametrize(
    ("method", "exception", "state"),
    [
        pytest.param(
            "get_system_info",
            SunshineConnectionError,
            ConfigEntryState.SETUP_RETRY,
            id="system_info_offline",
        ),
        pytest.param(
            "get_system_info",
            SunshineAuthenticationError,
            ConfigEntryState.SETUP_ERROR,
            id="system_info_invalid_auth",
        ),
        pytest.param(
            "get_server_info",
            SunshineConnectionError,
            ConfigEntryState.SETUP_RETRY,
            id="server_info_offline",
        ),
    ],
)
async def test_setup_errors(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    method: str,
    exception: type[Exception],
    state: ConfigEntryState,
) -> None:
    """Test that setup retries when offline and stops on a wrong login."""
    getattr(mock_sunshine_client, method).side_effect = exception
    await setup_integration(hass, mock_config_entry)
    assert mock_config_entry.state is state
