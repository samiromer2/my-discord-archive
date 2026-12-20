#!/usr/bin/env python3
"""
Discord Data Export Viewer
Local viewer for a Discord data export. Nothing is uploaded.
Run: python3 server.py
"""
from __future__ import annotations

import json
import mimetypes
import os
import re
import threading
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
SAMPLE_EXPORT = ROOT / "examples" / "sample-discord-export.zip"
HOST = "127.0.0.1"
PORT = int(os.environ.get("PORT", "8765"))
APP_TITLE = "Discord Data Export Viewer"
DATA_DIR = Path(os.environ.get("DISCORD_ARCHIVE_DATA", ROOT)).expanduser()
PREFS_PATH = DATA_DIR / "archive_prefs.json"
INVITE_CACHE = DATA_DIR / "invite_cache.json"
UPLOAD_DIR = DATA_DIR / "uploads"
MAX_UPLOAD_BYTES = 8 * 1024 * 1024 * 1024
INVITE_RE = re.compile(r"^[A-Za-z0-9-]+$")
ARCHIVE_LOCK = threading.Lock()


def read_json_bytes(raw: bytes, default):
    try:
        return json.loads(raw.decode("utf-8-sig"))
    except Exception:
        return default


class ExportSource:
    def __init__(self, path: Path):
        self.path = path
        self.zip = None
        if path.is_file() and path.suffix.lower() == ".zip":
            self.zip = zipfile.ZipFile(path)
            self.names = set(self.zip.namelist())
        elif path.is_dir():
            self.names = {
                str(p.relative_to(path)).replace("\\", "/")
                for p in path.rglob("*")
                if p.is_file()
            }
        else:
            raise FileNotFoundError(f"Could not find Discord export at {path}")

    def exists(self, name: str) -> bool:
        return name in self.names

    def read_json(self, name: str, default):
        if not self.exists(name):
            return default
        if self.zip is not None:
            return read_json_bytes(self.zip.read(name), default)
        return read_json_bytes((self.path / name).read_bytes(), default)

    def close(self):
        if self.zip is not None:
            self.zip.close()


def is_zip_export(path: Path) -> bool:
    try:
        with zipfile.ZipFile(path) as zf:
            return "Messages/index.json" in zf.namelist()
    except (zipfile.BadZipFile, OSError):
        return False


def is_export(path: Path) -> bool:
    if path.is_dir() and (path / "Messages" / "index.json").exists():
        return True
    if path.is_file():
        return is_zip_export(path)
    return False


def find_export() -> Path:
    requested = os.environ.get("DISCORD_EXPORT", "").strip()
    if requested:
        candidate = Path(requested).expanduser()
        if is_export(candidate):
            return candidate
        raise FileNotFoundError(f"No Discord export found at {candidate}")

    candidates = [
        UPLOAD_DIR / "export.zip",
        UPLOAD_DIR / "package",
        ROOT / "package",
        ROOT / "Archive.zip",
    ]
    for candidate in candidates:
        if is_export(candidate):
            return candidate
    raise FileNotFoundError(
        "No Discord export loaded yet. Upload your Discord data ZIP in the browser."
    )


def person_name(label: str) -> str:
    prefix = "Direct Message with "
    if label.startswith(prefix):
        return label[len(prefix) :].strip() or "Unknown person"
    return label.strip() or "Unknown person"


def split_channel_label(label: str) -> tuple[str, str]:
    text = str(label or "").strip()
    if not text or text == "None":
        return "Unknown channel", ""
    if text.startswith("Unknown channel, "):
        return "Unknown channel", text[len("Unknown channel, ") :]
    if ", " in text:
        channel_name, server_name = text.split(", ", 1)
        return channel_name or "Unknown channel", server_name
    return text, ""


def match_server_name(label: str, server_names: list[str]) -> str:
    text = str(label or "")
    for name in server_names:
        if text == name or text.endswith(", " + name):
            return name
    _, guessed = split_channel_label(text)
    return guessed


