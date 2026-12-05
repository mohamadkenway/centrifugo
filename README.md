# LAN Chat with Centrifugo

A lightweight real-time chat for devices on the same local network. Centrifugo 6 uses its in-memory engine, so messages are not retained after Centrifugo restarts. The native macOS setup runs without Docker.

See [CHANGELOG.md](CHANGELOG.md) for the implementation history.

## Requirements

- macOS
- Python 3
- An internet connection on the first launch to download the Centrifugo binary

## Linux support

The current native one-click launcher supports macOS only. It uses `launchd`, and the installer downloads macOS binaries. The Python backend and web interface can run on Linux, but a Linux binary installer and a `systemd` service have not been implemented. The Docker Compose configuration is still included.

## Start with a double-click

In Finder, double-click `start-mac.command`. On the first launch, the installer downloads the official Centrifugo binary from GitHub and verifies its SHA-256 checksum. The launcher creates private local settings and starts the services in the background. It prints the chat URL in Terminal and does not open a browser. Later launches reuse the downloaded binary.

You can also start the services from Terminal in the project directory:

    ./start.sh

To set the LAN address manually:

    ./start.sh --lan-ip 192.168.1.10

Open the printed URL manually on the Mac or another device on the same network, for example `http://192.168.1.10:3000`. The launcher detects the active LAN address by default.

## Stop

In Finder, double-click `stop-mac.command`, or run this in Terminal:

    ./stop.sh

Double-click `start-mac.command` again to restart. Restarting Centrifugo clears the in-memory message history.

## Status and logs

Check that the application is ready:

    curl http://127.0.0.1:3000/health

Logs are written to `logs/centrifugo.log` and `logs/web.log`. Local binaries, runtime files, logs, and secrets are excluded from Git.

## Test on the local network

1. Run `start-mac.command` on the Mac and note the printed address.
2. Open that address in a browser on the Mac and on another device on the same network.
3. Join the public room with two different names and send messages from both devices.
4. Run `stop-mac.command`, then start the services again with `start-mac.command`.
5. The pages should reconnect. Reloading should show an empty room because messages are not persisted.

## Firewall and network access

If another device cannot connect, confirm that both devices are on the same network and that client isolation is disabled on the router. On macOS, open **System Settings → Network → Firewall**. If macOS asks to allow incoming connections for Python or Centrifugo, allow them; do not turn off the firewall.

Ports 3000 (web page) and 8000 (WebSocket) are available on the local network. The protected Centrifugo API listens only on `127.0.0.1:8001` in the native setup. Do not configure router port forwarding or expose the service to the public internet. See [Apple's Mac firewall guide](https://support.apple.com/en-gb/guide/mac-help/-mh11783/mac).

## Troubleshooting

- If the first launch cannot download Centrifugo, check the internet connection and run `start-mac.command` again.
- Find the Mac's IP with `ipconfig getifaddr en0`. If you use another network interface, pass its address with `./start.sh --lan-ip YOUR_IP`.
- If port 3000 or 8000 is already in use, stop the application using that port and start the chat again.
- If the page loads but does not connect, check the two files in the `logs` directory.
- Guest networks or Wi-Fi networks with client isolation enabled may block communication between devices.

## Security and privacy

The JWT signing key and HTTP API key are stored in the local `.env` file and are not sent to the browser. The backend validates names and messages, and Centrifugo accepts only configured origins. Messages are visible to everyone in the public room. Names are not verified identities, so use the chat only on a trusted network.

The project uses no database, Redis, or persistent message storage. The in-memory engine retains messages only until Centrifugo stops.

## Configuration

`config.json` uses the Centrifugo v6 configuration format. Secrets and allowed origins are supplied through Centrifugo's documented environment variables; shell expansion inside JSON is not used. See the [configuration guide](https://centrifugal.dev/docs/server/configuration), [JWT authentication guide](https://centrifugal.dev/docs/server/authentication), and [HTTP API guide](https://centrifugal.dev/docs/server/server_api).
