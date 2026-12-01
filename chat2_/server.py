"""chat2_: local single-user chat on Amazon Bedrock (Converse API). Standard library + boto3."""
from __future__ import annotations

import datetime
import json
import os
import re
import sys
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

HERE = Path(__file__).resolve().parent
CHATS_DIR = HERE / "chats"
HOST, PORT = "127.0.0.1", 8091
MAX_HISTORY_MESSAGES = 80
MAX_BODY_BYTES = 500_000
DEFAULT_MAX_TOKENS = 4096
REGION = os.environ.get("AWS_REGION", "us-east-2")
PROFILE = os.environ.get("AWS_PROFILE", "project-one-test")

# Swap models here, or with BEDROCK_MODEL (default) / BEDROCK_MODELS (comma-separated list).
BUILTIN_MODELS = [
    "us.amazon.nova-lite-v1:0",
    "us.amazon.nova-pro-v1:0",
    "us.amazon.nova-micro-v1:0",
    "us.amazon.nova-2-lite-v1:0",
]
DEFAULT_MODEL = os.environ.get("BEDROCK_MODEL") or BUILTIN_MODELS[0]
FALLBACK_SYSTEM = ("You are a helpful assistant. No persona.md/persona.txt was found in chat2_. "
                   "Answer helpfully. The user can add a persona file anytime.")
ID_RE = re.compile(r"^[a-zA-Z0-9_-]+$")


def max_tokens() -> int:
    v = os.environ.get("BEDROCK_MAX_TOKENS", "")
    return int(v) if v.isdigit() else DEFAULT_MAX_TOKENS


def model_list() -> list:
    raw = os.environ.get("BEDROCK_MODELS")
    models = [m.strip() for m in raw.split(",") if m.strip()] if raw else list(BUILTIN_MODELS)
    models.insert(0, DEFAULT_MODEL)
    return list(dict.fromkeys(models))


_session = boto3.Session(profile_name=PROFILE, region_name=REGION)
_client = _session.client(
    "bedrock-runtime",
    config=Config(retries={"max_attempts": 5, "mode": "adaptive"}, read_timeout=180, connect_timeout=10),
)


class ApiError(Exception):
    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()


def persona() -> tuple:
    """(file name or None, text). First existing of persona.md / persona.txt; read fresh every call."""
    for name in ("persona.md", "persona.txt"):
        p = HERE / name
        if p.is_file():
            return name, p.read_text(encoding="utf-8").strip()
    return None, ""


# ---- storage ----------------------------------------------------------------
def chat_path(chat_id: str) -> Path:
    return CHATS_DIR / f"{chat_id}.json"


