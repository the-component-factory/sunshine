"""Repairs for the Sunshine integration."""

from typing import Any

from aiosunshine import SunshineError
from homeassistant.components.repairs import RepairsFlow, RepairsFlowResult
from homeassistant.core import HomeAssistant
import probatio

from . import create_client
from .config_flow import async_pair
from .const import CONF_CLIENT_UUID, ISSUE_PAIRING, LOGGER
from .coordinator import SunshineConfigEntry


class PairingRepairFlow(RepairsFlow):
    """Pair Home Assistant with Sunshine again."""

    def __init__(self, entry_id: str) -> None:
        """Initialize the flow."""
        self._entry_id = entry_id

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Handle the first step of the fix flow."""
        return await self.async_step_confirm()

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Pair again when the user confirms."""
        entry: SunshineConfigEntry = self.hass.config_entries.async_get_known_entry(
            self._entry_id
        )
        errors: dict[str, str] = {}
        if user_input is not None:
            await self._async_unpair_old_client(entry)
            pairing, errors = await async_pair(self.hass, entry.data)
            if pairing == {}:
                # Pairing worked before, so Sunshine was downgraded.
                errors = {"base": "pairing_unsupported"}
            elif pairing is not None:
                self.hass.config_entries.async_update_entry(
                    entry, data={**entry.data, **pairing}
                )
                self.hass.config_entries.async_schedule_reload(entry.entry_id)
                return self.async_create_entry(data={})

        return self.async_show_form(
            step_id="confirm",
            data_schema=probatio.Schema({}),
            description_placeholders={"name": entry.title},
            errors=errors,
        )

    async def _async_unpair_old_client(self, entry: SunshineConfigEntry) -> None:
        # The old pairing does not work anymore, so nothing is lost if the new
        # pairing fails. Removing it keeps a second Home Assistant client out
        # of the Sunshine client list.
        if not (client_uuid := entry.data.get(CONF_CLIENT_UUID)):
            return
        client = create_client(self.hass, entry.data)
        try:
            clients = await client.get_paired_clients()
            if any(paired.uuid == client_uuid for paired in clients):
                await client.unpair_client(client_uuid)
        except SunshineError as err:
            LOGGER.debug("Could not unpair the old Home Assistant client: %s", err)


async def async_create_fix_flow(
    hass: HomeAssistant,
    issue_id: str,
    data: dict[str, str | int | float | None] | None,
) -> RepairsFlow:
    """Create the fix flow of a repair issue."""
    return PairingRepairFlow(issue_id.removeprefix(f"{ISSUE_PAIRING}_"))
