# Sunshine for Home Assistant

A Home Assistant custom integration for [Sunshine](https://github.com/LizardByte/Sunshine), the self-hosted game stream host for Moonlight clients.

## Features

- **App running** binary sensor: on while Sunshine runs an app. The app keeps running after Moonlight disconnects, until you quit it or press **Close app**.
- **Close app** button: stops the app that streams.
- **Restart** button: restarts Sunshine.
- **Access** switch for each paired Moonlight client: turn it off to block the client. Sunshine then ends the stream of that client. Home Assistant adds a switch when you pair a new client and removes it when you unpair the client.

The integration polls Sunshine every 10 seconds.

## Installation

### Marketplace

1. In Home Assistant, go to **Settings** > **Marketplace**.
2. Add `https://github.com/the-component-factory/sunshine` as a custom repository with the type **Integration**.
3. Install **Sunshine**.

### Manual

Copy `custom_components/sunshine` into the `custom_components` folder of your Home Assistant configuration. Then restart Home Assistant.

## Configuration

Home Assistant finds Sunshine hosts on your network. When it finds one, it shows a **Discovered** card. Select **Add** and enter the username and password of the Sunshine Web UI.

To add a host by hand, go to **Settings** > **Devices & services** > **Add integration** and select **Sunshine**. Enter:

- **Host**: the hostname or IP address of the computer that runs Sunshine.
- **Username** and **Password**: the credentials of the Sunshine Web UI.
- **Port settings** > **Port**: the Port setting in Sunshine. The default is 47989. Change it only if you changed it in Sunshine.

## Limitations

- The integration does not show which app streams. Sunshine reports only an app ID, and the integration cannot map that ID to a name.
