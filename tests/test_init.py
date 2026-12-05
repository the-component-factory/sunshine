"""Tests for the Sunshine integration setup."""

from datetime import timedelta
from typing import Any
from unittest.mock import AsyncMock

from aiosunshine import (
    PairedClient,
    ServerInfo,
    SunshineAuthenticationError,
    SunshineCertificateMismatchError,
    SunshineClientNotAuthorizedError,
    SunshineConnectionError,
)
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, issue_registry as ir
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.sunshine.const import CONF_CLIENT_UUID, CONF_MAC, DOMAIN

from . import setup_integration
from .conftest import (
    CLIENT_IDENTITY,
    HOME_ASSISTANT_UUID,
    MAC_ADDRESS,
    PAIRING_DATA,
    SERVER_CERTIFICATE,
    STEAM_DECK_UUID,
    UNIQUE_ID,
)

STEAM_DECK = PairedClient(name="Steam Deck", uuid=STEAM_DECK_UUID, enabled=True)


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


async def test_remove_entry_unpairs(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
) -> None:
    """Test that removing the entry unpairs Home Assistant from Sunshine."""
    await setup_integration(hass, mock_config_entry)
    await hass.config_entries.async_remove(mock_config_entry.entry_id)
    mock_sunshine_client.unpair_client.assert_awaited_once_with(HOME_ASSISTANT_UUID)


