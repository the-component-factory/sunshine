"""Actions for the Sunshine integration."""

from enum import StrEnum

from aiosunshine import PendingPairing, SunshineError
from homeassistant.const import CommonServiceArgument
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv, service
import probatio

from .const import DOMAIN
from .coordinator import SunshineConfigEntry, SunshineCoordinator


class SunshineService(StrEnum):
    """Action names for Sunshine."""

    CANCEL_PAIRING = "cancel_pairing"
    PAIR = "pair"


class SunshineServiceArgument(StrEnum):
    """Action field names for Sunshine."""

    NAME = "name"
    PAIRING_ID = "pairing_id"
    PIN = "pin"


SERVICE_PAIR_SCHEMA = probatio.Schema(
    {
        probatio.Required(CommonServiceArgument.CONFIG_ENTRY_ID): cv.string,
        # A template that renders "1234" gives an int, so coerce to a string.
        probatio.Required(SunshineServiceArgument.PIN): probatio.All(
            cv.string, probatio.Match(r"\A[0-9]{4}\Z")
        ),
        probatio.Optional(SunshineServiceArgument.PAIRING_ID): cv.string,
        probatio.Optional(SunshineServiceArgument.NAME): cv.string,
    }
)

SERVICE_CANCEL_PAIRING_SCHEMA = probatio.Schema(
    {
        probatio.Required(CommonServiceArgument.CONFIG_ENTRY_ID): cv.string,
        probatio.Optional(SunshineServiceArgument.PAIRING_ID): cv.string,
    }
)


def _get_coordinator(call: ServiceCall) -> SunshineCoordinator:
    entry: SunshineConfigEntry = service.async_get_config_entry(
        call.hass, DOMAIN, call.data[CommonServiceArgument.CONFIG_ENTRY_ID]
    )
    return entry.runtime_data.coordinator


async def _async_get_pending_pairing(
    coordinator: SunshineCoordinator, call: ServiceCall
) -> PendingPairing:
    # Ask Sunshine directly, because the coordinator data can be 10 seconds
    # old and the user can act as soon as Moonlight shows the PIN.
    try:
        pairings = await coordinator.client.get_pending_pairings()
    except SunshineError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="update_failed"
        ) from err

    if (pairing_id := call.data.get(SunshineServiceArgument.PAIRING_ID)) is not None:
        for pairing in pairings:
            if pairing.id == pairing_id:
                return pairing
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="pairing_not_found",
            translation_placeholders={"pairing_id": pairing_id},
        )
    if not pairings:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="no_pending_pairing"
        )
    if len(pairings) > 1:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="multiple_pending_pairings"
        )
    return pairings[0]


async def _async_pair(call: ServiceCall) -> None:
    coordinator = _get_coordinator(call)
    pairing = await _async_get_pending_pairing(coordinator, call)
    try:
        await coordinator.client.pair(
            pairing.id,
            call.data[SunshineServiceArgument.PIN],
            call.data.get(SunshineServiceArgument.NAME, pairing.name),
        )
    # A failed handshake can also time out as a connection error, because
    # Sunshine answers only after its ping timeout.
    except SunshineError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="pairing_failed",
            translation_placeholders={"name": pairing.name},
        ) from err
    await coordinator.async_request_refresh()


async def _async_cancel_pairing(call: ServiceCall) -> None:
    coordinator = _get_coordinator(call)
    pairing = await _async_get_pending_pairing(coordinator, call)
    try:
        await coordinator.client.cancel_pairing(pairing.id)
    except SunshineError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="command_failed"
        ) from err
    await coordinator.async_request_refresh()


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the Sunshine actions."""
    hass.services.async_register(
        DOMAIN, SunshineService.PAIR, _async_pair, schema=SERVICE_PAIR_SCHEMA
    )
    hass.services.async_register(
        DOMAIN,
        SunshineService.CANCEL_PAIRING,
        _async_cancel_pairing,
        schema=SERVICE_CANCEL_PAIRING_SCHEMA,
    )
