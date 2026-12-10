# Stream Deck (MCP) for Home Assistant

Execute actions on your Elgato Stream Deck from Home Assistant, using the MCP server built into the
Stream Deck app since version 8.0.

Every action you place on the virtual **MCP Deck** in the Stream Deck app becomes a button entity in
Home Assistant. Pressing the button runs the action on your computer, exactly as if you had pressed
the key: hotkeys, multi-actions, OBS scenes, app launches, plugin actions, anything Stream Deck can do.

> This project is not affiliated with, endorsed by or supported by Elgato or Corsair.
> "Stream Deck" and "Elgato" are trademarks of Corsair Memory, Inc.

## Use cases

- Switch your monitor's input between PC and console from a dashboard or a voice assistant.
- Start a recording or change OBS scenes when an automation fires.
- Mute your microphone or switch audio devices when a meeting starts in your calendar.
- Run any hotkey or multi-action on your PC from your phone.

## Requirements

- Stream Deck app **8.0 or later** on Windows or macOS (a physical Stream Deck is not required).
- In Stream Deck: **Preferences → AI**, turn on the **HTTP server** (default port 29001), and keep the
  **MCP Deck** turned on.
- Home Assistant **2026.11** or later.

### Make Stream Deck reachable from Home Assistant

The Stream Deck app only accepts connections from the same computer (`127.0.0.1`) and has **no
authentication**. Forward the port on the computer that runs Stream Deck, and allow only your Home
Assistant host through the firewall.

**Windows** (PowerShell as administrator; replace the addresses with your computer's LAN address and
your Home Assistant address):

```powershell
netsh interface portproxy add v4tov4 listenaddress=192.168.1.50 listenport=29001 connectaddress=127.0.0.1 connectport=29001
New-NetFirewallRule -DisplayName "Stream Deck MCP (Home Assistant)" -Direction Inbound -Protocol TCP -LocalPort 29001 -RemoteAddress 192.168.1.10 -Action Allow -Profile Any
```

To undo:

```powershell
netsh interface portproxy delete v4tov4 listenaddress=192.168.1.50 listenport=29001
Remove-NetFirewallRule -DisplayName "Stream Deck MCP (Home Assistant)"
```

**macOS**: use any TCP forwarder that only listens for your Home Assistant host, for example
`socat TCP-LISTEN:29001,bind=<mac-lan-ip>,range=<ha-ip>/32,fork TCP:127.0.0.1:29001`, started by a
launchd agent.

Anyone who can reach this port can control Stream Deck, so never forward it to the internet.

## Installation

1. In Home Assistant, open the **Marketplace** (HACS), choose **Custom repositories**, and add
   `https://github.com/rvst1104/ha-streamdeck-mcp` as an **Integration**.
2. Install **Stream Deck (MCP)** and restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration** and pick **Stream Deck (MCP)**.

### Configuration parameters

| Parameter | Description |
|---|---|
| Host | LAN address of the computer running Stream Deck (where the port forwarding listens). |
| Port | Port of the forwarded MCP server, 29001 unless you changed it. |

To change them later, use **Reconfigure** on the integration entry. The entities keep their IDs.

## What you get

One device, **MCP Deck**, with one **button** per key on the MCP Deck. The button is named after the
key's title (or its action type and position when the key has no title) and has these attributes:

| Attribute | Content |
|---|---|
| `action_id` | ID of the action in Stream Deck |
| `action_type` | For example `Hotkey`, `Multi Action`, `Website` |
| `description` | The description you wrote for the key in Stream Deck, or the action's default description |

Only **keys** on the **MCP Deck** can be executed; dials, touch strips and keys on your physical Stream
Decks cannot. This is a rule of the Stream Deck app.

### Action: `streamdeck_mcp.execute_action`

Executes an action by its ID, for example from a script:

```yaml
action: streamdeck_mcp.execute_action
data:
  config_entry_id: 01JXXXXXXXXXXXXXXXXXXXXXXX
  action_id: 11111111-2222-4333-8444-555555555555
```

Usually `button.press` on the action's button is simpler:

```yaml
action: button.press
target:
  entity_id: button.mcp_deck_switch_to_xbox
```

## How data is updated

The integration keeps a notification stream open to Stream Deck. When you add, remove or change keys
on the MCP Deck, the buttons follow without restarting Home Assistant: new keys appear, removed keys
are deleted. Every 60 seconds it also checks that Stream Deck is still reachable. While it is not
(computer asleep, app closed), all buttons are unavailable; they come back as soon as the app answers
again.

## Known limitations

- Stream Deck must be running and the computer awake.
- Only keys on the MCP Deck can be executed (see above).
- Pressing keys on a Stream Deck does not send anything back to Home Assistant.
- The MCP server has no authentication; secure it with the firewall rule above.
- Each connection starts with a short, generic description of what this integration does
  (`generation_start`), which the Stream Deck app records for Elgato's analytics. It contains no
  names, addresses or IDs.

## Troubleshooting

- **"Failed to connect" while setting up**: from another computer, open
  `http://<host>:29001/mcp` in a browser. "Not Acceptable" or a JSON error means the forwarding works.
  A timeout means the forwarding or the firewall rule is missing, or the HTTP server in Stream Deck is
  off.
- **Buttons are unavailable**: the app is closed, the computer sleeps, or its IP address changed (use
  **Reconfigure**, and give the computer a fixed address in your router).
- **A key is missing**: only keys on the MCP Deck are listed, and only those whose controller is a key.
- Turn on debug logging for the integration in its menu to see the MCP traffic.

## Removal

1. **Settings → Devices & services → Stream Deck (MCP) → ⋮ → Delete**.
2. Uninstall it in the Marketplace and restart Home Assistant.
3. On the Stream Deck computer, remove the port forwarding and firewall rule (see above) and, if you no
   longer need it, turn off the HTTP server in Stream Deck.

## Development

Tests run in Docker because Home Assistant does not run on Windows:

```sh
scripts/test.sh -q
```

The client library lives in [python-streamdeck-mcp](https://github.com/rvst1104/python-streamdeck-mcp)
(`aiostreamdeck-mcp` on PyPI).
