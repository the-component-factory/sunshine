# Sunshine for Home Assistant

A Home Assistant custom integration for [Sunshine](https://github.com/LizardByte/Sunshine), the self-hosted game stream host for Moonlight clients.

## Features

- **App running** binary sensor: on while Sunshine runs an app. The app keeps running after Moonlight disconnects, until you quit it or press **Close app**.
- **Current app** sensor: the name of the app that Sunshine runs. It is unknown when no app runs, or when the integration cannot find the name of the app.
- **Current app cover** image: the cover image of the app that Sunshine runs. It shows nothing when no app runs, when the app uses the default image of Sunshine, or when the integration cannot find the app.
- **App** select: shows the app that Sunshine runs. Select an app to start it on the computer. Moonlight does not have to stream. Only a paired host has this entity. See [Pairing](#pairing).
- **Close app** button: stops the app that streams.
- **Restart** button: restarts Sunshine.
- **Access** switch for each paired Moonlight client: turn it off to block the client. Sunshine then ends the stream of that client. Home Assistant adds a switch when you pair a new client and removes it when you unpair the client.
- **Sunshine version** update entity: shows the installed version of Sunshine and the latest release on GitHub, with the release notes. It does not install updates. Use the Sunshine installer or your package manager to update.
- **Pairing request** event: fires when a Moonlight client asks to pair. The event has the name and the address of the client, and the pairing ID. Each request fires once.
- **Pair** and **Cancel pairing** actions: enter the PIN that Moonlight shows, or reject the request. See [Actions](#actions).

The integration polls Sunshine every 10 seconds. It checks the installed version and the latest release every 3 hours.

To find the latest release, the integration sends a request to GitHub (`api.github.com`). This request does not contain your Sunshine credentials. If GitHub is not available, only the update entity becomes unavailable. The other entities keep working.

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

### Pairing

During setup, Home Assistant pairs with Sunshine as a Moonlight client named **Home Assistant**. You do not enter a PIN. Home Assistant uses the Web UI login to enter its own PIN. Sunshine shows a short "PIN required" notification on the computer while it pairs.

The pairing lets Home Assistant use the GameStream API of Sunshine, like a Moonlight client does. Home Assistant uses it for the **App** select and to read the MAC address of the computer. Home Assistant gets a **Home Assistant access** switch, in the configuration entities of the device. If you turn it off, Sunshine blocks Home Assistant as a client, and the **App** select cannot start apps. The other entities keep working.

Home Assistant stores the MAC address of the computer and adds it to the device. Use the [Wake on LAN](https://www.home-assistant.io/integrations/wake_on_lan/) integration to turn on the computer before you start an app.

Pairing needs Sunshine 2026.914.233613 or later. With an older version, Home Assistant adds the host without pairing. All the features above keep working. To pair after you update Sunshine, reconfigure the host: go to **Settings** > **Devices & services**, select **Sunshine**, select the three dots next to the host, and then select **Reconfigure**. Reconfigure pairs a host that is not paired yet.

## Actions

### `sunshine.pair`

Pairs a Moonlight client. When you select **Pair** in Moonlight, Moonlight shows a 4-digit PIN and waits. Send this PIN to Sunshine with this action.

| Field | Required | Description |
| --- | --- | --- |
| `config_entry_id` | Yes | The Sunshine host. |
| `pin` | Yes | The 4-digit PIN that Moonlight shows. |
| `pairing_id` | No | The ID of the pairing request, from the **Pairing request** event. Leave it empty if only one client waits to pair. |
| `name` | No | The name that Sunshine stores for the client. The default is the name that Moonlight sends. |

### `sunshine.cancel_pairing`

Rejects a pairing request. Moonlight then shows that pairing failed.

| Field | Required | Description |
| --- | --- | --- |
| `config_entry_id` | Yes | The Sunshine host. |
| `pairing_id` | No | The ID of the pairing request. Leave it empty if only one client waits to pair. |

## Use cases

- Set screen time for your kids. Turn off the access switch of their device at bedtime, and turn it on again in the morning.
- Save power. Close the app that runs on the gaming PC when nobody is home.
- Start a game from an automation. For example, start Steam Big Picture when you turn on the TV, so the game is ready when you pick up the controller.
- Know when someone plays. Get a notification when an app starts, or show the **App running** state on a dashboard.
- Pair a new Moonlight client from your phone. Get a notification when the client asks to pair, and reply with the PIN.
- Fix a stuck host. Press **Restart** to restart Sunshine without access to the computer.

## Examples

The entity IDs below are for a host with the name "Gaming PC" and a Moonlight client with the name "Steam Deck". Your entity IDs use the names of your host and clients.

### Block a client at bedtime

This automation blocks the Steam Deck at 21:00. If it streams, Sunshine ends the stream. At 07:00, the automation allows the Steam Deck again.

```yaml
automation:
  - alias: "Block the Steam Deck at bedtime"
    triggers:
      - trigger: time
        at: "21:00:00"
    actions:
      - action: switch.turn_off
        target:
          entity_id: switch.gaming_pc_steam_deck_access
  - alias: "Allow the Steam Deck in the morning"
    triggers:
      - trigger: time
        at: "07:00:00"
    actions:
      - action: switch.turn_on
        target:
          entity_id: switch.gaming_pc_steam_deck_access
```

### Close the app when nobody is home

The app keeps running after Moonlight disconnects. This automation closes it 15 minutes after the last person leaves home.

```yaml
automation:
  - alias: "Close the Sunshine app when nobody is home"
    triggers:
      - trigger: numeric_state
        entity_id: zone.home
        below: 1
        for:
          minutes: 15
    conditions:
      - condition: state
        entity_id: binary_sensor.gaming_pc_app_running
        state: "on"
    actions:
      - action: button.press
        target:
          entity_id: button.gaming_pc_close_app
```

### Start an app when the TV turns on

This automation starts Steam Big Picture when the living room TV turns on and no app runs. Replace `media_player.living_room_tv` with your TV.

```yaml
automation:
  - alias: "Start Steam Big Picture when the TV turns on"
    triggers:
      - trigger: state
        entity_id: media_player.living_room_tv
        from: "off"
        to: "on"
    conditions:
      - condition: state
        entity_id: binary_sensor.gaming_pc_app_running
        state: "off"
    actions:
      - action: select.select_option
        target:
          entity_id: select.gaming_pc_app
        data:
          option: "Steam Big Picture"
```

### Send a notification when an app starts

```yaml
automation:
  - alias: "Notify when an app starts on the gaming PC"
    triggers:
      - trigger: state
        entity_id: binary_sensor.gaming_pc_app_running
        from: "off"
        to: "on"
    actions:
      - action: notify.notify
        data:
          message: "An app started on the gaming PC."
```

### Pair a Moonlight client from a phone notification

When a Moonlight client asks to pair, this automation sends a notification to the Home Assistant Companion app. Reply to the notification with the PIN that Moonlight shows. Replace `notify.mobile_app_my_phone` with the notify action of your phone.

```yaml
automation:
  - alias: "Pair a Moonlight client from my phone"
    mode: parallel
    triggers:
      - trigger: event.received
        target:
          entity_id: event.gaming_pc_pairing_request
        options:
          event_type:
            - requested
    actions:
      - variables:
          pairing_id: "{{ trigger.to_state.attributes.pairing_id }}"
          reply_action: "SUNSHINE_PAIR_{{ pairing_id }}"
      - action: notify.mobile_app_my_phone
        data:
          title: "Moonlight pairing request"
          message: >-
            {{ trigger.to_state.attributes.client_name }}
            ({{ trigger.to_state.attributes.address }}) asks to pair with the gaming PC.
          data:
            actions:
              - action: "{{ reply_action }}"
                title: "Pair"
                behavior: textInput
                textInputButtonTitle: "Pair"
                textInputPlaceholder: "PIN"
      - wait_for_trigger:
          - trigger: event
            event_type: mobile_app_notification_action
            event_data:
              action: "{{ reply_action }}"
        timeout:
          minutes: 5
        continue_on_timeout: false
      - action: sunshine.pair
        data:
          config_entry_id: "{{ config_entry_id('event.gaming_pc_pairing_request') }}"
          pairing_id: "{{ pairing_id }}"
          pin: "{{ wait.trigger.event.data.reply_text }}"
```

## Limitations

- The **Sunshine version** entity can show an old installed version for up to 3 hours after you update Sunshine.
- Sunshine reports only an app ID. The integration computes the ID of each app the same way Sunshine does, to find the name and to start the app. The **Current app** sensor is unknown, the **Current app cover** image shows nothing, and the **App** select cannot start the app in these cases:
  - Sunshine cannot read the cover image of the app.
  - The name or the cover image path of the app contains an environment variable.
- The integration gets the app list at setup, and again when Sunshine runs an app that is not in the list. To show apps that you added or changed in Sunshine, reload the host.
- The **App** select starts an app only when no app runs. Sunshine does not start a second app. Close the running app first.
- The **Pairing request** event can fire up to 10 seconds after Moonlight asks to pair, because the integration polls Sunshine.
- When pairing fails, the **Pair** action can take 10 seconds to report the error. Sunshine waits for Moonlight before it answers.

## Troubleshooting

### Failed to connect

Home Assistant cannot reach Sunshine. Do these checks:

1. Make sure that Sunshine runs on the computer.
2. Make sure that the host is correct. Use an IP address if the hostname does not resolve.
3. Make sure that the port is the Port setting in Sunshine. The default is 47989.
   To change the host or port of a configured host, go to **Settings** > **Devices & services**, select **Sunshine**, select the three dots next to the host, and then select **Reconfigure**.
4. Make sure that the firewall on the computer allows connections from Home Assistant. The integration uses these ports:
   - The base port (default 47989) over HTTP. This port gives the server information and needs no login.
   - The base port + 1 (default 47990) over HTTPS. This is the Web UI port. It gives the client list and the controls.
   - The base port - 5 (default 47984) over HTTPS, only when Home Assistant is paired. The **App** select uses this port.

The Web UI uses a self-signed certificate. The integration accepts this certificate. You do not have to replace it.

### Invalid authentication

Sunshine rejected the username or password. Use the credentials that you use to log in to the Sunshine Web UI. These are not the credentials of the computer or of a Moonlight client.

If you did not set a username in Sunshine yet, Sunshine sends all requests to its welcome page. Open the Web UI at `https://<host>:47990`, create a username and a password, and then add the integration.

If you change the credentials in Sunshine after setup, Sunshine rejects the old login. Home Assistant then asks you for the new credentials. Go to **Settings** > **Devices & services** and follow the prompt on the Sunshine card.

### App running stays on

This is the expected behavior. Sunshine reports that an app runs, not that a stream is active. The app keeps running after Moonlight disconnects. To stop it, quit the app in Moonlight or press **Close app**.

### An app does not start

The **App** select shows an error that tells the cause:

- **Sunshine already runs an app**: Sunshine starts an app only when no app runs. Press **Close app**, and then select the app again.
- **Access is turned off**: turn on the **Home Assistant access** switch in the configuration entities of the device.
- **Not paired**: Sunshine does not know Home Assistant as a client anymore, for example after you removed it from the client list. Home Assistant shows a repair to pair again.
- **Different certificate**: Sunshine made a new certificate, for example after you reinstalled it. Home Assistant shows a repair to pair again.
- **Sunshine did not launch the app**: Sunshine has no display or encoder for the app. Make sure that a display is connected to the computer, or that a virtual display is set up. If you changed the app in Sunshine, reload the host.

To pair again after **Not paired** or **Different certificate**, go to **Settings** > **System** > **Repairs**, select the Sunshine repair, and then select **Submit**. Home Assistant pairs with a new client identity and reloads the host. Home Assistant also shows the repair when it finds the problem at startup. It does not show the repair when you turned off the access of Home Assistant in Sunshine.

### Sunshine version is unavailable

The update check failed. Home Assistant tries again after 3 hours. Make sure that Home Assistant can connect to `api.github.com`. GitHub allows 60 requests per hour from one IP address without a login. Other devices on your network that use the GitHub API share this limit.

### Pairing failed

Sunshine did not pair the client. Do these checks:

1. Make sure that you entered the PIN that Moonlight shows now. Moonlight shows a new PIN each time you select **Pair**.
2. Make sure that Moonlight still shows the PIN. If Moonlight shows that pairing failed, select **Pair** in Moonlight again and use the new PIN.

### Pairing with Home Assistant failed

Home Assistant could not pair with Sunshine during setup or reconfigure. Do these checks:

1. Try again. Pairing must complete within 30 seconds.
2. If Sunshine has too many open pairing requests, wait 5 minutes. Sunshine drops open requests after 5 minutes.
3. If the error says that Sunshine did not accept the PIN, make sure that nobody enters a PIN in the Sunshine Web UI at the same time.
4. If the error says that the host did not prove that it owns its certificate, make sure that the host address points to the computer that runs Sunshine, and not to a proxy.

### Home Assistant does not find the host

Sunshine announces itself with zeroconf (`_nvstream._tcp`). Discovery does not work in these cases:

- Home Assistant and the computer are on different networks or VLANs. mDNS traffic does not cross networks by default.
- The firewall on the computer blocks mDNS (UDP port 5353).
- The host is not Sunshine. Home Assistant ignores other GameStream hosts.

You can always add the host by hand. See [Configuration](#configuration).

## Removal

1. Go to **Settings** > **Devices & services** and select **Sunshine**.
2. Select the three dots next to the host, and then select **Delete**.
3. Optional: to remove the integration files, go to **Settings** > **Marketplace**, open **Sunshine**, and select **Remove**. Then restart Home Assistant.

Moonlight clients that you blocked stay blocked. To allow them again, use the Sunshine Web UI.

When you delete the host, Home Assistant unpairs itself from Sunshine. If Sunshine is offline at that time, Home Assistant stays paired. To unpair it, open the Sunshine Web UI, go to the client list, and remove the client named **Home Assistant**.