def load_chat(chat_id: str) -> dict | None:
    p = chat_path(chat_id)
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def save_chat(chat: dict) -> None:
    CHATS_DIR.mkdir(exist_ok=True)
    p = chat_path(chat["id"])
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(chat, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(p)


def list_chats() -> list:
    out = []
    if CHATS_DIR.is_dir():
        for p in CHATS_DIR.glob("*.json"):
            try:
                c = json.loads(p.read_text(encoding="utf-8"))
                out.append({"id": c["id"], "title": c.get("title"), "created_at": c.get("created_at"),
                            "updated_at": c.get("updated_at"), "message_count": len(c.get("messages", []))})
            except (OSError, ValueError, KeyError):
                continue
    out.sort(key=lambda c: c.get("updated_at") or "", reverse=True)
    return out


def auto_title(text: str) -> str:
    t = re.sub(r"\s+", " ", text).strip()
    if not t:
        return "New chat"
    return t[:48].rstrip() + "…" if len(t) > 48 else t


# ---- Bedrock ----------------------------------------------------------------
def api_messages(history: list, new_text: str) -> list:
    msgs = []
    for m in history[-MAX_HISTORY_MESSAGES:]:
        content = (m.get("content") or "").strip()
        if m.get("role") in ("user", "assistant") and content:
            msgs.append({"role": m["role"], "content": [{"text": content}]})
    # Converse requires the conversation to start with a user turn and alternate.
    while msgs and msgs[0]["role"] != "user":
        msgs.pop(0)
    msgs.append({"role": "user", "content": [{"text": new_text}]})
    return msgs


def converse(model: str, system: str, messages: list) -> tuple:
    try:
        resp = _client.converse(
            modelId=model,
            messages=messages,
            system=[{"text": system}],
            inferenceConfig={"maxTokens": max_tokens()},
        )
    except ClientError as e:
        code = e.response.get("Error", {}).get("Code", "")
        msg = e.response.get("Error", {}).get("Message", "")
        if code == "ThrottlingException":
            raise ApiError("Bedrock is throttling requests. Wait a few seconds and try again.")
        if code in ("ModelTimeoutException", "ServiceUnavailableException", "InternalServerException"):
            raise ApiError("Bedrock is temporarily unavailable. Try again shortly.")
        if code in ("ExpiredTokenException", "UnrecognizedClientException"):
            raise ApiError(f"AWS credentials expired. Run: aws login --region {REGION} --profile {PROFILE}")
        raise ApiError(f"Bedrock error {code}: {msg}")
    except BotoCoreError as e:
        hint = ""
        if "credential" in str(e).lower() or "login" in str(e).lower() or "token" in str(e).lower():
            hint = f" Try: aws login --region {REGION} --profile {PROFILE}"
        raise ApiError(f"AWS error: {e}.{hint}")
    blocks = resp.get("output", {}).get("message", {}).get("content", [])
    text = "".join(b.get("text", "") for b in blocks if "text" in b).strip()
    return text, resp.get("stopReason") or "unknown"


# ---- HTTP -------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    server_version = "chat2_"

    def log_message(self, fmt, *args):
        sys.stderr.write("[chat2_] %s %s\n" % (self.address_string(), fmt % args))

    def _json(self, status: int, obj) -> None:
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n >= MAX_BODY_BYTES:
            raise ApiError("Body must be JSON", 400)
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except ValueError:
            raise ApiError("Body must be JSON", 400)

    def _optional_body(self) -> dict:
        try:
            b = self._body()
            return b if isinstance(b, dict) else {}
        except ApiError:
            return {}

    def _route(self, fn) -> None:
        try:
            fn()
        except ApiError as e:
            self._json(e.status, {"error": str(e)})
        except Exception as e:  # never drop the connection without a JSON body
            self._json(500, {"error": f"Server error: {e}"})

    def _parts(self) -> list:
        return [p for p in self.path.split("?")[0].split("/") if p]

    def _chat_id(self, parts: list) -> str:
        cid = parts[2]
        if not ID_RE.match(cid):
            raise ApiError("invalid chat id", 400)
        return cid

    # GET
    def do_GET(self):
        self._route(self._get)

    def _get(self):
        parts = self._parts()
        if not parts:
            data = (HERE / "chat.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        elif parts == ["api", "health"]:
            try:
                creds = _session.get_credentials() is not None
            except Exception:
                creds = False
            name, text = persona()
            self._json(200, {"ok": True, "api_key_loaded": creds, "model": DEFAULT_MODEL,
                             "default_model": DEFAULT_MODEL, "models": model_list(),
                             "persona_loaded": bool(text), "persona_file": name,
                             "persona_chars": len(text)})
        elif parts == ["api", "models"]:
            self._json(200, {"default": DEFAULT_MODEL, "models": model_list()})
        elif parts == ["api", "chats"]:
            self._json(200, {"chats": list_chats()})
        elif len(parts) == 3 and parts[:2] == ["api", "chats"]:
            chat = load_chat(self._chat_id(parts))
            if chat is None:
                raise ApiError("chat not found", 404)
            self._json(200, chat)
        else:
            raise ApiError("Not found", 404)

    # POST
    def do_POST(self):
        self._route(self._post)

    def _post(self):
        parts = self._parts()
        if parts == ["api", "chats"]:
            b = self._optional_body()
            ts = now()
            chat = {"id": uuid.uuid4().hex[:12],
                    "title": (str(b.get("title") or "").strip() or "New chat"),
                    "model": (str(b.get("model") or "").strip() or DEFAULT_MODEL),
                    "created_at": ts, "updated_at": ts, "messages": []}
            save_chat(chat)
            self._json(201, chat)
        elif len(parts) == 4 and parts[:2] == ["api", "chats"] and parts[3] == "messages":
            self._send_message(self._chat_id(parts))
        else:
            raise ApiError("Not found", 404)

    def _send_message(self, chat_id: str):
        chat = load_chat(chat_id)
        if chat is None:
            raise ApiError("chat not found", 404)
        b = self._body()
        if not isinstance(b, dict):
            raise ApiError("Body must be a JSON object", 400)
        message = str(b.get("message") or "").strip()
        if not message:
            raise ApiError("message is required", 400)
        model = str(b.get("model") or "").strip() or chat.get("model") or DEFAULT_MODEL
        _, text = persona()
        reply, stop = converse(model, text or FALLBACK_SYSTEM, api_messages(chat.get("messages", []), message))
        if not reply:
            raise ApiError(f"Model returned no text (stopReason: {stop}). Nothing was saved.")
        if (not chat.get("messages") and not chat.get("title_custom")
                and (chat.get("title") in (None, "", "New chat"))):
            chat["title"] = auto_title(message)
        chat["model"] = model
        chat.setdefault("messages", []).extend([{"role": "user", "content": message},
                                                {"role": "assistant", "content": reply}])
        chat["updated_at"] = now()
        save_chat(chat)
        self._json(200, {"reply": reply, "model": model, "chat": chat})

    # PATCH
    def do_PATCH(self):
        self._route(self._patch)

    def _patch(self):
        parts = self._parts()
        if not (len(parts) == 3 and parts[:2] == ["api", "chats"]):
            raise ApiError("Not found", 404)
        chat = load_chat(self._chat_id(parts))
        if chat is None:
            raise ApiError("chat not found", 404)
        b = self._body()
        if not isinstance(b, dict):
            raise ApiError("Body must be a JSON object", 400)
        if "title" not in b and "model" not in b:
            raise ApiError("provide title and/or model", 400)
        if "title" in b:
            t = str(b["title"] or "").strip()
            if not t:
                raise ApiError("title cannot be empty", 400)
            chat["title"] = t[:120].rstrip() + "…" if len(t) > 120 else t
            chat["title_custom"] = True
        if "model" in b:
            m = str(b["model"] or "").strip()
            if not m:
                raise ApiError("model cannot be empty", 400)
            chat["model"] = m
        chat["updated_at"] = now()
        save_chat(chat)
        self._json(200, chat)

    # DELETE
    def do_DELETE(self):
        self._route(self._delete)

    def _delete(self):
        parts = self._parts()
        if not (len(parts) == 3 and parts[:2] == ["api", "chats"]):
            raise ApiError("Not found", 404)
        cid = self._chat_id(parts)
        p = chat_path(cid)
        if not p.is_file():
            raise ApiError("chat not found", 404)
        p.unlink()
        self._json(200, {"ok": True})


def main() -> None:
    try:
        have = _session.get_credentials() is not None
    except Exception:
        have = False
    print("AWS credentials loaded (profile %s, %s)" % (PROFILE, REGION) if have else
          "WARNING: no AWS credentials. Run: aws login --region %s --profile %s" % (REGION, PROFILE))
    name, text = persona()
    print(f"Persona loaded from {name} ({len(text)} chars)" if text else
          f"Persona file {name} exists but is empty" if name else
          "No persona.md or persona.txt yet — add one when ready")
    print(f"chat2_ server: http://{HOST}:{PORT}/\nCtrl+C to stop")
    try:
        ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
