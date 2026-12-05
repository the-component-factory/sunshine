"""Constants for the Sunshine integration."""

import logging

DOMAIN = "sunshine"
CONF_PORT_SETTINGS = "port_settings"
LOGGER = logging.getLogger(__package__)

# Sunshine's default base port. The Web UI runs on the base port + 1.
DEFAULT_PORT = 47989

# Home Assistant pairs with Sunshine as a GameStream client. The entry stores
# that client identity, the pinned server certificate and the client's UUID in
# the Web UI client list.
CONF_CLIENT_UNIQUE_ID = "client_unique_id"
CONF_CLIENT_CERTIFICATE = "client_certificate"
CONF_CLIENT_PRIVATE_KEY = "client_private_key"
CONF_SERVER_CERTIFICATE = "server_certificate"
CONF_CLIENT_UUID = "client_uuid"
# The MAC address that Sunshine reports to a paired client.
CONF_MAC = "mac"
PAIRING_CLIENT_NAME = "Home Assistant"
# The ID prefix of the repair issue that pairs Home Assistant again.
ISSUE_PAIRING = "pairing"
