#!/usr/bin/env python3
"""Small standard-library web app and token/publish backend for the LAN chat."""

import base64
import hashlib
import hmac
import json
import mimetypes
import os
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / "public"
CHANNEL = "chat:public"
TOKEN_SECRET = os.environ["CENTRIFUGO_CLIENT_TOKEN_HMAC_SECRET_KEY"].encode("utf-8")
API_KEY = os.environ["CENTRIFUGO_HTTP_API_KEY"]
API_URL = os.environ.get("CENTRIFUGO_API_URL", "http://centrifugo:8001").rstrip("/")
ALLOWED_ORIGINS = {
    value.strip()
    for value in os.environ.get("ALLOWED_ORIGINS", "").split(",")
    if value.strip()
}
MAX_BODY_BYTES = 12_000
MAX_MESSAGE_CHARS = 2_000
TOKEN_TTL_SECONDS = 15 * 60


def b64url(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64url_decode(value):
    return base64.urlsafe_b64decode(value + ("=" * (-len(value) % 4)))


def validate_username(value):
    if not isinstance(value, str):
        raise ValueError("Choose a valid username.")
    name = unicodedata.normalize("NFC", value).strip()
    if not 1 <= len(name) <= 24:
        raise ValueError("Username must be 1 to 24 characters.")
    allowed_punctuation = {" ", "-", "_", "."}
    if any(
        not (unicodedata.category(char)[0] in {"L", "M", "N"} or char in allowed_punctuation)
        for char in name
    ):
        raise ValueError("Use letters, numbers, spaces, hyphens, underscores, or dots.")
    if not any(unicodedata.category(char)[0] in {"L", "N"} for char in name):
        raise ValueError("Username must contain a letter or number.")
    return name


def create_connection_token(username):
    issued_at = int(time.time())
    expires_at = issued_at + TOKEN_TTL_SECONDS
    header = {"alg": "HS256", "typ": "JWT"}
    claims = {
        "sub": str(uuid.uuid4()),
        "iat": issued_at,
        "exp": expires_at,
        "info": {"name": username},
    }
    head = b64url(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    body = b64url(json.dumps(claims, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    message = (head + "." + body).encode("ascii")
    signature = hmac.new(TOKEN_SECRET, message, hashlib.sha256).digest()
    return head + "." + body + "." + b64url(signature), expires_at


def read_connection_token(token):
    if not isinstance(token, str) or len(token) > 4096:
        raise ValueError("Join the chat again before sending.")
    try:
        head, body, signature = token.split(".")
        header = json.loads(b64url_decode(head))
        claims = json.loads(b64url_decode(body))
        supplied_signature = b64url_decode(signature)
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        raise ValueError("Join the chat again before sending.") from exc
    if not isinstance(header, dict) or not isinstance(claims, dict):
        raise ValueError("Join the chat again before sending.")
    if header.get("alg") != "HS256":
        raise ValueError("Join the chat again before sending.")
    expected_signature = hmac.new(
        TOKEN_SECRET, (head + "." + body).encode("ascii"), hashlib.sha256
    ).digest()
    if not hmac.compare_digest(expected_signature, supplied_signature):
        raise ValueError("Join the chat again before sending.")
    expires_at = claims.get("exp")
    if not isinstance(expires_at, int) or expires_at <= int(time.time()):
        raise ValueError("Your chat session expired. Rejoin the chat.")
    info = claims.get("info")
    subject = claims.get("sub")
    if not isinstance(subject, str) or not isinstance(info, dict):
        raise ValueError("Join the chat again before sending.")
    return subject, validate_username(info.get("name"))


class ChatHandler(BaseHTTPRequestHandler):
    server_version = "LANChat"

    def log_message(self, format_string, *args):
        # Do not log request bodies, tokens, or query-string usernames.
        message = format_string % args
        super().log_message("%s", message.split("?", 1)[0])

    def send_json(self, status, value):
        body = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def origin_is_allowed(self):
        origin = self.headers.get("Origin")
        return origin is None or origin in ALLOWED_ORIGINS

    def do_GET(self):
        path = urllib.parse.urlsplit(self.path).path
        if path == "/health":
            try:
                with urllib.request.urlopen(API_URL + "/health", timeout=2) as response:
                    if response.status == 200:
                        self.send_json(200, {"status": "ok"})
                        return
            except (urllib.error.URLError, TimeoutError):
                pass
            self.send_json(503, {"status": "waiting-for-centrifugo"})
            return

        if path == "/api/token":
            if not self.origin_is_allowed():
                self.send_json(403, {"error": "This page origin is not allowed."})
                return
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            try:
                username = validate_username(query.get("name", [""])[0])
                token, expires_at = create_connection_token(username)
            except ValueError as exc:
                self.send_json(400, {"error": str(exc)})
                return
            self.send_json(200, {"token": token, "expiresAt": expires_at})
            return

        if path == "/":
            self.serve_file("index.html")
            return
        if path in {"/app.js", "/styles.css"}:
            self.serve_file(path.lstrip("/"))
            return
        self.send_json(404, {"error": "Not found."})

    def do_POST(self):
        if urllib.parse.urlsplit(self.path).path != "/api/publish":
            self.send_json(404, {"error": "Not found."})
            return
        if not self.origin_is_allowed():
            self.send_json(403, {"error": "This page origin is not allowed."})
            return
        if self.headers.get_content_type() != "application/json":
            self.send_json(415, {"error": "Send a JSON request."})
            return
        try:
            body_size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            body_size = 0
        if not 1 <= body_size <= MAX_BODY_BYTES:
            self.send_json(413, {"error": "Message request is too large."})
            return
        try:
            payload = json.loads(self.rfile.read(body_size))
            if not isinstance(payload, dict):
                raise ValueError("Send a JSON object.")
            _subject, username = read_connection_token(payload.get("token"))
            message_text = payload.get("text")
            if not isinstance(message_text, str):
                raise ValueError("Message text is required.")
            message_text = unicodedata.normalize("NFC", message_text).strip()
            if not 1 <= len(message_text) <= MAX_MESSAGE_CHARS:
                raise ValueError("Message must be 1 to 2000 characters.")
            if any(
                unicodedata.category(char) == "Cc" and char not in {"\n", "\t"}
                for char in message_text
            ):
                raise ValueError("Message contains unsupported control characters.")
        except (ValueError, TypeError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            self.send_json(400, {"error": str(exc)})
            return

        publication = {
            "name": username,
            "text": message_text,
            "sent_at": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace(
                "+00:00", "Z"
            ),
        }
        request_body = json.dumps(
            {"channel": CHANNEL, "data": publication}, ensure_ascii=False
        ).encode("utf-8")
        request = urllib.request.Request(
            API_URL + "/api/publish",
            data=request_body,
            headers={
                "Content-Type": "application/json",
                "X-API-Key": API_KEY,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=4) as response:
                result = json.loads(response.read() or b"{}")
                if "error" in result:
                    raise urllib.error.URLError("Centrifugo rejected the publication")
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            self.send_json(502, {"error": "The chat server is unavailable. Try again."})
            return
        self.send_json(202, {"sent": True})

    def do_OPTIONS(self):
        if not self.origin_is_allowed():
            self.send_json(403, {"error": "This page origin is not allowed."})
            return
        self.send_response(204)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def serve_file(self, filename):
        path = PUBLIC / filename
        if not path.is_file():
            self.send_json(404, {"error": "Not found."})
            return
        content = path.read_bytes()
        content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type in {
            "application/javascript",
            "application/json",
        }:
            content_type += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(content)


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", 3000), ChatHandler)
    print("LAN chat web app listening on 0.0.0.0:3000", flush=True)
    server.serve_forever()

