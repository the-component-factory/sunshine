"""Tests for the Sunshine switches."""

from datetime import timedelta
from unittest.mock import AsyncMock, patch

from aiosunshine import PairedClient, SunshineError
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.switch import (
    DOMAIN as SWITCH_DOMAIN,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
)
from homeassistant.const import ATTR_ENTITY_ID, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
    snapshot_platform,
)
from syrupy.assertion import SnapshotAssertion

from . import setup_integration
from .conftest import STEAM_DECK_UUID, TV_UUID

STEAM_DECK_ENTITY_ID = "switch.gaming_pc_steam_deck_access"
TV_ENTITY_ID = "switch.gaming_pc_living_room_tv_access"


@pytest.mark.usefixtures("mock_sunshine_client")
async def test_entities(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
) -> None:
    """Test the switch entities."""
    with patch("custom_components.sunshine.PLATFORMS", [Platform.SWITCH]):
        await setup_integration(hass, mock_config_entry)
    await snapshot_platform(hass, entity_registry, snapshot, mock_config_entry.entry_id)


@pytest.mark.parametrize(
    ("service", "entity_id", "uuid", "kwargs"),
    [
        pytest.param(
            SERVICE_TURN_OFF,
            STEAM_DECK_ENTITY_ID,
            STEAM_DECK_UUID,
            {"enabled": False},
            id="off",
        ),
        pytest.param(
            SERVICE_TURN_ON, TV_ENTITY_ID, TV_UUID, {"enabled": True}, id="on"
        ),
    ],
)
async def test_turn_on_off(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    service: str,
    entity_id: str,
    uuid: str,
    kwargs: dict[str, bool],
) -> None:
    """Test that the switch allows or blocks the client."""
    await setup_integration(hass, mock_config_entry)
    await hass.services.async_call(
        SWITCH_DOMAIN, service, {ATTR_ENTITY_ID: entity_id}, blocking=True
    )
    mock_sunshine_client.set_client_enabled.assert_awaited_once_with(uuid, **kwargs)


async def test_turn_off_error(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
) -> None:
    """Test that a failed update raises an error."""
    mock_sunshine_client.set_client_enabled.side_effect = SunshineError
    await setup_integration(hass, mock_config_entry)
    with pytest.raises(
        HomeAssistantError,
        match="An error occurred while sending the command to Sunshine",
    ):
        await hass.services.async_call(
            SWITCH_DOMAIN,
            SERVICE_TURN_OFF,
            {ATTR_ENTITY_ID: STEAM_DECK_ENTITY_ID},
            blocking=True,
        )


async def test_clients_added_and_removed(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    entity_registry: er.EntityRegistry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test that switches follow the paired clients."""
    await setup_integration(hass, mock_config_entry)

    mock_sunshine_client.get_paired_clients.return_value = [
        PairedClient(name="Steam Deck", uuid=STEAM_DECK_UUID, enabled=True),
        PairedClient(name="Laptop", uuid="NEW-UUID", enabled=True),
    ]
    freezer.tick(timedelta(seconds=10))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    assert hass.states.get("switch.gaming_pc_laptop_access")
    assert hass.states.get(TV_ENTITY_ID) is None
    assert entity_registry.async_get(TV_ENTITY_ID) is None
