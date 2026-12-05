"""Tests for the Sunshine actions."""

from typing import Any
from unittest.mock import AsyncMock, call

from aiosunshine import SunshineConnectionError, SunshineError
from homeassistant.const import CommonServiceArgument
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
import probatio
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.sunshine.const import DOMAIN
from custom_components.sunshine.services import SunshineService

from . import setup_integration
from .conftest import PHONE_PAIRING, STEAM_DECK_PAIRING


@pytest.mark.parametrize(
    ("pending_pairings", "data", "expected"),
    [
        pytest.param(
            [STEAM_DECK_PAIRING],
            {"pin": "0123"},
            call(STEAM_DECK_PAIRING.id, "0123", "Steam Deck"),
            id="only_request",
        ),
        pytest.param(
            [STEAM_DECK_PAIRING, PHONE_PAIRING],
            {"pin": "1234", "pairing_id": PHONE_PAIRING.id, "name": "My phone"},
            call(PHONE_PAIRING.id, "1234", "My phone"),
            id="pairing_id_and_name",
        ),
        pytest.param(
            [STEAM_DECK_PAIRING],
            {"pin": 1234},
            call(STEAM_DECK_PAIRING.id, "1234", "Steam Deck"),
            id="pin_from_template",
        ),
    ],
)
async def test_pair(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    data: dict[str, Any],
    expected: Any,
) -> None:
    """Test pairing a Moonlight client."""
    await setup_integration(hass, mock_config_entry)
    await hass.services.async_call(
        DOMAIN,
        SunshineService.PAIR,
        {CommonServiceArgument.CONFIG_ENTRY_ID: mock_config_entry.entry_id, **data},
        blocking=True,
    )
    assert mock_sunshine_client.pair.await_args == expected


@pytest.mark.parametrize(
    ("pending_pairings", "data", "expected"),
    [
        pytest.param(
            [STEAM_DECK_PAIRING],
            {},
            call(STEAM_DECK_PAIRING.id),
            id="only_request",
        ),
        pytest.param(
            [STEAM_DECK_PAIRING, PHONE_PAIRING],
            {"pairing_id": PHONE_PAIRING.id},
            call(PHONE_PAIRING.id),
            id="pairing_id",
        ),
    ],
)
async def test_cancel_pairing(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    data: dict[str, Any],
    expected: Any,
) -> None:
    """Test rejecting a pairing request."""
    await setup_integration(hass, mock_config_entry)
    await hass.services.async_call(
        DOMAIN,
        SunshineService.CANCEL_PAIRING,
        {CommonServiceArgument.CONFIG_ENTRY_ID: mock_config_entry.entry_id, **data},
        blocking=True,
    )
    assert mock_sunshine_client.cancel_pairing.await_args == expected


@pytest.mark.parametrize("pin", ["123", "12345", "12a4", "1234\n", ""])
@pytest.mark.usefixtures("mock_sunshine_client")
async def test_pair_invalid_pin(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, pin: str
) -> None:
    """Test that the PIN must have 4 digits."""
    await setup_integration(hass, mock_config_entry)
    with pytest.raises(probatio.Invalid):
        await hass.services.async_call(
            DOMAIN,
            SunshineService.PAIR,
            {
                CommonServiceArgument.CONFIG_ENTRY_ID: mock_config_entry.entry_id,
                "pin": pin,
            },
            blocking=True,
        )


# Each action with the fields it needs besides the config entry.
ACTIONS = [
    pytest.param(SunshineService.PAIR, {"pin": "1234"}, id="pair"),
    pytest.param(SunshineService.CANCEL_PAIRING, {}, id="cancel_pairing"),
]


