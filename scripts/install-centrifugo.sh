#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
VERSION=6.10.4
MACHINE=$(uname -m)

case "$MACHINE" in
  arm64|aarch64)
    ARCH=darwin_arm64
    SHA256=bd107e221db2d8a9797d4f91e1d426105d2143b1d54ede27c55c3951322c76a4
    ;;
  x86_64)
    ARCH=darwin_amd64
    SHA256=e6007662a81f0db3a9db41884778a5830589e515e8e4c986f15638f78a48cbc2
    ;;
  *)
    printf 'Unsupported Mac architecture: %s\n' "$MACHINE" >&2
    exit 1
    ;;
esac

DEST="$ROOT/.local/bin/centrifugo"
if [ -x "$DEST" ] && "$DEST" version 2>&1 | grep -q "$VERSION"; then
  exit 0
fi

mkdir -p "$ROOT/.local/bin"
TEMP_DIR=$(mktemp -d "${TMPDIR:-/tmp}/centrifugo-install.XXXXXX")
trap 'rm -rf "$TEMP_DIR"' EXIT HUP INT TERM
ARCHIVE="centrifugo_${VERSION}_${ARCH}.tar.gz"
URL="https://github.com/centrifugal/centrifugo/releases/download/v${VERSION}/${ARCHIVE}"

printf 'Downloading official Centrifugo %s for %s...\n' "$VERSION" "$MACHINE"
curl --fail --location --silent --show-error "$URL" -o "$TEMP_DIR/$ARCHIVE"
ACTUAL_SHA256=$(shasum -a 256 "$TEMP_DIR/$ARCHIVE" | awk '{ print $1 }')
if [ "$ACTUAL_SHA256" != "$SHA256" ]; then
  printf 'Checksum verification failed. Expected %s; received %s.\n' "$SHA256" "$ACTUAL_SHA256" >&2
  exit 1
fi
printf 'Release checksum verified.\n'
tar -xzf "$TEMP_DIR/$ARCHIVE" -C "$TEMP_DIR"
SOURCE=$(find "$TEMP_DIR" -type f -name centrifugo -print -quit)
if [ -z "$SOURCE" ]; then
  printf 'The Centrifugo binary was not found in the release archive.\n' >&2
  exit 1
fi
install -m 755 "$SOURCE" "$DEST"
printf 'Installed Centrifugo %s in .local/bin.\n' "$VERSION"

