#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
DOMAIN="gui/$(id -u)"
launchctl bootout "$DOMAIN/local.web.lan-chat" 2>/dev/null || true
launchctl bootout "$DOMAIN/local.centrifugo.lan-chat" 2>/dev/null || true
rm -f "$ROOT/.run/web.pid" "$ROOT/.run/centrifugo.pid"
printf 'LAN Chat stopped.\n'