def conversation_discord_url(kind: str, channel_id: str, server_id: str = "") -> str:
    if kind in ("dm", "group"):
        return f"https://discord.com/channels/@me/{channel_id}"
    if str(server_id).isdigit() and str(channel_id).isdigit():
        return f"https://discord.com/channels/{server_id}/{channel_id}"
    return ""


def normalize_messages(raw) -> list[dict]:
    if not isinstance(raw, list):
        return []
    messages = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        attachments = str(item.get("Attachments") or "").strip()
        messages.append(
            {
                "id": str(item.get("ID") or ""),
                "timestamp": str(item.get("Timestamp") or ""),
                "contents": str(item.get("Contents") or ""),
                "attachments": [part for part in attachments.split() if part],
            }
        )
    messages.sort(key=lambda m: (m["timestamp"], m["id"]))
    return messages


def infer_self_id(source: ExportSource, message_index: dict) -> str:
    counts: dict[str, int] = {}
    for cid in message_index:
        channel = source.read_json(f"Messages/c{cid}/channel.json", {})
        if not isinstance(channel, dict):
            continue
        if channel.get("type") not in ("DM", "GROUP_DM"):
            continue
        for recipient in channel.get("recipients") or []:
            rid = str(recipient)
            if rid and rid != "Deleted User":
                counts[rid] = counts.get(rid, 0) + 1
    if not counts:
        return ""
    return max(counts, key=counts.get)