@pytest.mark.parametrize(("service", "service_data"), ACTIONS)
@pytest.mark.parametrize(
    ("pending_pairings", "data", "message"),
    [
        pytest.param([], {}, "No Moonlight client waits to pair", id="none"),
        pytest.param(
            [STEAM_DECK_PAIRING, PHONE_PAIRING],
            {},
            "More than one Moonlight client waits to pair",
            id="multiple",
        ),
        pytest.param(
            [STEAM_DECK_PAIRING],
            {"pairing_id": PHONE_PAIRING.id},
            f"No Moonlight client with pairing ID {PHONE_PAIRING.id} waits to pair",
            id="unknown_pairing_id",
        ),
    ],
)
async def test_pairing_request_not_found(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    service: SunshineService,
    service_data: dict[str, Any],
    data: dict[str, Any],
    message: str,
) -> None:
    """Test that an action needs exactly one matching pairing request."""
    await setup_integration(hass, mock_config_entry)
    with pytest.raises(ServiceValidationError, match=message):
        await hass.services.async_call(
            DOMAIN,
            service,
            {
                CommonServiceArgument.CONFIG_ENTRY_ID: mock_config_entry.entry_id,
                **service_data,
                **data,
            },
            blocking=True,
        )
    mock_sunshine_client.pair.assert_not_called()
    mock_sunshine_client.cancel_pairing.assert_not_called()


@pytest.mark.parametrize(("service", "service_data"), ACTIONS)
async def test_get_pending_pairings_error(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    service: SunshineService,
    service_data: dict[str, Any],
) -> None:
    """Test that an action fails when Sunshine does not list the requests."""
    await setup_integration(hass, mock_config_entry)
    mock_sunshine_client.get_pending_pairings.side_effect = SunshineConnectionError
    with pytest.raises(
        HomeAssistantError, match="An error occurred while fetching data from Sunshine"
    ):
        await hass.services.async_call(
            DOMAIN,
            service,
            {
                CommonServiceArgument.CONFIG_ENTRY_ID: mock_config_entry.entry_id,
                **service_data,
            },
            blocking=True,
        )


@pytest.mark.parametrize("pending_pairings", [[STEAM_DECK_PAIRING]])
@pytest.mark.parametrize(
    "exception",
    [
        pytest.param(SunshineError, id="rejected"),
        # Sunshine answers a failed handshake only after its ping timeout.
        pytest.param(SunshineConnectionError, id="timeout"),
    ],
)
async def test_pair_failed(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    exception: type[Exception],
) -> None:
    """Test that a failed pairing raises an error."""
    await setup_integration(hass, mock_config_entry)
    mock_sunshine_client.pair.side_effect = exception
    with pytest.raises(HomeAssistantError, match="Pairing with Steam Deck failed"):
        await hass.services.async_call(
            DOMAIN,
            SunshineService.PAIR,
            {
                CommonServiceArgument.CONFIG_ENTRY_ID: mock_config_entry.entry_id,
                "pin": "1234",
            },
            blocking=True,
        )


@pytest.mark.parametrize("pending_pairings", [[STEAM_DECK_PAIRING]])
async def test_cancel_pairing_failed(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
) -> None:
    """Test that a failed cancel raises an error."""
    await setup_integration(hass, mock_config_entry)
    mock_sunshine_client.cancel_pairing.side_effect = SunshineError
    with pytest.raises(
        HomeAssistantError,
        match="An error occurred while sending the command to Sunshine",
    ):
        await hass.services.async_call(
            DOMAIN,
            SunshineService.CANCEL_PAIRING,
            {CommonServiceArgument.CONFIG_ENTRY_ID: mock_config_entry.entry_id},
            blocking=True,
        )


@pytest.mark.parametrize(("service", "service_data"), ACTIONS)
@pytest.mark.usefixtures("mock_sunshine_client")
async def test_entry_not_loaded(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    service: SunshineService,
    service_data: dict[str, Any],
) -> None:
    """Test that an action needs a loaded config entry."""
    await setup_integration(hass, mock_config_entry)
    await hass.config_entries.async_unload(mock_config_entry.entry_id)
    with pytest.raises(ServiceValidationError, match="is not loaded"):
        await hass.services.async_call(
            DOMAIN,
            service,
            {
                CommonServiceArgument.CONFIG_ENTRY_ID: mock_config_entry.entry_id,
                **service_data,
            },
            blocking=True,
        )
