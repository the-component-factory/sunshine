"""Fixtures for the Sunshine integration tests."""

from collections.abc import Generator
from unittest.mock import AsyncMock, patch

from aiosunshine import (
    App,
    PairedClient,
    PendingPairing,
    Release,
    ServerInfo,
    SystemInfo,
)
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.sunshine.const import DOMAIN

UNIQUE_ID = "0123456789ABCDEF"
COVER = b"\x89PNG\r\n\x1a\nsteam-big-picture"
STEAM_DECK_UUID = "6E3C3F47-8D5E-4C3B-9A1E-2F7D6B8C9A01"
TV_UUID = "1B2C3D4E-5F60-4718-89AB-CDEF01234567"
STEAM_DECK_PAIRING = PendingPairing(
    id="0123456789abcdef0123456789abcdef",
    name="Steam Deck",
    address="192.168.1.42",
)
PHONE_PAIRING = PendingPairing(
    id="fedcba9876543210fedcba9876543210",
    name="Phone",
    address="192.168.1.43",
)


@pytest.fixture
def mock_setup_entry() -> Generator[AsyncMock]:
    """Override async_setup_entry."""
    with patch(
        "custom_components.sunshine.async_setup_entry", return_value=True
    ) as mock_setup:
        yield mock_setup


@pytest.fixture
def pending_pairings() -> list[PendingPairing]:
    """Return the pending pairing requests. Parametrize to change them."""
    return []


@pytest.fixture
def mock_sunshine_client(
    pending_pairings: list[PendingPairing],
) -> Generator[AsyncMock]:
    """Mock the Sunshine client."""
    with patch(
        "custom_components.sunshine.SunshineClient", autospec=True
    ) as mock_client:
        client = mock_client.return_value
        client.web_ui_url = "https://192.168.1.2:47990"
        client.get_server_info.return_value = ServerInfo(
            unique_id=UNIQUE_ID,
            hostname="gaming-pc",
            current_app_id=881448767,
            https_port=47984,
            is_sunshine=True,
        )
        client.get_paired_clients.return_value = [
            PairedClient(name="Steam Deck", uuid=STEAM_DECK_UUID, enabled=True),
            PairedClient(name="Living room TV", uuid=TV_UUID, enabled=False),
        ]
        client.get_apps.return_value = [
            App(
                name="Desktop",
                id=1520446137,
                index=0,
                has_cover=True,
                id_uses_index=False,
            ),
            App(
                name="Steam Big Picture",
                id=881448767,
                index=1,
                has_cover=True,
                id_uses_index=False,
            ),
        ]
        client.get_cover.return_value = COVER
        client.get_pending_pairings.return_value = pending_pairings
        client.get_system_info.return_value = SystemInfo(
            version="2025.628.4510", platform="windows"
        )
        client.get_latest_release.return_value = Release(
            version="2026.914.233613",
            url="https://github.com/SunshineStream/Sunshine/releases/tag/v2026.914.233613",
            notes="## What's Changed\n- Fix the stream on Wayland.",
        )
        yield client


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    """Return a Sunshine config entry."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="gaming-pc",
        unique_id=UNIQUE_ID,
        data={
            CONF_HOST: "192.168.1.2",
            CONF_USERNAME: "user",
            CONF_PASSWORD: "pass",
            CONF_PORT: 47989,
        },
    )