def build_archive(source: ExportSource) -> dict:
    message_index = source.read_json("Messages/index.json", {})
    server_index = source.read_json("Servers/index.json", {})
    if not isinstance(message_index, dict):
        message_index = {}
    if not isinstance(server_index, dict):
        server_index = {}
    self_id = infer_self_id(source, message_index)

    servers: dict[str, dict] = {}
    for sid, name in server_index.items():
        servers[str(sid)] = {
            "id": str(sid),
            "name": str(name or "Unknown server"),
            "member": True,
            "channels": [],
            "messageCount": 0,
            "lastTimestamp": "",
        }

    name_to_id = {info["name"]: sid for sid, info in servers.items()}
    known_names = sorted(name_to_id, key=len, reverse=True)

    people = []
    conversations = {}

    for cid, raw_label in message_index.items():
        cid = str(cid)
        label = "" if raw_label in (None, "None") else str(raw_label)
        channel = source.read_json(f"Messages/c{cid}/channel.json", {})
        if not isinstance(channel, dict):
            channel = {}
        messages = normalize_messages(source.read_json(f"Messages/c{cid}/messages.json", []))
        channel_type = str(channel.get("type") or "UNKNOWN")
        last_timestamp = messages[-1]["timestamp"] if messages else ""
        preview = ""
        if messages:
            last = messages[-1]
            preview = last["contents"].strip() or (
                "Attachment" if last["attachments"] else "No text content"
            )

        if channel_type == "DM":
            name = person_name(label)
            discord_url = conversation_discord_url("dm", cid)
            convo = {
                "id": cid,
                "kind": "dm",
                "title": name,
                "subtitle": "Direct message",
                "serverId": "",
                "serverName": "",
                "channelName": name,
                "messageCount": len(messages),
                "lastTimestamp": last_timestamp,
                "preview": preview,
                "discordUrl": discord_url,
                "messages": messages,
            }
            conversations[cid] = convo
            people.append(
                {
                    "id": cid,
                    "name": name,
                    "kind": "dm",
                    "messageCount": len(messages),
                    "lastTimestamp": last_timestamp,
                    "preview": preview,
                    "discordUrl": discord_url,
                }
            )
            continue

        if channel_type == "GROUP_DM":
            recipients = channel.get("recipients") or []
            others = [r for r in recipients if str(r) != self_id]
            title = str(channel.get("name") or "").strip() or f"Group chat ({max(len(others), 1)} people)"
            discord_url = conversation_discord_url("group", cid)
            convo = {
                "id": cid,
                "kind": "group",
                "title": title,
                "subtitle": "Group DM",
                "serverId": "",
                "serverName": "",
                "channelName": title,
                "messageCount": len(messages),
                "lastTimestamp": last_timestamp,
                "preview": preview,
                "discordUrl": discord_url,
                "messages": messages,
            }
            conversations[cid] = convo
            people.append(
                {
                    "id": cid,
                    "name": title,
                    "kind": "group",
                    "messageCount": len(messages),
                    "lastTimestamp": last_timestamp,
                    "preview": preview,
                    "discordUrl": discord_url,
                }
            )
            continue

        guild = channel.get("guild") if isinstance(channel.get("guild"), dict) else {}
        server_id = str(guild.get("id") or "")
        server_name = str(guild.get("name") or "")
        channel_name = str(channel.get("name") or "").strip()
        parsed_channel, parsed_server = split_channel_label(label)
        if not channel_name:
            channel_name = parsed_channel
        if not server_name:
            server_name = match_server_name(label, known_names) or parsed_server or "Unknown server"
        if not server_id:
            server_id = name_to_id.get(server_name) or f"name:{server_name}"

        if server_id not in servers:
            servers[server_id] = {
                "id": server_id,
                "name": server_name,
                "member": server_id in server_index,
                "channels": [],
                "messageCount": 0,
                "lastTimestamp": "",
            }
            name_to_id[server_name] = server_id

        convo = {
            "id": cid,
            "kind": "server",
            "title": f"{channel_name} · {server_name}",
            "subtitle": server_name,
            "serverId": server_id,
            "serverName": server_name,
            "channelName": channel_name,
            "channelType": channel_type,
            "messageCount": len(messages),
            "lastTimestamp": last_timestamp,
            "preview": preview,
            "discordUrl": conversation_discord_url("server", cid, server_id),
            "messages": messages,
        }
        conversations[cid] = convo
        servers[server_id]["channels"].append(
            {
                "id": cid,
                "name": channel_name,
                "type": channel_type,
                "messageCount": len(messages),
                "lastTimestamp": last_timestamp,
                "preview": preview,
            }
        )
        servers[server_id]["messageCount"] += len(messages)
        if last_timestamp > servers[server_id]["lastTimestamp"]:
            servers[server_id]["lastTimestamp"] = last_timestamp

    server_list = list(servers.values())
    for server in server_list:
        server["channels"].sort(
            key=lambda c: (c["lastTimestamp"], c["name"].casefold()), reverse=True
        )
        server["channelCount"] = len(server["channels"])
    server_list.sort(key=lambda s: (s["lastTimestamp"], s["name"].casefold()), reverse=True)

    people.sort(key=lambda p: (p["lastTimestamp"], p["name"].casefold()), reverse=True)

    recent = []
    for convo in conversations.values():
        for message in convo["messages"]:
            recent.append(
                {
                    "conversationId": convo["id"],
                    "kind": convo["kind"],
                    "title": convo["channelName"] if convo["kind"] != "server" else convo["title"],
                    "serverName": convo["serverName"],
                    "timestamp": message["timestamp"],
                    "contents": message["contents"],
                    "attachments": message["attachments"],
                    "messageId": message["id"],
                }
            )
    recent.sort(key=lambda m: (m["timestamp"], m["messageId"]), reverse=True)

    dm_people = sum(1 for p in people if p["kind"] == "dm")
    return {
        "title": APP_TITLE,
        "source": str(source.path),
        "stats": {
            "servers": len(server_list),
            "people": dm_people,
            "conversations": len(conversations),
            "messages": sum(c["messageCount"] for c in conversations.values()),
        },
        "servers": server_list,
        "people": people,
        "conversations": conversations,
        "recent": recent[:40],
    }


