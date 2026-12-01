"""Simple web UI (standard library only). One conversation per browser session."""
from __future__ import annotations
import json
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .bedrock_client import BedrockChat
from .config import load_config
from .conversation import Conversation
from .errors import ChatError

PAGE = """<!doctype html><html><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Bedrock Chatbot</title><style>
body{font:16px system-ui;max-width:720px;margin:0 auto;padding:16px;display:flex;flex-direction:column;height:100vh;box-sizing:border-box}
#log{flex:1;overflow:auto;border:1px solid #ccc;border-radius:8px;padding:12px}
.m{margin:8px 0;padding:8px 12px;border-radius:8px;white-space:pre-wrap;max-width:85%}
.user{background:#dbeafe;margin-left:auto}.bot{background:#f1f5f9}.err{background:#fee2e2}
form{display:flex;gap:8px;margin-top:12px}input{flex:1;padding:10px;font:inherit}button{padding:10px 16px;font:inherit}
</style></head><body><h2>Bedrock Chatbot <small id=model></small></h2><div id=log></div>
<form id=f><input id=t autocomplete=off placeholder="Type a message" autofocus><button>Send</button><button type=button id=r>Reset</button></form>
<script>
const log=document.getElementById('log'),t=document.getElementById('t');
function add(c,x){const d=document.createElement('div');d.className='m '+c;d.textContent=x;log.appendChild(d);log.scrollTop=log.scrollHeight;return d}
async function post(p,b){const r=await fetch(p,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b||{})});return r.json()}
document.getElementById('f').onsubmit=async e=>{e.preventDefault();const v=t.value.trim();if(!v)return;t.value='';add('user',v);const w=add('bot','…');
const d=await post('/chat',{message:v});if(d.error){w.className='m err';w.textContent=d.error}else{w.textContent=d.reply;document.getElementById('model').textContent='('+d.model+')'}};
document.getElementById('r').onclick=async()=>{await post('/reset');log.innerHTML=''};
</script></body></html>"""


def make_handler(model):
    chat = BedrockChat(load_config(model))
    sessions: dict = {}

    class Handler(BaseHTTPRequestHandler):
        def _sid(self):
            cookie = self.headers.get("Cookie", "")
            for part in cookie.split(";"):
                k, _, v = part.strip().partition("=")
                if k == "sid" and v in sessions:
                    return v, False
            return uuid.uuid4().hex, True

        def _send(self, code, body, ctype, sid=None, new=False):
            data = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            if new and sid:
                self.send_header("Set-Cookie", f"sid={sid}; HttpOnly; SameSite=Strict; Path=/")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path != "/":
                return self._send(404, "not found", "text/plain")
            sid, new = self._sid()
            sessions.setdefault(sid, Conversation(chat))
            self._send(200, PAGE, "text/html; charset=utf-8", sid, new)

        def do_POST(self):
            sid, new = self._sid()
            convo = sessions.setdefault(sid, Conversation(chat))
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length) or b"{}")
            except (ValueError, json.JSONDecodeError):
                return self._send(400, json.dumps({"error": "Bad request"}), "application/json", sid, new)
            if self.path == "/reset":
                convo.reset()
                out = {"ok": True}
            elif self.path == "/chat":
                try:
                    out = {"reply": convo.send(str(body.get("message", ""))), "model": chat.active_model}
                except ChatError as e:
                    out = {"error": str(e)}
            else:
                return self._send(404, "{}", "application/json", sid, new)
            self._send(200, json.dumps(out), "application/json", sid, new)

        def log_message(self, *a):
            pass

    return Handler


def run(model: str | None = None, host: str = "127.0.0.1", port: int = 8080) -> None:
    server = ThreadingHTTPServer((host, port), make_handler(model))
    print(f"Chatbot web UI on http://{host}:{port}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
