"""Config flow for the Sunshine integration."""

from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.data_entry_flow import section
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo
import voluptuous as vol

from .api import (
    DEFAULT_PORT,
    ServerInfo,
    SunshineAuthError,
    SunshineClient,
    SunshineConnectionError,
    SunshineError,
)
from .const import CONF_PORT_SETTINGS, DOMAIN, LOGGER

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Required(CONF_USERNAME): str,
        vol.Required(CONF_PASSWORD): str,
        vol.Required(CONF_PORT_SETTINGS): section(
            vol.Schema({vol.Required(CONF_PORT, default=DEFAULT_PORT): cv.port}),
            {"collapsed": True},
        ),
    }
)

STEP_CREDENTIALS_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_USERNAME): str,
        vol.Required(CONF_PASSWORD): str,
    }
)


class SunshineConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Sunshine."""

    _discovered_host: str
    _discovered_port: int

    def _client(self, data: dict[str, Any]) -> SunshineClient:
        return SunshineClient(
            async_get_clientsession(self.hass, verify_ssl=False),
            data[CONF_HOST],
            data.get(CONF_USERNAME, ""),
            data.get(CONF_PASSWORD, ""),
            data[CONF_PORT],
        )

    async def _async_validate(
        self, data: dict[str, Any]
    ) -> tuple[ServerInfo | None, dict[str, str]]:
        """Check that Sunshine is reachable and the credentials work."""
        client = self._client(data)
        try:
            info = await client.get_server_info()
            await client.check_auth()
        except SunshineAuthError:
            return None, {"base": "invalid_auth"}
        except SunshineConnectionError:
            return None, {"base": "cannot_connect"}
        except SunshineError:
            LOGGER.exception("Unexpected error")
            return None, {"base": "unknown"}
        return info, {}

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
                return self.async_create_entry(title=info.hostname, data=data)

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
        client = self._client(
            {CONF_HOST: self._discovered_host, CONF_PORT: self._discovered_port}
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
                return self.async_create_entry(title=info.hostname, data=data)

        return self.async_show_form(
            step_id="zeroconf_confirm",
            data_schema=self.add_suggested_values_to_schema(
                STEP_CREDENTIALS_DATA_SCHEMA, user_input
            ),
            description_placeholders=self.context["title_placeholders"],
            errors=errors,
        )