def default_prefs() -> dict:
    return {
        "removedServers": [],
        "removedPeople": [],
        "removedConversations": [],
        "removedMessages": [],
        "customInvites": {},
    }


def activity_files(source: ExportSource) -> list[str]:
    found = sorted(
        name
        for name in source.names
        if name.startswith("Activity/")
        and name.endswith(".json")
        and Path(name).name.startswith("events-")
    )
    return found


def load_prefs() -> dict:
    prefs = default_prefs()
    if PREFS_PATH.exists():
        try:
            saved = json.loads(PREFS_PATH.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                for key in prefs:
                    if key in saved:
                        prefs[key] = saved[key]
        except Exception:
            pass
    for key in ("removedServers", "removedPeople", "removedConversations", "removedMessages"):
        prefs[key] = [str(item) for item in prefs.get(key) or []]
    if not isinstance(prefs.get("customInvites"), dict):
        prefs["customInvites"] = {}
    return prefs


def save_prefs(prefs: dict) -> None:
    PREFS_PATH.write_text(json.dumps(prefs, indent=2, ensure_ascii=False), encoding="utf-8")


def clean_invite_code(value: str) -> str:
    text = str(value or "").strip()
    text = re.sub(r"^https?://", "", text, flags=re.I)
    text = re.sub(r"^(www\.)?(discord\.gg|discord(?:app)?\.com/invite)/", "", text, flags=re.I)
    text = text.split("?")[0].split("/")[0].strip()
    return text if INVITE_RE.match(text) else ""


def scan_invites(source: ExportSource) -> dict:
    if INVITE_CACHE.exists():
        try:
            cached = json.loads(INVITE_CACHE.read_text(encoding="utf-8"))
            if isinstance(cached, dict) and cached.get("invites"):
                return cached["invites"]
        except Exception:
            pass

    latest: dict[str, dict] = {}

    def consider(guild_id: str, code: str, timestamp: str) -> None:
        guild_id = str(guild_id or "")
        code = clean_invite_code(code)
        if not guild_id or not code:
            return
        current = latest.get(guild_id)
        if current is None or str(timestamp) >= str(current.get("timestamp") or ""):
            latest[guild_id] = {"code": code, "timestamp": str(timestamp or "")}

    def handle_line(line: str) -> None:
        if '"invite_code"' not in line:
            return
        try:
            rec = json.loads(line)
        except Exception:
            return
        code = rec.get("invite_code")
        if not code:
            return
        event_type = rec.get("event_type")
        guild_id = rec.get("invite_guild_id")
        if not guild_id and event_type in ("guild_joined", "guild_joined_pending"):
            guild_id = rec.get("guild_id")
        stamp = str(rec.get("timestamp") or rec.get("_ingest_ts") or "").strip('"')
        consider(str(guild_id or ""), str(code), stamp)

    for relative in activity_files(source):
        if source.zip is None:
            path = source.path / relative
            if not path.exists():
                continue
            with path.open(errors="ignore") as handle:
                for line in handle:
                    handle_line(line)
        elif source.exists(relative):
            with source.zip.open(relative) as handle:
                for raw_line in handle:
                    handle_line(raw_line.decode("utf-8", errors="ignore"))

    if source.zip is None:
        message_root = source.path / "Messages"
        folders = message_root.glob("c*") if message_root.exists() else []
    else:
        folders = []
        for name in source.names:
            parts = name.split("/")
            if len(parts) == 3 and parts[0] == "Messages" and parts[1].startswith("c") and parts[2] == "channel.json":
                folders.append(parts[1])

    for folder in folders:
        folder_name = folder.name if hasattr(folder, "name") else str(folder)
        channel = source.read_json(f"Messages/{folder_name}/channel.json", {})
        guild = channel.get("guild") if isinstance(channel, dict) else {}
        guild_id = str((guild or {}).get("id") or "")
        if not guild_id:
            continue
        for message in source.read_json(f"Messages/{folder_name}/messages.json", []):
            if not isinstance(message, dict):
                continue
            for code in re.findall(
                r"(?:discord\.gg|discord(?:app)?\.com/invite)/([A-Za-z0-9-]+)",
                str(message.get("Contents") or ""),
                flags=re.I,
            ):
                consider(guild_id, code, str(message.get("Timestamp") or ""))

    INVITE_CACHE.write_text(
        json.dumps({"invites": latest}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return latest


def attach_invites(archive: dict, invites: dict, prefs: dict) -> None:
    custom = prefs.get("customInvites") or {}
    for server in archive["servers"]:
        code = clean_invite_code(custom.get(server["id"], ""))
        source = "saved" if code else ""
        if not code:
            found = invites.get(server["id"]) or {}
            code = clean_invite_code(found.get("code", ""))
            source = "export" if code else ""
        server["inviteCode"] = code
        server["inviteUrl"] = f"https://discord.gg/{code}" if code else ""
        server["inviteSource"] = source
        if server["id"].isdigit():
            server["discordUrl"] = f"https://discord.com/channels/{server['id']}"
        else:
            server["discordUrl"] = ""


def apply_prefs(archive: dict, prefs: dict) -> dict:
    removed_servers = set(prefs.get("removedServers") or [])
    removed_people = set(prefs.get("removedPeople") or [])
    removed_conversations = set(prefs.get("removedConversations") or [])
    removed_messages = set(prefs.get("removedMessages") or [])

    conversations = {}
    for cid, convo in archive["conversations"].items():
        if cid in removed_conversations or cid in removed_people:
            continue
        if convo.get("serverId") and convo["serverId"] in removed_servers:
            continue
        messages = [m for m in convo["messages"] if m["id"] not in removed_messages]
        updated = dict(convo)
        updated["messages"] = messages
        updated["messageCount"] = len(messages)
        updated["lastTimestamp"] = messages[-1]["timestamp"] if messages else ""
        if messages:
            last = messages[-1]
            updated["preview"] = last["contents"].strip() or (
                "Attachment" if last["attachments"] else "No text content"
            )
        else:
            updated["preview"] = ""
        conversations[cid] = updated

    servers = []
    for server in archive["servers"]:
        if server["id"] in removed_servers:
            continue
        channels = []
        message_count = 0
        last_timestamp = ""
        for channel in server["channels"]:
            convo = conversations.get(channel["id"])
            if not convo:
                continue
            channels.append(
                {
                    **channel,
                    "messageCount": convo["messageCount"],
                    "lastTimestamp": convo["lastTimestamp"],
                    "preview": convo["preview"],
                }
            )
            message_count += convo["messageCount"]
            if convo["lastTimestamp"] > last_timestamp:
                last_timestamp = convo["lastTimestamp"]
        servers.append(
            {
                **server,
                "channels": channels,
                "channelCount": len(channels),
                "messageCount": message_count,
                "lastTimestamp": last_timestamp,
            }
        )

    people = []
    for person in archive["people"]:
        if person["id"] in removed_people or person["id"] in removed_conversations:
            continue
        convo = conversations.get(person["id"])
        if not convo:
            continue
        people.append(
            {
                **person,
                "messageCount": convo["messageCount"],
                "lastTimestamp": convo["lastTimestamp"],
                "preview": convo["preview"],
            }
        )

    recent = []
    for convo in conversations.values():
        for message in convo["messages"]:
            recent.append(
                {
                    "conversationId": convo["id"],
                    "kind": convo["kind"],
                    "title": convo["channelName"] if convo["kind"] != "server" else convo["title"],
                    "serverName": convo["serverName"],
                    "timestamp": message["timestamp"],
                    "contents": message["contents"],
                    "attachments": message["attachments"],
                    "messageId": message["id"],
                }
            )
    recent.sort(key=lambda m: (m["timestamp"], m["messageId"]), reverse=True)

    removed = {
        "servers": [
            {"id": s["id"], "name": s["name"]}
            for s in archive["servers"]
            if s["id"] in removed_servers
        ],
        "people": [
            {"id": p["id"], "name": p["name"]}
            for p in archive["people"]
            if p["id"] in removed_people or p["id"] in removed_conversations
        ],
        "conversations": [
            {"id": c["id"], "title": c["title"]}
            for c in archive["conversations"].values()
            if c["id"] in removed_conversations
        ],
        "messages": len(removed_messages),
    }

    return {
        **archive,
        "stats": {
            "servers": len(servers),
            "people": sum(1 for p in people if p["kind"] == "dm"),
            "conversations": len(conversations),
            "messages": sum(c["messageCount"] for c in conversations.values()),
        },
        "servers": servers,
        "people": people,
        "conversations": conversations,
        "recent": recent[:40],
        "removed": removed,
        "removedCount": (
            len(removed["servers"])
            + len(removed["people"])
            + len(removed["conversations"])
            + removed["messages"]
        ),
    }


ARCHIVE = None
ARCHIVE_ERROR = None
INVITES = {}
PREFS = default_prefs()


def load_archive(path: Path | None = None):
    global ARCHIVE, ARCHIVE_ERROR, INVITES, PREFS
    source = None
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        source = ExportSource(path or find_export())
        ARCHIVE = build_archive(source)
        PREFS = load_prefs()
        INVITES = scan_invites(source)
        attach_invites(ARCHIVE, INVITES, PREFS)
        ARCHIVE_ERROR = None
    except Exception as exc:
        ARCHIVE = None
        ARCHIVE_ERROR = str(exc)
    finally:
        if source is not None:
            source.close()


def clear_invite_cache() -> None:
    if INVITE_CACHE.exists():
        INVITE_CACHE.unlink()


def save_uploaded_zip(handler: BaseHTTPRequestHandler) -> Path:
    length = int(handler.headers.get("Content-Length") or 0)
    if length <= 0:
        raise ValueError("Choose a Discord export ZIP to upload.")
    if length > MAX_UPLOAD_BYTES:
        raise ValueError("That file is too large to load in this local viewer.")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    partial = UPLOAD_DIR / "export.zip.part"
    remaining = length
    try:
        with partial.open("wb") as output:
            while remaining > 0:
                chunk = handler.rfile.read(min(1024 * 1024, remaining))
                if not chunk:
                    raise ValueError("The upload ended before the ZIP was fully received.")
                output.write(chunk)
                remaining -= len(chunk)
        if not is_export(partial):
            raise ValueError(
                "That ZIP does not look like a Discord data export. It should contain Messages/index.json."
            )
        final_path = UPLOAD_DIR / "export.zip"
        partial.replace(final_path)
        return final_path
    except Exception:
        if partial.exists():
            partial.unlink()
        raise


def current_archive() -> dict:
    attach_invites(ARCHIVE, INVITES, PREFS)
    return apply_prefs(ARCHIVE, PREFS)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def send_bytes(self, status: int, body: bytes, content_type: str):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, status: int, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_bytes(status, body, "application/json; charset=utf-8")

    def do_GET(self):
        parsed = urlparse(self.path)
        path = unquote(parsed.path)

        if path == "/api/archive":
            if ARCHIVE is None:
                self.send_json(
                    409,
                    {
                        "error": ARCHIVE_ERROR or "No Discord export loaded yet.",
                        "needsExport": True,
                    },
                )
                return
            self.send_json(200, current_archive())
            return

        if path == "/api/health":
            self.send_json(
                200,
                {
                    "ok": ARCHIVE is not None,
                    "needsExport": ARCHIVE is None,
                    "error": ARCHIVE_ERROR,
                },
            )
            return

        if path == "/sample-export.zip":
            if not SAMPLE_EXPORT.is_file():
                self.send_bytes(404, b"Sample export not found", "text/plain; charset=utf-8")
                return
            self.send_bytes(200, SAMPLE_EXPORT.read_bytes(), "application/zip")
            return

        relative = "index.html" if path in ("/", "/index.html") else path.lstrip("/")
        target = (WEB / relative).resolve()
        if WEB not in target.parents and target != WEB:
            self.send_bytes(403, b"Forbidden", "text/plain; charset=utf-8")
            return
        if not target.is_file():
            self.send_bytes(404, b"Not found", "text/plain; charset=utf-8")
            return
        content_type = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type in (
            "application/javascript",
            "application/json",
        ):
            content_type += "; charset=utf-8"
        self.send_bytes(200, target.read_bytes(), content_type)

    def do_POST(self):
        global PREFS
        parsed = urlparse(self.path)
        path = unquote(parsed.path)

        if path == "/api/upload":
            try:
                with ARCHIVE_LOCK:
                    uploaded = save_uploaded_zip(self)
                    clear_invite_cache()
                    load_archive(uploaded)
                    if ARCHIVE is None:
                        raise ValueError(ARCHIVE_ERROR or "Could not read that Discord export.")
                    self.send_json(200, current_archive())
            except Exception as exc:
                self.send_json(400, {"error": str(exc)})
            return

        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8") or "{}")
        except Exception:
            self.send_json(400, {"error": "Invalid JSON"})
            return
        if ARCHIVE is None:
            self.send_json(409, {"error": ARCHIVE_ERROR or "No Discord export loaded yet.", "needsExport": True})
            return

        kind = str(payload.get("kind") or "")
        item_id = str(payload.get("id") or "")
        action = str(payload.get("action") or "")

        if path == "/api/remove":
            key = {
                "server": "removedServers",
                "person": "removedPeople",
                "conversation": "removedConversations",
                "message": "removedMessages",
            }.get(kind)
            if not key or not item_id:
                self.send_json(400, {"error": "Choose a record to remove"})
                return
            if item_id not in PREFS[key]:
                PREFS[key].append(item_id)
            save_prefs(PREFS)
            self.send_json(200, current_archive())
            return

        if path == "/api/restore":
            if action == "all":
                PREFS = default_prefs() | {"customInvites": PREFS.get("customInvites") or {}}
                save_prefs(PREFS)
                self.send_json(200, current_archive())
                return
            key = {
                "server": "removedServers",
                "person": "removedPeople",
                "conversation": "removedConversations",
                "message": "removedMessages",
            }.get(kind)
            if not key or not item_id:
                self.send_json(400, {"error": "Choose a record to restore"})
                return
            PREFS[key] = [item for item in PREFS[key] if item != item_id]
            save_prefs(PREFS)
            self.send_json(200, current_archive())
            return

        if path == "/api/invite":
            server_id = str(payload.get("serverId") or "")
            code = clean_invite_code(payload.get("invite") or "")
            if not server_id or not code:
                self.send_json(400, {"error": "Paste a Discord invite link or code"})
                return
            PREFS.setdefault("customInvites", {})[server_id] = code
            save_prefs(PREFS)
            self.send_json(200, current_archive())
            return

        self.send_json(404, {"error": "Not found"})


def main():
    load_archive()
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    url = f"http://{HOST}:{PORT}/"
    print(f"{APP_TITLE}", flush=True)
    if ARCHIVE is None:
        print("No Discord export loaded yet. Upload your data ZIP in the browser.", flush=True)
    else:
        stats = current_archive()["stats"]
        print(
            f"Loaded {stats['servers']} servers, {stats['people']} people, {stats['messages']} messages",
            flush=True,
        )
    print(f"Open {url}", flush=True)
    if os.environ.get("DISCORD_ARCHIVE_NO_BROWSER") != "1":
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
        server.server_close()


if __name__ == "__main__":
    main()
