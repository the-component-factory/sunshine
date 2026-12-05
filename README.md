# Sunshine for Home Assistant

A Home Assistant custom integration for [Sunshine](https://github.com/LizardByte/Sunshine), the self-hosted game stream host for Moonlight clients.

## Features

- **Streaming** binary sensor: on while an app streams.
- **Close app** button: stops the app that streams.
- **Restart** button: restarts Sunshine.

The integration polls Sunshine every 10 seconds.

## Installation

### HACS

1. In HACS, open the menu and select **Custom repositories**.
2. Add `https://github.com/the-component-factory/sunshine` with the type **Integration**.
3. Install **Sunshine** and restart Home Assistant.

### Manual

Copy `custom_components/sunshine` into the `custom_components` folder of your Home Assistant configuration. Then restart Home Assistant.

## Configuration

Go to **Settings** > **Devices & services** > **Add integration** and select **Sunshine**. Enter:

- **Host**: the hostname or IP address of the computer that runs Sunshine.
- **Username** and **Password**: the credentials of the Sunshine Web UI.

## Limitations

- Sunshine must use its default ports: 47989 (GameStream) and 47990 (Web UI).
- The integration does not show which app streams. Sunshine reports only an app ID, and the integration cannot map that ID to a name.
