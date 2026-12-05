#!/bin/sh
set -eu
cd "$(dirname "$0")"
exec scripts/start-local.sh "$@"

