#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
cd "$ROOT"

if [ "$(uname -s)" != "Darwin" ]; then
  printf 'This one-click launcher is for macOS.\n' >&2
  exit 1
fi
if ! command -v python3 >/dev/null 2>&1; then
  printf 'Python 3 is required. Install it, then double-click start-mac.command again.\n' >&2
  exit 1
fi

LAN_IP_OVERRIDE=
while [ "$#" -gt 0 ]; do
  case "$1" in
    --lan-ip)
      if [ "$#" -lt 2 ]; then
        printf 'Usage: ./start.sh [--lan-ip ADDRESS] [--no-open]\n' >&2
        exit 2
      fi
      LAN_IP_OVERRIDE=$2
      shift 2
      ;;
    --no-open)
      # Kept for compatibility. The launcher never opens a browser.
      shift
      ;;
    *)
      printf 'Unknown option: %s\nUsage: ./start.sh [--lan-ip ADDRESS] [--no-open]\n' "$1" >&2
      exit 2
      ;;
  esac
done

if [ -n "$LAN_IP_OVERRIDE" ]; then
  python3 scripts/bootstrap.py --lan-ip "$LAN_IP_OVERRIDE"
else
  python3 scripts/bootstrap.py
fi

scripts/install-centrifugo.sh
mkdir -p .run logs
chmod 700 .run logs
set -a
. ./.env
set +a
python3 scripts/write-launch-agents.py

DOMAIN="gui/$(id -u)"
printf 'Starting Centrifugo and the chat web server...\n'
start_agent() {
  LABEL=$1
  PLIST=$2
  SERVICE="$DOMAIN/$LABEL"
  if launchctl print "$SERVICE" >/dev/null 2>&1; then
    launchctl kickstart -k "$SERVICE"
  else
    launchctl bootstrap "$DOMAIN" "$PLIST"
  fi
}

start_agent local.centrifugo.lan-chat "$ROOT/.run/centrifugo.plist"
start_agent local.web.lan-chat "$ROOT/.run/web.plist"

READY=0
COUNT=0
while [ "$COUNT" -lt 60 ]; do
  if curl --fail --silent --show-error --max-time 2 http://127.0.0.1:3000/health >/dev/null 2>&1; then
    READY=1
    break
  fi
  sleep 1
  COUNT=$((COUNT + 1))
  if [ $((COUNT % 10)) -eq 0 ]; then
    printf 'Still starting (%s seconds)...\n' "$COUNT"
  fi
done

if [ "$READY" -ne 1 ]; then
  printf 'Chat servers did not become ready. Recent logs:\n' >&2
  tail -n 40 "$ROOT/logs/centrifugo.log" "$ROOT/logs/web.log" 2>/dev/null || true
  exit 1
fi

URL="http://$LAN_IP:3000"
printf '\nLAN chat servers are running.\n'
printf 'Chat address: %s\n' "$URL"
printf 'Stop with ./stop.sh or by double-clicking stop-mac.command.\n\n'
