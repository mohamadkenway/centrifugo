#!/usr/bin/env python3
"""Write per-user launchd jobs for the local chat services."""

import os
import plistlib
import shlex
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RUN_DIR = ROOT / ".run"
LOG_DIR = ROOT / "logs"
DOMAIN = f"gui/{os.getuid()}"
PYTHON = shutil.which("python3") or "/usr/bin/python3"

AGENTS = {
    "local.centrifugo.lan-chat": (
        "set -a; . ./.env; set +a; "
        "exec env CENTRIFUGO_HTTP_SERVER_INTERNAL_ADDRESS=127.0.0.1 "
        "./.local/bin/centrifugo -c ./config.json",
        "centrifugo",
    ),
    "local.web.lan-chat": (
        "set -a; . ./.env; set +a; "
        "exec env CENTRIFUGO_API_URL=http://127.0.0.1:8001 "
        + shlex.quote(PYTHON)
        + " ./server.py",
        "web",
    ),
}


def main():
    RUN_DIR.mkdir(mode=0o700, exist_ok=True)
    LOG_DIR.mkdir(mode=0o700, exist_ok=True)
    for label, (command, log_name) in AGENTS.items():
        config = {
            "Label": label,
            "ProgramArguments": ["/bin/sh", "-c", command],
            "WorkingDirectory": str(ROOT),
            "RunAtLoad": True,
            "KeepAlive": False,
            "ProcessType": "Background",
            "EnvironmentVariables": {
                "PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
            },
            "StandardOutPath": str(LOG_DIR / f"{log_name}.log"),
            "StandardErrorPath": str(LOG_DIR / f"{log_name}.log"),
        }
        path = RUN_DIR / f"{log_name}.plist"
        with path.open("wb") as stream:
            plistlib.dump(config, stream, fmt=plistlib.FMT_XML, sort_keys=True)
        path.chmod(0o600)
    print(f"Prepared launchd jobs for {DOMAIN}.")


if __name__ == "__main__":
    main()
