# Changelog

## 2026-12-05 — Native one-click startup on macOS

- Added a no-Docker runtime: the backend uses Python 3 and its standard library, and the web interface uses plain JavaScript and CSS.
- Runs Centrifugo 6.10.4 as a local binary with the in-memory engine. The installer downloads the binary for the Mac's architecture and verifies its SHA-256 checksum.
- Added Finder launchers: double-click `start-mac.command` to start and `stop-mac.command` to stop. The Terminal equivalents are `./start.sh` and `./stop.sh`.
- Runs the services as per-user LaunchAgents. Starting again restarts already registered services, and the launcher waits for a successful `/health` response.
- Detects the active LAN address automatically, with `./start.sh --lan-ip ADDRESS` available to set it manually. The chat URL is printed in Terminal; a browser is not opened automatically.
- Generates JWT and HTTP API keys in the local `.env` file. Secrets, the downloaded binary, logs, and runtime files are excluded from Git.
- Serves the chat page on port 3000 and the WebSocket on port 8000. In the native setup, the internal Centrifugo API is bound to `127.0.0.1:8001`.
- Uses in-memory message history; no database or Redis is required, and messages are cleared when Centrifugo stops.
- Retains the Docker Compose configuration, while the documented native macOS workflow no longer depends on Docker.

### Platform support

The one-click launcher currently supports macOS only. It uses `launchd`, and the installer downloads macOS binaries. The Python backend and web interface can run on Linux, but a Linux binary installer and a `systemd` service have not been added.

### Verification

- Manually verified starting with `./start.sh` and stopping with `./stop.sh`.
- Confirmed `{"status":"ok"}` from `http://127.0.0.1:3000/health` and listeners on ports 3000 and 8000.
- Connected two browser sessions to the public room and exchanged messages in real time.
