"""Fixtures for the Sunshine integration tests."""

from collections.abc import Generator
from unittest.mock import AsyncMock, patch

from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.sunshine.api import ServerInfo
from custom_components.sunshine.const import DOMAIN

UNIQUE_ID = "0123456789ABCDEF"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Enable loading custom integrations in all tests."""


@pytest.fixture
def mock_setup_entry() -> Generator[AsyncMock]:
    """Override async_setup_entry."""
    with patch(
        "custom_components.sunshine.async_setup_entry", return_value=True
    ) as mock_setup:
        yield mock_setup


@pytest.fixture
def mock_sunshine_client() -> Generator[AsyncMock]:
    """Mock the Sunshine client."""
    with (
        patch(
            "custom_components.sunshine.SunshineClient", autospec=True
        ) as mock_client,
        patch("custom_components.sunshine.config_flow.SunshineClient", new=mock_client),
    ):
        client = mock_client.return_value
        client.web_ui_url = "https://192.168.1.2:47990"
        client.get_server_info.return_value = ServerInfo(
            unique_id=UNIQUE_ID,
            hostname="gaming-pc",
            version="2025.628.4510",
            streaming=True,
            is_sunshine=True,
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
