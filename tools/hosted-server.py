"""Game server for hosting Hot Entry on a website, so players need nothing on their own PC.

It does the jobs the two local helpers do at home:
  * the suspect's brain: Claude (Haiku) answers in place of the local Raon-1 nano model.
    It speaks the same small chat API the game already uses (/v1/chat/completions with one tool).
  * voices and talking out loud: /tts and /stt through ElevenLabs (the code in voice-server.py).

The API keys stay on the server. Players only get the AI and voices after opening the private
link once (/unlock?k=ACCESS_KEY sets a cookie); without it the game still works with scripted
lines and the browser's voice. Daily limits stop anyone from running up the bill: when one is
reached the game quietly falls back the same way.

  pip install anthropic
  python tools/hosted-server.py --env-file /etc/hot-entry/keys.env [--port 8095]

keys.env holds ANTHROPIC_API_KEY, ELEVENLABS_API_KEY and HOT_ENTRY_ACCESS (the private link key).
Put it behind a web server at /hot-entry-api/ (see README, "Hosting it").
"""
import argparse
import copy
import datetime
import hmac
import importlib.util
import json
import os
import re
import secrets
import sys
import threading
import time
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import anthropic

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("voice_server", os.path.join(HERE, "voice-server.py"))
voice = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(voice)

MODEL = "claude-haiku-5-5"  # fast and cheap: well under a cent for a whole negotiation
COOKIE = "he_access"
LIMITS = {  # per day, for everyone together; override in keys.env
    "chat_calls": int(os.environ.get("HOT_ENTRY_DAILY_CHATS", 1500)),
    "tts_chars": int(os.environ.get("HOT_ENTRY_DAILY_TTS_CHARS", 25000)),
    "stt_bytes": int(os.environ.get("HOT_ENTRY_DAILY_STT_BYTES", 20 * 1024 * 1024)),
}
MAX_MSGS, MAX_MSG_CHARS, MAX_TOTAL_CHARS = 40, 6000, 30000
# The game asks for exactly two things: his next line on the phone, and a new suspect for each call.
TOOLS_MAX_TOKENS = {"respond": 400, "create_suspect": 1800}
TTS_TTL = 90  # seconds a prepared voice line waits for the player's browser to fetch it

ACCESS = ""
CLIENT = None
STATE_FILE = ""
_lock = threading.Lock()
_used = {"day": "", "chat_calls": 0, "tts_chars": 0, "stt_bytes": 0}
_tts_jobs = {}  # id -> one prepared voice line (text, voice, model), streamed once, then replayable


def read_env(path):
    vals = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            m = re.match(r"\s*([A-Z_][A-Z0-9_]*)\s*=\s*['\"]?([^'\"\r\n#]*)", line)
            if m:
                vals[m.group(1)] = m.group(2).strip()
    return vals


def spend(kind, amount):
    """Count use against today's limit. False when the limit is reached."""
    with _lock:
        today = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
        if _used["day"] != today:
            _used.update(day=today, chat_calls=0, tts_chars=0, stt_bytes=0)
        if _used[kind] + amount > LIMITS[kind]:
            return False
        _used[kind] += amount
        if STATE_FILE:
            try:
                with open(STATE_FILE, "w", encoding="utf-8") as f:
                    json.dump(_used, f)
            except OSError:
                pass
        return True


def strict_schema(schema):
    """Structured output wants every object closed."""
    s = copy.deepcopy(schema)

    def close(node):
        if isinstance(node, dict):
            if node.get("type") == "object":
                node["additionalProperties"] = False
                node.setdefault("required", list(node.get("properties", {})))
            for v in node.values():
                close(v)
        elif isinstance(node, list):
            for v in node:
                close(v)

    close(s)
    return s


