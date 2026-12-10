#!/bin/bash
# Makes the Stream Deck MCP server reachable for Home Assistant, and nobody else (macOS).
#
# EXPERIMENTAL: untested on macOS. Please report how it works for you:
# https://github.com/rvst1104/ha-streamdeck-mcp/issues
#
# Stream Deck (8.0+) only accepts MCP connections from 127.0.0.1. This script installs a
# LaunchAgent that runs socat: it listens on this Mac's LAN address and forwards to 127.0.0.1.
# The macOS firewall cannot filter by remote address, so socat's range= option only admits
# Home Assistant. Running it again is safe.
#
# Usage:
#   bash setup-streamdeck-mcp.sh --home-assistant 192.168.1.10[,192.168.1.11]
#   bash setup-streamdeck-mcp.sh --status | --uninstall
# Options: --port <port> (default 29001), --dry-run
#
# Part of https://github.com/rvst1104/ha-streamdeck-mcp - not affiliated with Elgato or Corsair.

set -u

LABEL="io.github.rvst1104.streamdeck-mcp"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
LOG="$HOME/Library/Logs/streamdeck-mcp-forward.log"
ISSUES="https://github.com/rvst1104/ha-streamdeck-mcp/issues"

PORT=29001
HA_ADDRESSES=""
MODE="install"
DRY_RUN=0

step() { printf '\033[36m-> %s\033[0m\n' "$1"; }
ok() { printf '\033[32m   OK  %s\033[0m\n' "$1"; }
note() { printf '\033[33m   %s\033[0m\n' "$1"; }
problem() { printf '\033[31m   !!  %s\033[0m\n' "$1"; }

usage() {
	sed -n '13,17p' "$0" | sed 's/^# \{0,1\}//'
}

while [ $# -gt 0 ]; do
	case "$1" in
	--home-assistant)
		HA_ADDRESSES="${2:-}"
		shift
		;;
	--home-assistant=*) HA_ADDRESSES="${1#*=}" ;;
	--port)
		PORT="${2:-}"
		shift
		;;
	--port=*) PORT="${1#*=}" ;;
	--status) MODE="status" ;;
	--uninstall) MODE="uninstall" ;;
	--dry-run) DRY_RUN=1 ;;
	-h | --help)
		usage
		exit 0
		;;
	*)
		problem "Unknown option: $1"
		usage
		exit 2
		;;
	esac
	shift
done

case "$PORT" in
'' | *[!0-9]*)
	problem "Not a port number: $PORT"
	exit 2
	;;
esac

# Runs a change, or only prints it with --dry-run.
change() {
	local description="$1"
	shift
	if [ "$DRY_RUN" -eq 1 ]; then
		printf '\033[90m   [dry run] %s\033[0m\n' "$description"
	elif "$@"; then
		ok "$description"
	else
		problem "Failed: $description"
		return 1
	fi
}

is_ipv4() {
	local ip="$1" part
	case "$ip" in
	*[!0-9.]* | '' | .* | *. | *..*) return 1 ;;
	esac
	local IFS=.
	# shellcheck disable=SC2086
	set -- $ip
	[ $# -eq 4 ] || return 1
	for part in "$@"; do
		[ "$part" -le 255 ] 2>/dev/null || return 1
	done
}

ip_to_int() {
	local IFS=.
	# shellcheck disable=SC2086
	set -- $1
	echo $((($1 << 24) + ($2 << 16) + ($3 << 8) + $4))
}

int_to_ip() {
	echo "$((($1 >> 24) & 255)).$((($1 >> 16) & 255)).$((($1 >> 8) & 255)).$(($1 & 255))"
}

# socat's range= takes a single network, so cover all addresses with the smallest one.
covering_range() {
	local first prefix mask ip value base
	first=$(ip_to_int "$1")
	prefix=32
	while [ "$prefix" -gt 0 ]; do
		mask=$(((0xFFFFFFFF << (32 - prefix)) & 0xFFFFFFFF))
		base=$((first & mask))
		local all=1
		for ip in "$@"; do
			value=$(ip_to_int "$ip")
			[ $((value & mask)) -eq "$base" ] || all=0
		done
		[ "$all" -eq 1 ] && break
		prefix=$((prefix - 1))
	done
	echo "$(int_to_ip "$base")/$prefix"
}

http_status() {
	curl -s -o /dev/null -w '%{http_code}' --max-time 3 "http://$1:$PORT/mcp" 2>/dev/null
}

answers() {
	local code
	code=$(http_status "$1")
	[ -n "$code" ] && [ "$code" != "000" ]
}

lan_address() {
	local iface
	iface=$(route -n get default 2>/dev/null | awk '/interface:/{print $2}')
	[ -n "$iface" ] && ipconfig getifaddr "$iface" 2>/dev/null
}

find_socat() {
	local candidate
	for candidate in /opt/homebrew/bin/socat /usr/local/bin/socat "$(command -v socat 2>/dev/null)"; do
		if [ -n "$candidate" ] && [ -x "$candidate" ]; then
			echo "$candidate"
			return 0
		fi
	done
	return 1
}

domain() { echo "gui/$(id -u)"; }

agent_loaded() { launchctl print "$(domain)/$LABEL" >/dev/null 2>&1; }

unload_agent() {
	launchctl bootout "$(domain)/$LABEL" 2>/dev/null
	return 0
}

