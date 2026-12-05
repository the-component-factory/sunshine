"""Tests for the Sunshine events."""

from datetime import timedelta
from typing import Any
from unittest.mock import AsyncMock, patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import EVENT_STATE_CHANGED, Platform
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, State
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
    mock_restore_cache_with_extra_data,
    snapshot_platform,
)
from syrupy.assertion import SnapshotAssertion

from . import setup_integration
from .conftest import PHONE_PAIRING, STEAM_DECK_PAIRING

ENTITY_ID = "event.gaming_pc_pairing_request"


def fired_pairing_ids(events: list[Event[EventStateChangedData]]) -> list[str]:
    """Return the pairing IDs of the events that the entity fired."""
    return [
        new_state.attributes["pairing_id"]
        for event in events
        if event.data["entity_id"] == ENTITY_ID
        and (new_state := event.data["new_state"]) is not None
    ]


@pytest.mark.usefixtures("mock_sunshine_client")
async def test_entities(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
) -> None:
    """Test the event entities."""
    with patch("custom_components.sunshine.PLATFORMS", [Platform.EVENT]):
        await setup_integration(hass, mock_config_entry)
    await snapshot_platform(hass, entity_registry, snapshot, mock_config_entry.entry_id)


async def test_new_request_fires_once(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_sunshine_client: AsyncMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test that a pending request fires once, also when it stays pending."""
    await setup_integration(hass, mock_config_entry)
    events = async_capture_events(hass, EVENT_STATE_CHANGED)

    mock_sunshine_client.get_pending_pairings.return_value = [STEAM_DECK_PAIRING]
    freezer.tick(timedelta(seconds=10))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.attributes["event_type"] == "requested"
    assert state.attributes["client_name"] == "Steam Deck"
    assert state.attributes["address"] == "192.168.1.42"
    assert state.attributes["pairing_id"] == STEAM_DECK_PAIRING.id

    freezer.tick(timedelta(seconds=10))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert fired_pairing_ids(events) == [STEAM_DECK_PAIRING.id]

    mock_sunshine_client.get_pending_pairings.return_value = [
        STEAM_DECK_PAIRING,
        PHONE_PAIRING,
    ]
    freezer.tick(timedelta(seconds=10))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert fired_pairing_ids(events) == [STEAM_DECK_PAIRING.id, PHONE_PAIRING.id]


RESTORED_STEAM_DECK_EVENT = (
    State(ENTITY_ID, "2026-12-01T12:00:00.000+00:00"),
    {
        "last_event_type": "requested",
        "last_event_attributes": {
            "client_name": STEAM_DECK_PAIRING.name,
            "address": STEAM_DECK_PAIRING.address,
            "pairing_id": STEAM_DECK_PAIRING.id,
        },
    },
)


@pytest.mark.parametrize("pending_pairings", [[STEAM_DECK_PAIRING, PHONE_PAIRING]])
@pytest.mark.parametrize(
    ("restored", "expected"),
    [
        pytest.param([], [STEAM_DECK_PAIRING.id, PHONE_PAIRING.id], id="first_setup"),
        pytest.param(
            [RESTORED_STEAM_DECK_EVENT], [PHONE_PAIRING.id], id="after_restart"
        ),
    ],
)
@pytest.mark.usefixtures("mock_sunshine_client")
async def test_pending_at_setup(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    restored: list[tuple[State, dict[str, Any]]],
    expected: list[str],
) -> None:
    """Test the requests that are pending at setup.

    The first poll after setup fires them. After a restart, the request of
    the restored event does not fire again.
    """
    mock_restore_cache_with_extra_data(hass, restored)
    await setup_integration(hass, mock_config_entry)
    events = async_capture_events(hass, EVENT_STATE_CHANGED)

    freezer.tick(timedelta(seconds=10))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert fired_pairing_ids(events) == expected
