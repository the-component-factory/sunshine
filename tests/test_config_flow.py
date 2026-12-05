"""Tests for the Sunshine config flow."""

from ipaddress import ip_address
from typing import Any
from unittest.mock import AsyncMock

from aiosunshine import (
    ServerInfo,
    SunshineAuthenticationError,
    SunshineConnectionError,
    SunshineError,
    SunshinePairingError,
    SunshinePairingInProgressError,
    SunshinePairingNotGenuineError,
    SunshinePairingTimeoutError,
    SunshinePairingUnsupportedError,
    SunshinePairingWrongPinError,
)
from homeassistant.config_entries import SOURCE_USER, SOURCE_ZEROCONF
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.sunshine.const import (
    CONF_CLIENT_UUID,
    CONF_MAC,
    CONF_PORT_SETTINGS,
    DOMAIN,
)

from . import setup_integration
from .conftest import (
    CLIENT_IDENTITY,
    HOME_ASSISTANT_UUID,
    MAC_ADDRESS,
    PAIRING_DATA,
    UNIQUE_ID,
)

USER_INPUT = {
    CONF_HOST: "192.168.1.2",
    CONF_USERNAME: "user",
    CONF_PASSWORD: "pass",
    CONF_PORT_SETTINGS: {CONF_PORT: 48000},
}


@pytest.mark.usefixtures("mock_setup_entry")
async def test_full_flow(hass: HomeAssistant, mock_sunshine_client: AsyncMock) -> None:
    """Test the full user flow with a custom port."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "gaming-pc"
    assert result["result"].unique_id == UNIQUE_ID
    assert result["data"] == {
        CONF_HOST: "192.168.1.2",
        CONF_USERNAME: "user",
        CONF_PASSWORD: "pass",
        CONF_PORT: 48000,
        **PAIRING_DATA,
    }
    mock_sunshine_client.pair_client.assert_awaited_once_with(
        CLIENT_IDENTITY, name="Home Assistant"
    )


@pytest.mark.usefixtures("mock_setup_entry")
async def test_default_port(
    hass: HomeAssistant, mock_sunshine_client: AsyncMock
) -> None:
    """Test that the port settings section defaults to Sunshine's port."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {**USER_INPUT, CONF_PORT_SETTINGS: {}},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_PORT] == 47989


@pytest.mark.parametrize(
    ("method", "exception", "error"),
    [
        pytest.param(
            "get_server_info",
            SunshineConnectionError,
            "cannot_connect",
            id="cannot_connect",
        ),
        pytest.param(
            "get_system_info",
            SunshineAuthenticationError,
            "invalid_auth",
            id="invalid_auth",
        ),
        pytest.param("get_server_info", SunshineError, "unknown", id="unknown"),
    ],
)
@pytest.mark.usefixtures("mock_setup_entry")
async def test_flow_errors(
    hass: HomeAssistant,
    mock_sunshine_client: AsyncMock,
    method: str,
    exception: type[Exception],
    error: str,
) -> None:
    """Test that the flow shows an error and can recover."""
    getattr(mock_sunshine_client, method).side_effect = exception
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}

    getattr(mock_sunshine_client, method).side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


PAIRING_ERRORS = [
    pytest.param(SunshinePairingWrongPinError, "pairing_wrong_pin", id="wrong_pin"),
    pytest.param(
        SunshinePairingNotGenuineError, "pairing_not_genuine", id="not_genuine"
    ),
    pytest.param(
        SunshinePairingInProgressError, "pairing_in_progress", id="in_progress"
    ),
    pytest.param(SunshinePairingTimeoutError, "pairing_timeout", id="timeout"),
    pytest.param(SunshinePairingError, "pairing_failed", id="pairing_failed"),
    pytest.param(SunshineAuthenticationError, "invalid_auth", id="invalid_auth"),
    pytest.param(SunshineConnectionError, "cannot_connect", id="cannot_connect"),
    pytest.param(SunshineError, "unknown", id="unknown"),
]


@pytest.mark.parametrize(("exception", "error"), PAIRING_ERRORS)
@pytest.mark.usefixtures("mock_setup_entry")
async def test_pairing_errors(
    hass: HomeAssistant,
    mock_sunshine_client: AsyncMock,
    exception: type[Exception],
    error: str,
) -> None:
    """Test that a failed pairing shows an error and can recover."""
    mock_sunshine_client.pair_client.side_effect = exception
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}

    mock_sunshine_client.pair_client.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        CONF_HOST: "192.168.1.2",
        CONF_USERNAME: "user",
        CONF_PASSWORD: "pass",
        CONF_PORT: 48000,
        **PAIRING_DATA,
    }


