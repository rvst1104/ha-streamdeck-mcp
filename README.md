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

## Quick start

1. **Stream Deck** (8.0 or later): open **Preferences → AI** and turn on the **HTTP server**. Keep the
   **MCP Deck** turned on, and put the actions you want to run from Home Assistant on it.
2. **On the Stream Deck computer**, make the app reachable for Home Assistant (see
   [below](#make-stream-deck-reachable)). On Windows this is one command.
3. **In Home Assistant**, install the integration (see [Installation](#installation)) and add it under
   **Settings → Devices & services → Add integration → Stream Deck (MCP)**. The dialog shows your Home
   Assistant addresses and the exact command for step 2, already filled in.

## Requirements

- Stream Deck app **8.0 or later** on Windows or macOS (a physical Stream Deck is not required).
- Home Assistant **2026.11** or later.

## Make Stream Deck reachable

The Stream Deck app only accepts connections from its own computer (`127.0.0.1`) and has **no
authentication**. So the computer running Stream Deck needs two things:

- a **port forwarding** from its network address to `127.0.0.1:29001`, and
- a **firewall rule** that lets only Home Assistant through.

Never forward this port to the internet: anyone who reaches it can control Stream Deck.

You need your **Home Assistant addresses**. The setup dialog of the integration shows them. Some
installations have more than one; allow all of them.

### Windows: one command (recommended)

Open PowerShell (no administrator rights needed; the script asks for them) and run, with your Home
Assistant addresses at the end:

```powershell
& ([scriptblock]::Create((irm https://github.com/rvst1104/ha-streamdeck-mcp/releases/latest/download/setup-streamdeck-mcp.ps1))) -HomeAssistant 192.168.1.10,192.168.1.11
```

The script checks that Stream Deck's HTTP server is on, sets up the forwarding and the firewall rule,
tests the connection, and tells you which host and port to enter in Home Assistant. Running it again
is safe, for example after the computer's IP address changed.

| Option | What it does |
|---|---|
| `-HomeAssistant <ip>,<ip>` | Addresses allowed through the firewall (asked for if missing) |
| `-Status` | Shows the current setup and tests it |
| `-Uninstall` | Removes the forwarding and the firewall rule |

### Windows: download and run

If you prefer to read the script first: download `setup-streamdeck-mcp.ps1` from the
[latest release](https://github.com/rvst1104/ha-streamdeck-mcp/releases/latest), look at it, then
right-click it → **Run with PowerShell**.

### Windows: manual setup

In PowerShell **as administrator**, with your computer's LAN address (`ipconfig`) in place of
`192.168.1.50` and your Home Assistant addresses in place of `192.168.1.10,192.168.1.11`:

```powershell
netsh interface portproxy add v4tov4 listenaddress=192.168.1.50 listenport=29001 connectaddress=127.0.0.1 connectport=29001
```

Forwards connections to port 29001 on your LAN address to Stream Deck on `127.0.0.1`.

```powershell
New-NetFirewallRule -DisplayName "Stream Deck MCP (Home Assistant)" -Direction Inbound -Protocol TCP -LocalPort 29001 -RemoteAddress 192.168.1.10,192.168.1.11 -Action Allow -Profile Any
```

Lets only Home Assistant reach that port. `-Profile Any` is needed because Windows often treats
wired networks as "Public".

To undo:

```powershell
netsh interface portproxy delete v4tov4 listenaddress=192.168.1.50 listenport=29001
```

```powershell
Remove-NetFirewallRule -DisplayName "Stream Deck MCP (Home Assistant)"
```

### macOS (experimental)

> The macOS script is **untested on macOS**. Please report how it works for you in the
> [issues](https://github.com/rvst1104/ha-streamdeck-mcp/issues).

It needs `socat` from Homebrew (`brew install socat`). In Terminal:

```sh
curl -fsSL https://github.com/rvst1104/ha-streamdeck-mcp/releases/latest/download/setup-streamdeck-mcp.sh -o setup-streamdeck-mcp.sh
bash setup-streamdeck-mcp.sh --home-assistant 192.168.1.10,192.168.1.11
```

It installs a LaunchAgent that forwards your Mac's LAN address to Stream Deck and only accepts the
Home Assistant addresses (the macOS firewall cannot filter by address, so the forwarder does it).
`--status` and `--uninstall` work like on Windows.

Manually, the forwarder is this command, kept running by a LaunchAgent of your own:

```sh
socat TCP-LISTEN:29001,bind=<mac-lan-ip>,reuseaddr,fork,range=<ha-ip>/32 TCP:127.0.0.1:29001
```

### Keep the address fixed

Give the Stream Deck computer a fixed IP address (a DHCP reservation in your router). Otherwise the
integration loses the connection when the address changes; then run the setup again and use
**Reconfigure** on the integration.

## Installation

<!-- ha-marketplace:exclude-start -->
[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=rvst1104&repository=ha-streamdeck-mcp&category=integration)
<!-- ha-marketplace:exclude-end -->

1. Open the repository in the Home Assistant **Marketplace** with the button above. If you open the
   Marketplace yourself, search for **Stream Deck (MCP)**; until the integration is listed there,
   choose **Custom repositories** and add `https://github.com/rvst1104/ha-streamdeck-mcp` as an
   **Integration**.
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
- The MCP server has no authentication; the setup only lets Home Assistant through.
- Each connection starts with a short, generic description of what this integration does
  (`generation_start`), which the Stream Deck app records for Elgato's analytics. It contains no
  names, addresses or IDs.

## Troubleshooting

The setup dialog tells you which part is missing:

| Message | Meaning | Fix |
|---|---|---|
| No answer from this address | Nothing gets through, usually the firewall | Run the setup command with **all** Home Assistant addresses the dialog shows; check the host address |
| Nothing listens on this port | The computer answers, but there is no forwarding | Run the setup command; check the port |
| Stream Deck does not answer behind it | Forwarding works, Stream Deck doesn't | Start Stream Deck; turn on **Preferences → AI → HTTP server** |
| Not the Stream Deck MCP server | Another program uses the port | Check the port in Stream Deck and in the integration |

- **Buttons are unavailable**: the app is closed, the computer sleeps, or its IP address changed.
  After 15 minutes Home Assistant also shows a repair message. Run the setup again and use
  **Reconfigure** if the address changed.
- **A key is missing**: only keys on the MCP Deck are listed, and only those whose controller is a key.
- On Windows, `setup-streamdeck-mcp.ps1 -Status` shows and tests the current setup.
- Turn on debug logging for the integration in its menu to see the MCP traffic.
- **Download diagnostics** in the integration's menu when you open an issue. The file shows the
  connection state, the last error, the Stream Deck version and the keys on the MCP Deck. The address,
  the key titles and your descriptions are removed, so you can attach it as it is.

## Removal

1. **Settings → Devices & services → Stream Deck (MCP) → ⋮ → Delete**.
2. Uninstall it in the Marketplace and restart Home Assistant.
3. On the Stream Deck computer, remove the forwarding: `-Uninstall` (Windows script), `--uninstall`
   (macOS script) or the manual undo commands above. If you no longer need it, turn off the HTTP
   server in Stream Deck.

## Development

Tests run in Docker because Home Assistant does not run on Windows:

```sh
scripts/test.sh -q
```

The client library lives in [python-streamdeck-mcp](https://github.com/rvst1104/python-streamdeck-mcp)
(`aiostreamdeck-mcp` on PyPI).