async def test_remove_entry_unpair_error(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test that a failed unpair does not stop the removal."""
    mock_sunshine_client.unpair_client.side_effect = SunshineConnectionError
    await setup_integration(hass, mock_config_entry)
    await hass.config_entries.async_remove(mock_config_entry.entry_id)
    assert hass.config_entries.async_get_entry(mock_config_entry.entry_id) is None
    assert "Could not unpair Home Assistant from Sunshine on 192.168.1.2" in (
        caplog.text
    )


@pytest.mark.parametrize(
    "pairing_data",
    [
        pytest.param({}, id="not_paired"),
        pytest.param({**PAIRING_DATA, CONF_CLIENT_UUID: None}, id="unknown_uuid"),
    ],
)
async def test_remove_entry_without_client_uuid(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
) -> None:
    """Test that removing an entry without a client UUID does not unpair."""
    await setup_integration(hass, mock_config_entry)
    await hass.config_entries.async_remove(mock_config_entry.entry_id)
    mock_sunshine_client.unpair_client.assert_not_awaited()


@pytest.mark.usefixtures("mock_sunshine_client")
async def test_mac_address_connection(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    device_registry: dr.DeviceRegistry,
) -> None:
    """Test that the device gets the MAC address from the paired server info."""
    await setup_integration(hass, mock_config_entry)
    assert mock_config_entry.data[CONF_MAC] == MAC_ADDRESS
    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, UNIQUE_ID), mock_config_entry.entry_id
    )
    assert device
    assert device.connections == {
        (dr.CONNECTION_NETWORK_MAC, dr.format_mac(MAC_ADDRESS))
    }


@pytest.mark.parametrize(
    ("server_info", "side_effect"),
    [
        pytest.param(
            ServerInfo(
                unique_id=UNIQUE_ID,
                hostname="gaming-pc",
                current_app_id=0,
                https_port=47984,
                is_sunshine=True,
                paired=True,
            ),
            None,
            id="no_mac",
        ),
        pytest.param(None, SunshineCertificateMismatchError, id="error"),
    ],
)
async def test_mac_address_unknown(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    device_registry: dr.DeviceRegistry,
    server_info: ServerInfo | None,
    side_effect: type[Exception] | None,
) -> None:
    """Test that the entry sets up without a MAC address when none is known."""
    mock_sunshine_client.get_paired_server_info.return_value = server_info
    mock_sunshine_client.get_paired_server_info.side_effect = side_effect
    await setup_integration(hass, mock_config_entry)
    assert mock_config_entry.state is ConfigEntryState.LOADED
    assert CONF_MAC not in mock_config_entry.data
    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, UNIQUE_ID), mock_config_entry.entry_id
    )
    assert device
    assert device.connections == set()


@pytest.mark.parametrize("pairing_data", [{**PAIRING_DATA, CONF_MAC: MAC_ADDRESS}])
async def test_mac_address_kept_on_error(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    device_registry: dr.DeviceRegistry,
) -> None:
    """Test that the stored MAC address stays when Sunshine does not send it."""
    mock_sunshine_client.get_paired_server_info.side_effect = SunshineConnectionError
    await setup_integration(hass, mock_config_entry)
    assert mock_config_entry.data[CONF_MAC] == MAC_ADDRESS
    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, UNIQUE_ID), mock_config_entry.entry_id
    )
    assert device
    assert device.connections == {
        (dr.CONNECTION_NETWORK_MAC, dr.format_mac(MAC_ADDRESS))
    }


@pytest.mark.parametrize("pairing_data", [{}])
async def test_no_paired_requests_without_pairing(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
) -> None:
    """Test that an entry without pairing sends no paired requests."""
    await setup_integration(hass, mock_config_entry)
    mock_sunshine_client.get_paired_server_info.assert_not_awaited()


@pytest.mark.parametrize(
    ("side_effect", "clients", "pairing_data", "issues"),
    [
        pytest.param(
            SunshineClientNotAuthorizedError,
            [STEAM_DECK],
            PAIRING_DATA,
            {"not_paired"},
            id="not_paired",
        ),
        pytest.param(
            SunshineClientNotAuthorizedError,
            [
                STEAM_DECK,
                PairedClient(
                    name="Home Assistant", uuid=HOME_ASSISTANT_UUID, enabled=True
                ),
            ],
            {**PAIRING_DATA, CONF_CLIENT_UUID: None},
            {"not_paired"},
            id="unknown_uuid",
        ),
        pytest.param(
            SunshineClientNotAuthorizedError,
            [
                STEAM_DECK,
                PairedClient(
                    name="Home Assistant", uuid=HOME_ASSISTANT_UUID, enabled=False
                ),
            ],
            PAIRING_DATA,
            set(),
            id="access_turned_off",
        ),
        pytest.param(
            SunshineCertificateMismatchError,
            [STEAM_DECK],
            PAIRING_DATA,
            {"certificate_changed"},
            id="certificate_changed",
        ),
        pytest.param(
            SunshineConnectionError, [STEAM_DECK], PAIRING_DATA, set(), id="offline"
        ),
    ],
)
async def test_pairing_issue(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    issue_registry: ir.IssueRegistry,
    side_effect: type[Exception],
    clients: list[PairedClient],
    pairing_data: dict[str, Any],
    issues: set[str],
) -> None:
    """Test that setup creates a repair issue only for a broken pairing."""
    mock_sunshine_client.get_paired_server_info.side_effect = side_effect
    mock_sunshine_client.get_paired_clients.return_value = clients
    await setup_integration(hass, mock_config_entry)
    assert mock_config_entry.state is ConfigEntryState.LOADED
    assert {
        issue.translation_key
        for issue in issue_registry.issues.values()
        if issue.issue_id == f"pairing_{mock_config_entry.entry_id}"
        and issue.is_fixable
        and issue.translation_placeholders == {"name": "gaming-pc"}
    } == issues


@pytest.mark.usefixtures("mock_sunshine_client")
async def test_pairing_issue_deleted(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    issue_registry: ir.IssueRegistry,
) -> None:
    """Test that a working pairing at setup deletes the repair issue."""
    mock_config_entry.add_to_hass(hass)
    ir.async_create_issue(
        hass,
        DOMAIN,
        f"pairing_{mock_config_entry.entry_id}",
        is_fixable=True,
        severity=ir.IssueSeverity.ERROR,
        translation_key="not_paired",
    )
    await setup_integration(hass, mock_config_entry)
    assert not issue_registry.issues


async def test_pairing_issue_removed_with_entry(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    issue_registry: ir.IssueRegistry,
) -> None:
    """Test that removing the entry removes its repair issue."""
    mock_sunshine_client.get_paired_server_info.side_effect = (
        SunshineCertificateMismatchError
    )
    await setup_integration(hass, mock_config_entry)
    assert issue_registry.issues
    await hass.config_entries.async_remove(mock_config_entry.entry_id)
    assert not issue_registry.issues
