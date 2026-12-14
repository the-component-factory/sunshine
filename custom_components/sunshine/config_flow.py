"""Config flow for the Sunshine integration."""

from collections.abc import Mapping
from typing import Any

from aiosunshine import (
    ClientIdentity,
    PairingResult,
    ServerInfo,
    SunshineAuthenticationError,
    SunshineClient,
    SunshineConnectionError,
    SunshineError,
    SunshinePairingError,
    SunshinePairingInProgressError,
    SunshinePairingNotGenuineError,
    SunshinePairingTimeoutError,
    SunshinePairingUnsupportedError,
    SunshinePairingWrongPinError,
)
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.data_entry_flow import section
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo
import probatio

from . import create_client
from .const import (
    CONF_CLIENT_CERTIFICATE,
    CONF_CLIENT_PRIVATE_KEY,
    CONF_CLIENT_UNIQUE_ID,
    CONF_CLIENT_UUID,
    CONF_PORT_SETTINGS,
    CONF_SERVER_CERTIFICATE,
    DEFAULT_PORT,
    DOMAIN,
    LOGGER,
    PAIRING_CLIENT_NAME,
)

PORT_SETTINGS_SECTION = section(
    probatio.Schema({probatio.Required(CONF_PORT, default=DEFAULT_PORT): cv.port}),
    {"collapsed": True},
)

PASSWORD_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))

STEP_USER_DATA_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_HOST): str,
        probatio.Required(CONF_USERNAME): str,
        probatio.Required(CONF_PASSWORD): PASSWORD_SELECTOR,
        probatio.Required(CONF_PORT_SETTINGS): PORT_SETTINGS_SECTION,
    }
)

STEP_RECONFIGURE_DATA_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_HOST): str,
        probatio.Required(CONF_PORT_SETTINGS): PORT_SETTINGS_SECTION,
    }
)

STEP_CREDENTIALS_DATA_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_USERNAME): str,
        probatio.Required(CONF_PASSWORD): PASSWORD_SELECTOR,
    }
)


class SunshineConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Sunshine."""

    _discovered_host: str
    _discovered_port: int

    async def _async_validate(
        self, data: dict[str, Any]
    ) -> tuple[ServerInfo | None, dict[str, str]]:
        """Check that Sunshine is reachable and the credentials work."""
        client = create_client(self.hass, data)
        try:
            info = await client.get_server_info()
            await client.get_system_info()
        except SunshineAuthenticationError:
            return None, {"base": "invalid_auth"}
        except SunshineConnectionError:
            return None, {"base": "cannot_connect"}
        except SunshineError:
            LOGGER.exception("Unexpected error")
            return None, {"base": "unknown"}
        return info, {}

    async def _async_pair(
        self, data: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, dict[str, str]]:
        """Pair Home Assistant with Sunshine as a GameStream client.

        Return the entry data of the pairing. The data is empty when Sunshine
        is too old to pair, because all other features work without pairing.
        """
        identity = await self.hass.async_add_executor_job(ClientIdentity.generate)
        client = create_client(self.hass, data)
        try:
            result, errors = await self._async_pair_client(client, identity)
        except SunshinePairingUnsupportedError:
            LOGGER.debug("Sunshine is too old to pair, continuing without pairing")
            return {}, {}
        except SunshineAuthenticationError:
            return None, {"base": "invalid_auth"}
        except SunshineConnectionError:
            return None, {"base": "cannot_connect"}
        except SunshineError:
            LOGGER.exception("Unexpected error")
            return None, {"base": "unknown"}
        if result is None:
            return None, errors
        return {
            CONF_CLIENT_UNIQUE_ID: identity.unique_id,
            CONF_CLIENT_CERTIFICATE: identity.certificate_pem,
            CONF_CLIENT_PRIVATE_KEY: identity.private_key_pem,
            CONF_SERVER_CERTIFICATE: result.server_certificate_pem,
            CONF_CLIENT_UUID: result.client_uuid,
        }, {}

    async def _async_pair_client(
        self, client: SunshineClient, identity: ClientIdentity
    ) -> tuple[PairingResult | None, dict[str, str]]:
        """Pair the identity and return the result or the pairing error.

        Errors that are not pairing errors, such as a lost connection, pass
        through to the caller.
        """
        try:
            result = await client.pair_client(identity, name=PAIRING_CLIENT_NAME)
        except SunshinePairingWrongPinError:
            error = "pairing_wrong_pin"
        except SunshinePairingNotGenuineError:
            error = "pairing_not_genuine"
        except SunshinePairingInProgressError:
            error = "pairing_in_progress"
        except SunshinePairingTimeoutError:
            error = "pairing_timeout"
        except SunshinePairingError:
            error = "pairing_failed"
        else:
            return result, {}
        return None, {"base": error}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the user step."""
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {
                CONF_HOST: user_input[CONF_HOST],
                CONF_USERNAME: user_input[CONF_USERNAME],
                CONF_PASSWORD: user_input[CONF_PASSWORD],
                CONF_PORT: user_input[CONF_PORT_SETTINGS][CONF_PORT],
            }
            info, errors = await self._async_validate(data)
            if info is not None:
                await self.async_set_unique_id(info.unique_id)
                self._abort_if_unique_id_configured()
                pairing, errors = await self._async_pair(data)
                if pairing is not None:
                    return self.async_create_entry(
                        title=info.hostname, data=data | pairing
                    )

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                STEP_USER_DATA_SCHEMA, user_input
            ),
            errors=errors,
        )

    async def async_step_zeroconf(
        self, discovery_info: ZeroconfServiceInfo
    ) -> ConfigFlowResult:
        """Handle a Sunshine host found with zeroconf."""
        # Sunshine announces its base port, the same port the user can set.
        self._discovered_host = discovery_info.host
        self._discovered_port = discovery_info.port or DEFAULT_PORT
        client = create_client(
            self.hass,
            {CONF_HOST: self._discovered_host, CONF_PORT: self._discovered_port},
        )
        try:
            info = await client.get_server_info()
        except SunshineError:
            return self.async_abort(reason="cannot_connect")
        if not info.is_sunshine:
            return self.async_abort(reason="not_sunshine")

        await self.async_set_unique_id(info.unique_id)
        self._abort_if_unique_id_configured(
            updates={CONF_HOST: self._discovered_host, CONF_PORT: self._discovered_port}
        )
        self.context["title_placeholders"] = {"name": info.hostname}
        return await self.async_step_zeroconf_confirm()

    async def async_step_zeroconf_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the Web UI credentials of a discovered host."""
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {
                CONF_HOST: self._discovered_host,
                CONF_USERNAME: user_input[CONF_USERNAME],
                CONF_PASSWORD: user_input[CONF_PASSWORD],
                CONF_PORT: self._discovered_port,
            }
            info, errors = await self._async_validate(data)
            if info is not None:
                pairing, errors = await self._async_pair(data)
                if pairing is not None:
                    return self.async_create_entry(
                        title=info.hostname, data=data | pairing
                    )

        return self.async_show_form(
            step_id="zeroconf_confirm",
            data_schema=self.add_suggested_values_to_schema(
                STEP_CREDENTIALS_DATA_SCHEMA, user_input
            ),
            description_placeholders=self.context["title_placeholders"],
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Handle a rejected login."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for new Web UI credentials."""
        errors: dict[str, str] = {}
        reauth_entry = self._get_reauth_entry()
        if user_input is not None:
            info, errors = await self._async_validate(
                {**reauth_entry.data, **user_input}
            )
            if info is not None:
                await self.async_set_unique_id(info.unique_id)
                self._abort_if_unique_id_mismatch()
                return self.async_update_reload_and_abort(
                    reauth_entry, data_updates=user_input
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=self.add_suggested_values_to_schema(
                STEP_CREDENTIALS_DATA_SCHEMA,
                user_input or {CONF_USERNAME: reauth_entry.data[CONF_USERNAME]},
            ),
            description_placeholders={"name": reauth_entry.title},
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the host or port of a Sunshine host."""
        errors: dict[str, str] = {}
        reconfigure_entry = self._get_reconfigure_entry()
        if user_input is not None:
            data_updates = {
                CONF_HOST: user_input[CONF_HOST],
                CONF_PORT: user_input[CONF_PORT_SETTINGS][CONF_PORT],
            }
            data = {**reconfigure_entry.data, **data_updates}
            info, errors = await self._async_validate(data)
            if info is not None:
                await self.async_set_unique_id(info.unique_id)
                self._abort_if_unique_id_mismatch()
                # The pairing belongs to the Sunshine installation, not to the
                # address. Pair only an entry that has no pairing yet.
                pairing: dict[str, Any] | None = {}
                if CONF_CLIENT_CERTIFICATE not in reconfigure_entry.data:
                    pairing, errors = await self._async_pair(data)
                if pairing is not None:
                    return self.async_update_reload_and_abort(
                        reconfigure_entry, data_updates=data_updates | pairing
                    )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                STEP_RECONFIGURE_DATA_SCHEMA,
                user_input
                or {
                    CONF_HOST: reconfigure_entry.data[CONF_HOST],
                    CONF_PORT_SETTINGS: {CONF_PORT: reconfigure_entry.data[CONF_PORT]},
                },
            ),
            description_placeholders={"name": reconfigure_entry.title},
            errors=errors,
        )
