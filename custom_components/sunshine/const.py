"""Constants for the Sunshine integration."""

import logging

DOMAIN = "sunshine"
CONF_PORT_SETTINGS = "port_settings"
LOGGER = logging.getLogger(__package__)

# Sunshine's default base port. The Web UI runs on the base port + 1.
DEFAULT_PORT = 47989
