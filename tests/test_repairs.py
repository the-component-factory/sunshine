"""Tests for the Sunshine repairs."""

from collections.abc import Generator
from typing import Any
from unittest.mock import AsyncMock, call, patch

from aiosunshine import (
    ClientIdentity,
    PairedClient,
    PairingResult,
    SunshineCertificateMismatchError,
    SunshineConnectionError,
    SunshinePairingUnsupportedError,
)
from homeassistant.components.repairs import DOMAIN as REPAIRS_DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.repairs import (
    process_repair_fix_flow,
    start_repair_fix_flow,
)
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.sunshine.const import (
    CONF_CLIENT_CERTIFICATE,
    CONF_CLIENT_PRIVATE_KEY,
    CONF_CLIENT_UNIQUE_ID,
    CONF_CLIENT_UUID,
    CONF_SERVER_CERTIFICATE,
    DOMAIN,
)

from . import setup_integration
from .conftest import HOME_ASSISTANT_UUID, PAIRING_DATA, STEAM_DECK_UUID
from .test_config_flow import PAIRING_ERRORS

NEW_IDENTITY = ClientIdentity(
    unique_id="0f1e2d3c4b5a6978",
    certificate_pem="-----BEGIN CERTIFICATE-----\nnew\n-----END CERTIFICATE-----\n",
    private_key_pem="new-private-key",
)
NEW_SERVER_CERTIFICATE = (
    "-----BEGIN CERTIFICATE-----\nnew-server\n-----END CERTIFICATE-----\n"
)
NEW_UUID = "2A3B4C5D-6E7F-4081-92A3-B4C5D6E7F809"
NEW_PAIRING_DATA = {
    CONF_CLIENT_UNIQUE_ID: NEW_IDENTITY.unique_id,
    CONF_CLIENT_CERTIFICATE: NEW_IDENTITY.certificate_pem,
    CONF_CLIENT_PRIVATE_KEY: NEW_IDENTITY.private_key_pem,
    CONF_SERVER_CERTIFICATE: NEW_SERVER_CERTIFICATE,
    CONF_CLIENT_UUID: NEW_UUID,
}
STEAM_DECK = PairedClient(name="Steam Deck", uuid=STEAM_DECK_UUID, enabled=True)
HOME_ASSISTANT = PairedClient(
    name="Home Assistant", uuid=HOME_ASSISTANT_UUID, enabled=True
)


@pytest.fixture(autouse=True)
def mock_new_identity(mock_sunshine_client: AsyncMock) -> Generator[None]:
    """Generate a new client identity instead of the one of the entry.

    It depends on the client mock, so it overrides the identity of the mock.
    """
    with patch(
        "custom_components.sunshine.config_flow.ClientIdentity.generate",
        return_value=NEW_IDENTITY,
    ):
        yield


async def _start_repair(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
) -> tuple[Any, str]:
    """Set up an entry with a changed certificate and open its repair."""
    mock_sunshine_client.get_paired_server_info.side_effect = (
        SunshineCertificateMismatchError
    )
    await setup_integration(hass, entry)
    mock_sunshine_client.get_paired_server_info.side_effect = None
    mock_sunshine_client.pair_client.return_value = PairingResult(
        server_certificate_pem=NEW_SERVER_CERTIFICATE, client_uuid=NEW_UUID
    )
    assert await async_setup_component(hass, REPAIRS_DOMAIN, {})
    client = await hass_client()
    result = await start_repair_fix_flow(client, DOMAIN, f"pairing_{entry.entry_id}")
    assert result["type"] == "form"
    assert result["step_id"] == "confirm"
    assert result["description_placeholders"] == {"name": "gaming-pc"}
    return client, result["flow_id"]


@pytest.mark.parametrize(
    ("clients", "pairing_data", "unpair_side_effect", "unpair_calls"),
    [
        pytest.param(
            [STEAM_DECK, HOME_ASSISTANT],
            PAIRING_DATA,
            None,
            [call(HOME_ASSISTANT_UUID)],
            id="old_client_listed",
        ),
        pytest.param(
            [STEAM_DECK, HOME_ASSISTANT],
            PAIRING_DATA,
            SunshineConnectionError,
            [call(HOME_ASSISTANT_UUID)],
            id="unpair_error",
        ),
        pytest.param([STEAM_DECK], PAIRING_DATA, None, [], id="old_client_gone"),
        pytest.param(
            [STEAM_DECK, HOME_ASSISTANT],
            {**PAIRING_DATA, CONF_CLIENT_UUID: None},
            None,
            [],
            id="unknown_uuid",
        ),
    ],
)
async def test_repair_flow(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    issue_registry: ir.IssueRegistry,
    clients: list[PairedClient],
    unpair_side_effect: type[Exception] | None,
    unpair_calls: list[Any],
) -> None:
    """Test that the repair unpairs the old client and pairs again."""
    mock_sunshine_client.get_paired_clients.return_value = clients
    mock_sunshine_client.unpair_client.side_effect = unpair_side_effect
    client, flow_id = await _start_repair(
        hass, hass_client, mock_config_entry, mock_sunshine_client
    )
    mock_sunshine_client.set_identity.reset_mock()

    result = await process_repair_fix_flow(client, flow_id)
    await hass.async_block_till_done()

    assert result["type"] == "create_entry"
    assert mock_sunshine_client.unpair_client.await_args_list == unpair_calls
    assert mock_config_entry.data.items() >= NEW_PAIRING_DATA.items()
    assert mock_config_entry.state is ConfigEntryState.LOADED
    mock_sunshine_client.set_identity.assert_called_once_with(
        NEW_IDENTITY, NEW_SERVER_CERTIFICATE
    )
    assert not issue_registry.issues


@pytest.mark.parametrize(
    ("exception", "error"),
    [
        *PAIRING_ERRORS,
        pytest.param(
            SunshinePairingUnsupportedError, "pairing_unsupported", id="unsupported"
        ),
    ],
)
async def test_repair_flow_errors(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    issue_registry: ir.IssueRegistry,
    exception: type[Exception],
    error: str,
) -> None:
    """Test that a failed pairing shows an error and can recover."""
    client, flow_id = await _start_repair(
        hass, hass_client, mock_config_entry, mock_sunshine_client
    )
    mock_sunshine_client.pair_client.side_effect = exception

    result = await process_repair_fix_flow(client, flow_id)
    assert result["type"] == "form"
    assert result["errors"] == {"base": error}
    assert mock_config_entry.data.items() >= PAIRING_DATA.items()
    assert issue_registry.issues

    mock_sunshine_client.pair_client.side_effect = None
    result = await process_repair_fix_flow(client, flow_id)
    await hass.async_block_till_done()
    assert result["type"] == "create_entry"
    assert mock_config_entry.data.items() >= NEW_PAIRING_DATA.items()
    assert not issue_registry.issues