write_plist() {
	local socat="$1" listen="$2" range="$3"
	mkdir -p "$(dirname "$PLIST")" "$(dirname "$LOG")"
	cat >"$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$socat</string>
    <string>TCP-LISTEN:$PORT,bind=$listen,reuseaddr,fork,range=$range</string>
    <string>TCP:127.0.0.1:$PORT</string>
  </array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>10</integer>
  <key>StandardErrorPath</key><string>$LOG</string>
</dict>
</plist>
EOF
}

banner() {
	printf '\n\033[1mStream Deck MCP setup for Home Assistant (macOS)\033[0m\n'
	note "EXPERIMENTAL - untested on macOS. Please report how it works: $ISSUES"
	echo
}

show_status() {
	step "Current setup"
	if [ -f "$PLIST" ]; then
		ok "LaunchAgent $PLIST"
		grep -o 'TCP-LISTEN:[^<]*' "$PLIST" | sed 's/^/      /'
	else
		note "No LaunchAgent installed."
	fi
	if agent_loaded; then ok "LaunchAgent is loaded"; else note "LaunchAgent is not loaded."; fi
	local listen
	listen=$(grep -o 'bind=[0-9.]*' "$PLIST" 2>/dev/null | cut -d= -f2)
	if [ -n "$listen" ]; then
		step "Testing"
		if answers "$listen"; then
			ok "Stream Deck answers on $listen:$PORT"
		else
			problem "No answer on $listen:$PORT (log: $LOG)"
		fi
		if [ "$listen" != "$(lan_address)" ]; then
			problem "This Mac's address is now $(lan_address); run the setup again."
		fi
	fi
}

uninstall() {
	step "Removing"
	if agent_loaded; then change "Stopped the LaunchAgent" unload_agent; fi
	if [ -f "$PLIST" ]; then change "Removed $PLIST" rm -f "$PLIST"; fi
	echo
	if [ "$DRY_RUN" -eq 1 ]; then
		ok "Dry run finished; nothing was changed."
	else
		ok "Done. Stream Deck is only reachable from this Mac again."
	fi
}

install() {
	step "Checking Stream Deck"
	if answers 127.0.0.1; then
		ok "Stream Deck answers on 127.0.0.1:$PORT"
	else
		problem "Stream Deck does not answer on 127.0.0.1:$PORT."
		problem "Start Stream Deck (8.0 or later) and turn on Preferences -> AI -> HTTP server."
		[ "$DRY_RUN" -eq 1 ] || exit 1
		note "Dry run: continuing anyway."
	fi

	local socat
	if ! socat=$(find_socat); then
		problem "socat is missing. Install it with Homebrew: brew install socat"
		[ "$DRY_RUN" -eq 1 ] || exit 1
		socat=/opt/homebrew/bin/socat
	fi
	ok "socat: $socat"

	if [ -z "$HA_ADDRESSES" ]; then
		if [ "$DRY_RUN" -eq 1 ]; then
			HA_ADDRESSES="192.0.2.10"
		else
			echo
			echo "   Which addresses does Home Assistant use? The integration shows them in its setup dialog."
			printf '   Home Assistant addresses (comma-separated): '
			read -r HA_ADDRESSES
		fi
	fi
	local addresses=() address
	for address in $(echo "$HA_ADDRESSES" | tr ',' ' '); do
		if ! is_ipv4 "$address"; then
			problem "Not an IPv4 address: $address"
			exit 2
		fi
		addresses+=("$address")
	done
	if [ ${#addresses[@]} -eq 0 ]; then
		problem "No Home Assistant address given."
		exit 2
	fi
	local range
	range=$(covering_range "${addresses[@]}")
	if [ "${range#*/}" -lt 24 ]; then
		problem "These addresses are too far apart for one socat range ($range would admit far too many hosts)."
		problem "Run the script with only the address Home Assistant uses for this Mac."
		exit 2
	fi
	if [ ${#addresses[@]} -gt 1 ]; then
		note "socat accepts one network, so $range is allowed (covers ${addresses[*]})."
	fi

	local listen
	listen=$(lan_address)
	if [ -z "$listen" ]; then
		problem "This Mac has no LAN address on its default route (is it connected?)."
		[ "$DRY_RUN" -eq 1 ] || exit 1
		listen="192.0.2.50"
	fi

	step "Forwarding"
	if agent_loaded; then change "Stopped the old LaunchAgent" unload_agent; fi
	change "LaunchAgent $LABEL: $listen:$PORT -> 127.0.0.1:$PORT, only from $range" \
		write_plist "$socat" "$listen" "$range"
	change "Started the LaunchAgent" launchctl bootstrap "$(domain)" "$PLIST"

	echo
	if [ "$DRY_RUN" -eq 1 ]; then
		ok "Dry run finished; nothing was changed."
		return
	fi
	sleep 1
	step "Testing"
	if answers "$listen"; then
		ok "Stream Deck answers on $listen:$PORT"
		echo
		printf '\033[32mDone. In Home Assistant enter:\n   Host: %s\n   Port: %s\033[0m\n\n' "$listen" "$PORT"
		echo "   Tip: give this Mac a fixed IP address in your router. If it changes, run this again."
	else
		problem "The forwarding does not answer (log: $LOG). Please report this at $ISSUES"
		exit 1
	fi
}

banner
case "$MODE" in
status) show_status ;;
uninstall) uninstall ;;
*) install ;;
esac