@pytest.mark.usefixtures("mock_setup_entry")
async def test_pairing_unsupported(
    hass: HomeAssistant, mock_sunshine_client: AsyncMock
) -> None:
    """Test that a Sunshine version that cannot pair is added without pairing."""
    mock_sunshine_client.pair_client.side_effect = SunshinePairingUnsupportedError
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        CONF_HOST: "192.168.1.2",
        CONF_USERNAME: "user",
        CONF_PASSWORD: "pass",
        CONF_PORT: 48000,
    }


@pytest.mark.usefixtures("mock_sunshine_client")
async def test_already_configured(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """Test that the same host cannot be added twice."""
    mock_config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


ZEROCONF_DISCOVERY = ZeroconfServiceInfo(
    ip_address=ip_address("192.168.1.3"),
    ip_addresses=[ip_address("192.168.1.3")],
    hostname="gaming-pc.local.",
    name="gaming-pc._nvstream._tcp.local.",
    port=48000,
    type="_nvstream._tcp.local.",
    properties={},
)


@pytest.mark.usefixtures("mock_setup_entry")
async def test_zeroconf_flow(
    hass: HomeAssistant, mock_sunshine_client: AsyncMock
) -> None:
    """Test adding a discovered Sunshine host."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=ZEROCONF_DISCOVERY
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "zeroconf_confirm"
    assert result["description_placeholders"] == {"name": "gaming-pc"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_USERNAME: "user", CONF_PASSWORD: "pass"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "gaming-pc"
    assert result["result"].unique_id == UNIQUE_ID
    assert result["data"] == {
        CONF_HOST: "192.168.1.3",
        CONF_USERNAME: "user",
        CONF_PASSWORD: "pass",
        CONF_PORT: 48000,
        **PAIRING_DATA,
    }


@pytest.mark.usefixtures("mock_setup_entry")
async def test_zeroconf_invalid_auth(
    hass: HomeAssistant, mock_sunshine_client: AsyncMock
) -> None:
    """Test that wrong credentials for a discovered host can be fixed."""
    mock_sunshine_client.get_system_info.side_effect = SunshineAuthenticationError
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=ZEROCONF_DISCOVERY
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_USERNAME: "user", CONF_PASSWORD: "wrong"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}

    mock_sunshine_client.get_system_info.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_USERNAME: "user", CONF_PASSWORD: "pass"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.usefixtures("mock_setup_entry")
async def test_zeroconf_pairing_error(
    hass: HomeAssistant, mock_sunshine_client: AsyncMock
) -> None:
    """Test that a failed pairing of a discovered host can be retried."""
    mock_sunshine_client.pair_client.side_effect = SunshinePairingTimeoutError
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=ZEROCONF_DISCOVERY
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_USERNAME: "user", CONF_PASSWORD: "pass"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "pairing_timeout"}

    mock_sunshine_client.pair_client.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_USERNAME: "user", CONF_PASSWORD: "pass"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        CONF_HOST: "192.168.1.3",
        CONF_USERNAME: "user",
        CONF_PASSWORD: "pass",
        CONF_PORT: 48000,
        **PAIRING_DATA,
    }


async def test_zeroconf_already_configured(
    hass: HomeAssistant,
    mock_sunshine_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test that discovery updates the host and port of a known host."""
    mock_config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=ZEROCONF_DISCOVERY
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert mock_config_entry.data[CONF_HOST] == "192.168.1.3"
    assert mock_config_entry.data[CONF_PORT] == 48000


async def test_zeroconf_cannot_connect(
    hass: HomeAssistant, mock_sunshine_client: AsyncMock
) -> None:
    """Test that discovery aborts when the host cannot be reached."""
    mock_sunshine_client.get_server_info.side_effect = SunshineConnectionError
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=ZEROCONF_DISCOVERY
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "cannot_connect"


async def test_zeroconf_not_sunshine(
    hass: HomeAssistant, mock_sunshine_client: AsyncMock
) -> None:
    """Test that discovery ignores GameStream hosts that are not Sunshine."""
    mock_sunshine_client.get_server_info.return_value = ServerInfo(
        unique_id="FEDCBA9876543210",
        hostname="old-pc",
        current_app_id=0,
        https_port=47984,
        is_sunshine=False,
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=ZEROCONF_DISCOVERY
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "not_sunshine"


async def test_reauth_flow(
    hass: HomeAssistant,
    mock_sunshine_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test entering new credentials after a rejected login."""
    await setup_integration(hass, mock_config_entry)
    result = await mock_config_entry.start_reauth_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"

    mock_sunshine_client.get_system_info.side_effect = SunshineAuthenticationError
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_USERNAME: "user", CONF_PASSWORD: "wrong"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}

    mock_sunshine_client.get_system_info.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_USERNAME: "new-user", CONF_PASSWORD: "new-pass"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert mock_config_entry.data == {
        CONF_HOST: "192.168.1.2",
        CONF_USERNAME: "new-user",
        CONF_PASSWORD: "new-pass",
        CONF_PORT: 47989,
        **PAIRING_DATA,
        CONF_MAC: MAC_ADDRESS,
    }


async def test_reauth_unique_id_mismatch(
    hass: HomeAssistant,
    mock_sunshine_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test that reauth aborts when the host runs a different Sunshine."""
    await setup_integration(hass, mock_config_entry)
    result = await mock_config_entry.start_reauth_flow(hass)

    mock_sunshine_client.get_server_info.return_value = ServerInfo(
        unique_id="FEDCBA9876543210",
        hostname="other-pc",
        current_app_id=0,
        https_port=47984,
        is_sunshine=True,
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_USERNAME: "user", CONF_PASSWORD: "pass"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "unique_id_mismatch"


async def test_reconfigure_flow(
    hass: HomeAssistant,
    mock_sunshine_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test changing the host and port."""
    await setup_integration(hass, mock_config_entry)
    result = await mock_config_entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"

    mock_sunshine_client.get_server_info.side_effect = SunshineConnectionError
    reconfigure_input = {
        CONF_HOST: "192.168.1.5",
        CONF_PORT_SETTINGS: {CONF_PORT: 48000},
    }
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], reconfigure_input
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}

    mock_sunshine_client.get_server_info.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], reconfigure_input
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert mock_config_entry.data == {
        CONF_HOST: "192.168.1.5",
        CONF_USERNAME: "user",
        CONF_PASSWORD: "pass",
        CONF_PORT: 48000,
        **PAIRING_DATA,
        CONF_MAC: MAC_ADDRESS,
    }
    mock_sunshine_client.pair_client.assert_not_awaited()


@pytest.mark.parametrize(
    ("pairing_side_effect", "expected_pairing_data"),
    [
        pytest.param(None, PAIRING_DATA | {CONF_MAC: MAC_ADDRESS}, id="paired"),
        pytest.param(SunshinePairingUnsupportedError, {}, id="unsupported"),
    ],
)
@pytest.mark.parametrize("pairing_data", [{}])
async def test_reconfigure_pairs(
    hass: HomeAssistant,
    mock_sunshine_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
    pairing_side_effect: type[Exception] | None,
    expected_pairing_data: dict[str, Any],
) -> None:
    """Test that reconfigure pairs an entry that is not paired yet."""
    mock_sunshine_client.pair_client.side_effect = pairing_side_effect
    await setup_integration(hass, mock_config_entry)
    result = await mock_config_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_HOST: "192.168.1.2", CONF_PORT_SETTINGS: {CONF_PORT: 47989}},
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert mock_config_entry.data == {
        CONF_HOST: "192.168.1.2",
        CONF_USERNAME: "user",
        CONF_PASSWORD: "pass",
        CONF_PORT: 47989,
        **expected_pairing_data,
    }
    mock_sunshine_client.pair_client.assert_awaited_once_with(
        CLIENT_IDENTITY, name="Home Assistant"
    )


@pytest.mark.parametrize("pairing_data", [{}])
async def test_reconfigure_pairing_error(
    hass: HomeAssistant,
    mock_sunshine_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test that a failed pairing during reconfigure can be retried."""
    await setup_integration(hass, mock_config_entry)
    result = await mock_config_entry.start_reconfigure_flow(hass)

    mock_sunshine_client.pair_client.side_effect = SunshinePairingWrongPinError
    reconfigure_input = {
        CONF_HOST: "192.168.1.2",
        CONF_PORT_SETTINGS: {CONF_PORT: 47989},
    }
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], reconfigure_input
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "pairing_wrong_pin"}

    mock_sunshine_client.pair_client.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], reconfigure_input
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert mock_config_entry.data[CONF_CLIENT_UUID] == HOME_ASSISTANT_UUID


async def test_reconfigure_unique_id_mismatch(
    hass: HomeAssistant,
    mock_sunshine_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test that reconfigure aborts for a different Sunshine host."""
    await setup_integration(hass, mock_config_entry)
    result = await mock_config_entry.start_reconfigure_flow(hass)

    mock_sunshine_client.get_server_info.return_value = ServerInfo(
        unique_id="FEDCBA9876543210",
        hostname="other-pc",
        current_app_id=0,
        https_port=47984,
        is_sunshine=True,
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_HOST: "192.168.1.9", CONF_PORT_SETTINGS: {CONF_PORT: 47989}},
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "unique_id_mismatch"
    assert mock_config_entry.data[CONF_HOST] == "192.168.1.2"
