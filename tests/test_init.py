"""Tests for the Sunshine integration setup."""

from datetime import timedelta
from unittest.mock import AsyncMock

from aiosunshine import SunshineAuthenticationError, SunshineConnectionError
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from . import setup_integration
from .conftest import CLIENT_IDENTITY, SERVER_CERTIFICATE


@pytest.mark.usefixtures("mock_sunshine_client")
async def test_setup_and_unload(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """Test setting up and unloading the integration."""
    await setup_integration(hass, mock_config_entry)
    assert mock_config_entry.state is ConfigEntryState.LOADED

    await hass.config_entries.async_unload(mock_config_entry.entry_id)
    assert mock_config_entry.state is ConfigEntryState.NOT_LOADED


async def test_setup_sets_identity(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
) -> None:
    """Test that setup gives the client the stored pairing."""
    await setup_integration(hass, mock_config_entry)
    mock_sunshine_client.set_identity.assert_called_once_with(
        CLIENT_IDENTITY, SERVER_CERTIFICATE
    )


@pytest.mark.parametrize("pairing_data", [{}])
async def test_setup_without_pairing(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
) -> None:
    """Test that an entry without pairing sets up without an identity."""
    await setup_integration(hass, mock_config_entry)
    assert mock_config_entry.state is ConfigEntryState.LOADED
    mock_sunshine_client.set_identity.assert_not_called()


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
        pytest.param(
            "get_apps",
            SunshineConnectionError,
            ConfigEntryState.SETUP_RETRY,
            id="apps_offline",
        ),
        pytest.param(
            "get_apps",
            SunshineAuthenticationError,
            ConfigEntryState.SETUP_ERROR,
            id="apps_invalid_auth",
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


@pytest.mark.parametrize(
    "method",
    [
        pytest.param("get_server_info", id="server_info"),
        pytest.param("get_paired_clients", id="paired_clients"),
        pytest.param("get_pending_pairings", id="pending_pairings"),
    ],
)
async def test_update_invalid_auth_starts_reauth(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    freezer: FrozenDateTimeFactory,
    method: str,
) -> None:
    """Test that a rejected login during an update starts a reauth flow."""
    await setup_integration(hass, mock_config_entry)
    getattr(mock_sunshine_client, method).side_effect = SunshineAuthenticationError
    freezer.tick(timedelta(seconds=10))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    flows = hass.config_entries.flow.async_progress()
    assert len(flows) == 1
    assert flows[0]["context"]["source"] == SOURCE_REAUTH
    assert flows[0]["context"]["entry_id"] == mock_config_entry.entry_id
