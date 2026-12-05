#!/usr/bin/env python3
"""Create private app secrets and record the Mac's active LAN IPv4 address."""

import argparse
import ipaddress
import secrets
import socket
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = ROOT / ".env"


def detect_lan_ip():
    if sys.platform == "darwin":
        result = subprocess.run(
            ["/sbin/ifconfig"], check=True, capture_output=True, text=True
        )
        candidates = []
        name = ""
        active = False
        for line in result.stdout.splitlines():
            if line and not line[0].isspace() and ":" in line:
                name = line.split(":", 1)[0]
                active = "UP" in line and "RUNNING" in line
                continue
            parts = line.strip().split()
            if not name.startswith("en") or not active or len(parts) < 2:
                continue
            if parts[0] != "inet":
                continue
            address = parts[1]
            if address != "127.0.0.1" and not address.startswith("169.254."):
                candidates.append((0 if name == "en0" else 1, address))
        if candidates:
            return sorted(candidates)[0][1]
        raise RuntimeError("No active Ethernet or Wi-Fi IPv4 address was found.")

    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # UDP connect chooses the local route without sending a packet.
        probe.connect(("192.0.2.1", 9))
        return probe.getsockname()[0]
    finally:
        probe.close()


def read_env():
    values = {}
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key, value = stripped.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lan-ip", help="Use a specific LAN IPv4 address instead of route detection.")
    args = parser.parse_args()
    lan_ip = args.lan_ip or detect_lan_ip()
    address = ipaddress.ip_address(lan_ip)
    if address.version != 4 or address.is_loopback:
        raise SystemExit("LAN_IP must be a reachable, non-loopback IPv4 address.")

    values = read_env()
    values["LAN_IP"] = str(address)
    token_secret = values.get("CENTRIFUGO_CLIENT_TOKEN_HMAC_SECRET_KEY", "")
    api_key = values.get("CENTRIFUGO_HTTP_API_KEY", "")
    if len(token_secret) < 64 or token_secret.startswith("generate-"):
        values["CENTRIFUGO_CLIENT_TOKEN_HMAC_SECRET_KEY"] = secrets.token_hex(32)
    if len(api_key) < 64 or api_key.startswith("generate-"):
        values["CENTRIFUGO_HTTP_API_KEY"] = secrets.token_hex(32)

    origins = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://" + str(address) + ":3000",
    ]
    values["CENTRIFUGO_CLIENT_ALLOWED_ORIGINS"] = " ".join(origins)
    values["ALLOWED_ORIGINS"] = ",".join(origins)

    ordered = [
        "LAN_IP",
        "CENTRIFUGO_CLIENT_TOKEN_HMAC_SECRET_KEY",
        "CENTRIFUGO_HTTP_API_KEY",
        "CENTRIFUGO_CLIENT_ALLOWED_ORIGINS",
        "ALLOWED_ORIGINS",
    ]
    lines = []
    for key in ordered:
        value = values[key]
        if any(char.isspace() for char in value):
            value = '"' + value.replace('"', '\\"') + '"'
        lines.append(key + "=" + value)
    ENV_PATH.write_text(
        "# Local settings and generated secrets. Keep this file private.\n"
        + "\n".join(lines)
        + "\n",
        encoding="utf-8",
    )
    ENV_PATH.chmod(0o600)
    print("Saved local configuration to .env")
    print("LAN address: " + str(address))
    print("Chat URL: http://" + str(address) + ":3000")


if __name__ == "__main__":
    main()
