"""Fixtures for the Sunshine integration tests."""

from collections.abc import Generator
from typing import Any
from unittest.mock import AsyncMock, patch

from aiosunshine import (
    App,
    ClientIdentity,
    GameStreamApp,
    PairedClient,
    PairingResult,
    PendingPairing,
    Release,
    ServerInfo,
    SystemInfo,
)
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.sunshine.const import (
    CONF_CLIENT_CERTIFICATE,
    CONF_CLIENT_PRIVATE_KEY,
    CONF_CLIENT_UNIQUE_ID,
    CONF_CLIENT_UUID,
    CONF_SERVER_CERTIFICATE,
    DOMAIN,
)

UNIQUE_ID = "0123456789ABCDEF"
MAC_ADDRESS = "00:1A:2B:3C:4D:5E"
COVER = b"\x89PNG\r\n\x1a\nsteam-big-picture"
STEAM_DECK_UUID = "6E3C3F47-8D5E-4C3B-9A1E-2F7D6B8C9A01"
TV_UUID = "1B2C3D4E-5F60-4718-89AB-CDEF01234567"
HOME_ASSISTANT_UUID = "9F8E7D6C-5B4A-4392-8170-6F5E4D3C2B1A"
CLIENT_IDENTITY = ClientIdentity(
    unique_id="a1b2c3d4e5f60718",
    certificate_pem="-----BEGIN CERTIFICATE-----\nclient\n-----END CERTIFICATE-----\n",
    private_key_pem="client-private-key",
)
SERVER_CERTIFICATE = "-----BEGIN CERTIFICATE-----\nserver\n-----END CERTIFICATE-----\n"
PAIRING_DATA = {
    CONF_CLIENT_UNIQUE_ID: CLIENT_IDENTITY.unique_id,
    CONF_CLIENT_CERTIFICATE: CLIENT_IDENTITY.certificate_pem,
    CONF_CLIENT_PRIVATE_KEY: CLIENT_IDENTITY.private_key_pem,
    CONF_SERVER_CERTIFICATE: SERVER_CERTIFICATE,
    CONF_CLIENT_UUID: HOME_ASSISTANT_UUID,
}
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
    """Mock the Sunshine client and the generation of the client identity."""
    with (
        patch(
            "custom_components.sunshine.SunshineClient", autospec=True
        ) as mock_client,
        patch(
            "custom_components.sunshine.config_flow.ClientIdentity.generate",
            return_value=CLIENT_IDENTITY,
        ),
    ):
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
            PairedClient(name="Home Assistant", uuid=HOME_ASSISTANT_UUID, enabled=True),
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
        client.get_paired_server_info.return_value = ServerInfo(
            unique_id=UNIQUE_ID,
            hostname="gaming-pc",
            current_app_id=881448767,
            https_port=47984,
            is_sunshine=True,
            mac_address=MAC_ADDRESS,
            paired=True,
        )
        client.get_app_list.return_value = [
            GameStreamApp(id=1520446137, title="Desktop", hdr_supported=False),
            GameStreamApp(id=881448767, title="Steam Big Picture", hdr_supported=True),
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
        client.pair_client.return_value = PairingResult(
            server_certificate_pem=SERVER_CERTIFICATE,
            client_uuid=HOME_ASSISTANT_UUID,
        )
        yield client


@pytest.fixture
def pairing_data() -> dict[str, Any]:
    """Return the pairing data of the config entry. Parametrize to change it."""
    return PAIRING_DATA


@pytest.fixture
def mock_config_entry(pairing_data: dict[str, Any]) -> MockConfigEntry:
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
            **pairing_data,
        },
    )
