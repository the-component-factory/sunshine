"""Tests for the Sunshine app select."""

from typing import Any
from unittest.mock import AsyncMock, patch

from aiosunshine import (
    PairedClient,
    ServerInfo,
    SunshineAppRunningError,
    SunshineCertificateMismatchError,
    SunshineClientNotAuthorizedError,
    SunshineLaunchError,
)
from homeassistant.components.select import (
    ATTR_OPTION,
    DOMAIN as SELECT_DOMAIN,
    SERVICE_SELECT_OPTION,
)
from homeassistant.const import ATTR_ENTITY_ID, STATE_UNKNOWN, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er, issue_registry as ir
import pytest
from pytest_homeassistant.common import MockConfigEntry, snapshot_platform
from syrupy.assertion import SnapshotAssertion

from custom_components.sunshine.const import CONF_CLIENT_UUID, DOMAIN

from . import setup_integration
from .conftest import HOME_ASSISTANT_UUID, PAIRING_DATA, STEAM_DECK_UUID, UNIQUE_ID

ENTITY_ID = "select.gaming_pc_app"
STEAM_DECK = PairedClient(name="Steam Deck", uuid=STEAM_DECK_UUID, enabled=True)


async def _select(hass: HomeAssistant, option: str) -> None:
    await hass.services.async_call(
        SELECT_DOMAIN,
        SERVICE_SELECT_OPTION,
        {ATTR_ENTITY_ID: ENTITY_ID, ATTR_OPTION: option},
        blocking=True,
    )


@pytest.mark.usefixtures("mock_sunshine_client")
async def test_entities(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
) -> None:
    """Test the select entities."""
    with patch("custom_components.sunshine.PLATFORMS", [Platform.SELECT]):
        await setup_integration(hass, mock_config_entry)
    await snapshot_platform(hass, entity_registry, snapshot, mock_config_entry.entry_id)


@pytest.mark.parametrize("pairing_data", [{}])
async def test_not_paired(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
) -> None:
    """Test that an entry without pairing has no app select."""
    await setup_integration(hass, mock_config_entry)
    assert hass.states.get(ENTITY_ID) is None
    mock_sunshine_client.get_paired_server_info.assert_not_awaited()


@pytest.mark.parametrize(
    ("current_app_id", "state"),
    [
        pytest.param(0, STATE_UNKNOWN, id="no_app"),
        pytest.param(1520446137, "Desktop", id="known_app"),
        pytest.param(1234, STATE_UNKNOWN, id="unknown_app"),
    ],
)
async def test_current_option(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    current_app_id: int,
    state: str,
) -> None:
    """Test that the current option is the running app."""
    mock_sunshine_client.get_server_info.return_value = ServerInfo(
        unique_id=UNIQUE_ID,
        hostname="gaming-pc",
        current_app_id=current_app_id,
        https_port=47984,
        is_sunshine=True,
    )
    await setup_integration(hass, mock_config_entry)
    assert (entity_state := hass.states.get(ENTITY_ID))
    assert entity_state.state == state


async def test_launch(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    issue_registry: ir.IssueRegistry,
) -> None:
    """Test that selecting an app launches it and deletes the repair issue."""
    await setup_integration(hass, mock_config_entry)
    ir.async_create_issue(
        hass,
        DOMAIN,
        f"pairing_{mock_config_entry.entry_id}",
        is_fixable=True,
        severity=ir.IssueSeverity.ERROR,
        translation_key="not_paired",
    )
    await _select(hass, "Desktop")
    mock_sunshine_client.launch_app.assert_awaited_once_with(1520446137)
    assert not issue_registry.issues


@pytest.mark.parametrize(
    ("side_effect", "clients", "pairing_data", "message", "issues"),
    [
        pytest.param(
            SunshineClientNotAuthorizedError,
            [
                STEAM_DECK,
                PairedClient(
                    name="Home Assistant", uuid=HOME_ASSISTANT_UUID, enabled=False
                ),
            ],
            PAIRING_DATA,
            "because its access is turned off in Sunshine",
            set(),
            id="access_turned_off",
        ),
        pytest.param(
            SunshineClientNotAuthorizedError,
            [STEAM_DECK],
            PAIRING_DATA,
            "because it is not paired with Sunshine",
            {"not_paired"},
            id="not_paired",
        ),
        pytest.param(
            SunshineClientNotAuthorizedError,
            [STEAM_DECK],
            {**PAIRING_DATA, CONF_CLIENT_UUID: None},
            "because it is not paired with Sunshine",
            {"not_paired"},
            id="unknown_uuid",
        ),
        pytest.param(
            SunshineCertificateMismatchError,
            [STEAM_DECK],
            PAIRING_DATA,
            "because Sunshine uses a different certificate than during pairing",
            {"certificate_changed"},
            id="certificate_changed",
        ),
        pytest.param(
            SunshineAppRunningError,
            [STEAM_DECK],
            PAIRING_DATA,
            "Sunshine already runs an app",
            set(),
            id="app_running",
        ),
        pytest.param(
            SunshineLaunchError,
            [STEAM_DECK],
            PAIRING_DATA,
            "Sunshine did not launch Desktop",
            set(),
            id="launch_failed",
        ),
    ],
)
async def test_launch_errors(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    side_effect: type[Exception],
    clients: list[PairedClient],
    issue_registry: ir.IssueRegistry,
    pairing_data: dict[str, Any],
    message: str,
    issues: set[str],
) -> None:
    """Test that a failed launch explains the cause and creates a repair issue."""
    mock_sunshine_client.get_paired_clients.return_value = clients
    mock_sunshine_client.launch_app.side_effect = side_effect
    await setup_integration(hass, mock_config_entry)
    with pytest.raises(HomeAssistantError, match=message):
        await _select(hass, "Desktop")
    assert {
        issue.translation_key
        for issue in issue_registry.issues.values()
        if issue.issue_id == f"pairing_{mock_config_entry.entry_id}"
    } == issues


async def test_access_turned_off_at_setup(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
) -> None:
    """Test that a setup with access turned off still explains a launch error."""
    mock_sunshine_client.get_paired_clients.return_value = [
        PairedClient(name="Home Assistant", uuid=HOME_ASSISTANT_UUID, enabled=False)
    ]
    mock_sunshine_client.get_paired_server_info.side_effect = (
        SunshineClientNotAuthorizedError
    )
    mock_sunshine_client.launch_app.side_effect = SunshineClientNotAuthorizedError
    await setup_integration(hass, mock_config_entry)
    with pytest.raises(
        HomeAssistantError, match="because its access is turned off in Sunshine"
    ):
        await _select(hass, "Steam Big Picture")
    mock_sunshine_client.launch_app.assert_awaited_once_with(881448767)