def chat(req):
    """The game's chat request (OpenAI style, one tool) -> Claude with structured output -> the same reply shape."""
    msgs = req.get("messages")
    tools = req.get("tools") or []
    if not isinstance(msgs, list) or not msgs or len(msgs) > MAX_MSGS or not tools:
        raise ValueError("bad chat request")
    fn = tools[0].get("function") or {}
    name, schema = str(fn.get("name") or "respond"), fn.get("parameters")
    if name not in TOOLS_MAX_TOKENS or not isinstance(schema, dict) or len(json.dumps(schema)) > 12000:
        raise ValueError("bad tool")
    try:
        max_tokens = max(100, min(TOOLS_MAX_TOKENS[name], int(req.get("max_tokens") or 300)))
    except (TypeError, ValueError):
        max_tokens = 300
    system, turns, total = [], [], 0
    for m in msgs:
        role, text = m.get("role"), m.get("content")
        if not isinstance(text, str) or len(text) > MAX_MSG_CHARS or role not in ("system", "user", "assistant"):
            raise ValueError("bad message")
        total += len(text)
        if role == "system":
            system.append(text)
        elif turns and turns[-1]["role"] == role:
            turns[-1]["content"] += "\n" + text
        else:
            turns.append({"role": role, "content": text})
    if total > MAX_TOTAL_CHARS or not turns or turns[-1]["role"] != "user":
        raise ValueError("bad conversation")
    if turns[0]["role"] != "user":
        turns.insert(0, {"role": "user", "content": "(The call connects.)"})
    system.append("Answer with the JSON object only: the fields of the " + name + " tool described above.")
    resp = CLIENT.messages.create(
        model=MODEL,
        max_tokens=max_tokens,
        thinking={"type": "disabled"},  # a phone reply should come back fast
        system="\n\n".join(system),
        messages=turns,
        output_config={"format": {"type": "json_schema", "schema": strict_schema(schema)}},
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("declined")
    text = next((b.text for b in resp.content if b.type == "text"), "")
    args = json.loads(text)
    if isinstance(args.get("say"), str):
        args["say"] = args["say"][:500]
    return {"model": MODEL, "choices": [{"index": 0, "finish_reason": "tool_calls", "message": {
        "role": "assistant", "content": None,
        "tool_calls": [{"id": resp.id, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}}]}


class Handler(BaseHTTPRequestHandler):
    server_version = "HotEntryHosted/1"

    def _allowed(self):
        cookies = self.headers.get("Cookie") or ""
        m = re.search(r"(?:^|;\s*)" + COOKIE + r"=([A-Za-z0-9_-]+)", cookies)
        return bool(ACCESS) and bool(m) and hmac.compare_digest(m.group(1), ACCESS)

    def _json(self, code, obj, headers=None):
        data = json.dumps(obj).encode()
        self.send_response(code)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body(self, limit):
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > limit:
            return None
        return self.rfile.read(n)

    def do_GET(self):
        path, _, query = self.path.partition("?")
        if path == "/unlock":
            k = re.search(r"(?:^|&)k=([A-Za-z0-9_-]+)", query)
            if not (ACCESS and k and hmac.compare_digest(k.group(1), ACCESS)):
                return self._json(403, {"error": "that link is not valid"})
            self.send_response(302)
            self.send_header("Set-Cookie", "%s=%s; Path=/; Max-Age=2592000; HttpOnly; Secure; SameSite=Lax" % (COOKIE, ACCESS))
            self.send_header("Location", "/hot-entry/")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if path.startswith("/tts/stream/"):
            if not self._allowed():
                return self._json(403, {"error": "open the private link first"})
            return self._tts_stream(path[len("/tts/stream/"):])
        if path == "/health":
            ok = self._allowed() and _used.get("chat_calls", 0) < LIMITS["chat_calls"]
            return self._json(200 if ok else 403, {"ok": ok})
        self._json(404, {"error": "not found"})

    def do_POST(self):
        path = self.path.split("?")[0]
        if not self._allowed():
            return self._json(403, {"error": "open the private link first"})
        if path == "/v1/chat/completions":
            return self._chat()
        if path == "/tts":
            return self._tts()
        if path == "/tts/open":
            return self._tts_open()
        if path == "/stt":
            return self._stt()
        self._json(404, {"error": "not found"})

    def _chat(self):
        raw = self._body(64 * 1024)
        if raw is None:
            return self._json(400, {"error": "bad request"})
        if not spend("chat_calls", 1):
            return self._json(429, {"error": "daily limit reached"})
        try:
            return self._json(200, chat(json.loads(raw)))
        except (ValueError, TypeError, KeyError) as e:
            return self._json(400, {"error": str(e)[:100]})
        except anthropic.RateLimitError:
            return self._json(503, {"error": "busy"})
        except anthropic.APIStatusError as e:
            sys.stderr.write("Claude %s\n" % e.status_code)
            return self._json(502, {"error": "Claude %s" % e.status_code})
        except anthropic.APIConnectionError:
            return self._json(502, {"error": "Claude unreachable"})
        except RuntimeError:
            return self._json(502, {"error": "declined"})

    def _tts(self):
        raw = self._body(4096)
        try:
            req = json.loads(raw or b"")
            text = re.sub(r"\s+", " ", str(req.get("text", ""))).strip()[: voice.MAX_CHARS]
            vid, model = str(req.get("voice", "")), str(req.get("model") or voice.MODEL)
        except (ValueError, TypeError, AttributeError):
            return self._json(400, {"error": "bad request"})
        if not text or not voice.VOICE_RE.match(vid) or model not in voice.MODELS:
            return self._json(400, {"error": "need text, a voice id and a known model"})
        if not spend("tts_chars", len(text)):
            return self._json(429, {"error": "daily voice limit reached"})
        try:
            audio = voice.speak(text, vid, model)
        except urllib.error.HTTPError as e:
            sys.stderr.write("ElevenLabs %s\n" % e.code)
            return self._json(502, {"error": "ElevenLabs %s" % e.code})
        except Exception:
            return self._json(502, {"error": "ElevenLabs unreachable"})
        self.send_response(200)
        self.send_header("Content-Type", "audio/mpeg")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(audio)))
        self.end_headers()
        self.wfile.write(audio)

    def _tts_request(self):
        """Reads {text, voice, model} and counts it against the daily voice limit. Returns the job or None."""
        raw = self._body(4096)
        try:
            req = json.loads(raw or b"")
            text = re.sub(r"\s+", " ", str(req.get("text", ""))).strip()[: voice.MAX_CHARS]
            vid, model = str(req.get("voice", "")), str(req.get("model") or voice.MODEL)
        except (ValueError, TypeError, AttributeError):
            self._json(400, {"error": "bad request"})
            return None
        if not text or not voice.VOICE_RE.match(vid) or model not in voice.MODELS:
            self._json(400, {"error": "need text, a voice id and a known model"})
            return None
        if not spend("tts_chars", len(text)):
            self._json(429, {"error": "daily voice limit reached"})
            return None
        return {"text": text, "voice": vid, "model": model}

    def _tts_open(self):
        """Step 1 of a streamed line: store it and hand back an id the browser's audio player can fetch."""
        job = self._tts_request()
        if job is None:
            return
        now = time.time()
        with _lock:
            for k in [k for k, v in _tts_jobs.items() if now - v["t"] > TTS_TTL]:
                del _tts_jobs[k]
            if len(_tts_jobs) >= 200:
                return self._json(503, {"error": "busy"})
            jid = secrets.token_urlsafe(16)
            job.update(t=now, state="new", data=b"")
            _tts_jobs[jid] = job
        self._json(200, {"id": jid})

    def _tts_stream(self, jid):
        """Step 2: pass ElevenLabs' audio on as it arrives, so his voice starts in about half a second.
        A repeat fetch of the same line (some browsers ask twice) gets the saved copy, never a new bill."""
        with _lock:
            job = _tts_jobs.get(jid)
            if not job or time.time() - job["t"] > TTS_TTL:
                job = None
            elif job["state"] == "new":
                job["state"] = "busy"
            state = job and job["state"]
        if not job:
            return self._json(404, {"error": "not found"})
        if state == "done" or state == "busy-copy":
            data = job["data"]
            self.send_response(200)
            self.send_header("Content-Type", "audio/mpeg")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if state != "busy":
            return self._json(409, {"error": "still playing"})
        text, model = job["text"], job["model"]
        try:
            try:
                r = voice.open_speech(text, job["voice"], model, stream=True)
            except urllib.error.HTTPError as e:
                if model != "eleven_v3":
                    raise
                sys.stderr.write("ElevenLabs v3 %s, using flash\n" % e.code)
                text = re.sub(r"\[[^\]]*\]\s*", "", text).strip() or text
                r = voice.open_speech(text, job["voice"], voice.MODEL, stream=True)
        except urllib.error.HTTPError as e:
            sys.stderr.write("ElevenLabs %s\n" % e.code)
            job["state"] = "failed"
            return self._json(502, {"error": "ElevenLabs %s" % e.code})
        except Exception:
            job["state"] = "failed"
            return self._json(502, {"error": "ElevenLabs unreachable"})
        buf = []
        try:
            self.send_response(200)
            self.send_header("Content-Type", "audio/mpeg")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Accel-Buffering", "no")  # nginx: pass it on as it comes
            self.end_headers()
            with r:
                while True:
                    chunk = r.read1(8192)
                    if not chunk:
                        break
                    buf.append(chunk)
                    self.wfile.write(chunk)
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass  # the player cut him off
        finally:
            job["data"] = b"".join(buf)
            job["state"] = "done"

    def _stt(self):
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip()
        raw = self._body(voice.MAX_AUDIO)
        if raw is None or not ctype.startswith("audio/"):
            return self._json(400, {"error": "send recorded audio (up to 4 MB)"})
        if not spend("stt_bytes", len(raw)):
            return self._json(429, {"error": "daily listening limit reached"})
        try:
            text = voice.transcribe(raw, ctype)
        except urllib.error.HTTPError as e:
            sys.stderr.write("ElevenLabs STT %s\n" % e.code)
            return self._json(502, {"error": "ElevenLabs %s" % e.code})
        except Exception:
            return self._json(502, {"error": "ElevenLabs unreachable"})
        self._json(200, {"text": text})

    def log_message(self, fmt, *args):  # no IPs or cookies in the log
        sys.stderr.write("[hot-entry] %s\n" % (fmt % args).split(" HTTP/")[0][-80:])


def main():
    global ACCESS, CLIENT, STATE_FILE
    ap = argparse.ArgumentParser(description="Hot Entry game server (Claude + ElevenLabs)")
    ap.add_argument("--port", type=int, default=8095)
    ap.add_argument("--env-file", help="file with ANTHROPIC_API_KEY, ELEVENLABS_API_KEY and HOT_ENTRY_ACCESS")
    ap.add_argument("--state", help="file that keeps today's usage across restarts")
    a = ap.parse_args()
    env = dict(os.environ)
    if a.env_file:
        env.update(read_env(a.env_file))
    for k in ("HOT_ENTRY_DAILY_CHATS", "HOT_ENTRY_DAILY_TTS_CHARS", "HOT_ENTRY_DAILY_STT_BYTES"):
        if env.get(k, "").isdigit():
            LIMITS[{"HOT_ENTRY_DAILY_CHATS": "chat_calls", "HOT_ENTRY_DAILY_TTS_CHARS": "tts_chars",
                    "HOT_ENTRY_DAILY_STT_BYTES": "stt_bytes"}[k]] = int(env[k])
    ACCESS = env.get("HOT_ENTRY_ACCESS", "")
    missing = [k for k in ("ANTHROPIC_API_KEY", "ELEVENLABS_API_KEY") if not env.get(k)]
    if missing or not re.fullmatch(r"[A-Za-z0-9_-]{16,}", ACCESS):
        sys.exit("Need ANTHROPIC_API_KEY, ELEVENLABS_API_KEY and HOT_ENTRY_ACCESS (16+ letters, digits, - or _)")
    voice.API_KEY = env["ELEVENLABS_API_KEY"]
    CLIENT = anthropic.Anthropic(api_key=env["ANTHROPIC_API_KEY"], max_retries=1, timeout=20)
    STATE_FILE = a.state or ""
    if STATE_FILE and os.path.exists(STATE_FILE):
        try:
            _used.update(json.load(open(STATE_FILE, encoding="utf-8")))
        except (OSError, ValueError):
            pass
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    print("Hot Entry game server on http://127.0.0.1:%d  limits %s" % (a.port, LIMITS), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
