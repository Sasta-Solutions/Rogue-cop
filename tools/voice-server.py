r"""Local voice helper for Hot Entry's "talk suspects down" feature.

Gives each suspect a real voice through ElevenLabs, and lets you talk out loud:
the game sends the suspect's line here for audio (POST /tts), and your recorded
speech here to be turned into text (POST /stt).
Your ElevenLabs API key stays on your PC and is never put in the game file.

Usage:
  set ELEVENLABS_API_KEY=...            (or pass --env-file path\to\.env)
  python tools/voice-server.py [--port 8090] [--env-file .env]

Only the standard library is used. The helper listens on 127.0.0.1 only and
answers only the game (a file:// page or a localhost page), so other websites
open in your browser cannot use it to spend your credits.
"""
import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODEL = "eleven_flash_v2_5"  # ElevenLabs' fastest model, made for real-time speech
MODELS = {MODEL, "eleven_v3"}  # v3 is slower (about 1 s) but can shout, whisper and crack: "[angry] ..."
MAX_AUDIO = 4 * 1024 * 1024  # about two minutes of recorded speech
MAX_CHARS = 300
VOICE_RE = re.compile(r"^[A-Za-z0-9]{10,40}$")
ORIGIN_RE = re.compile(r"^(null|https?://(localhost|127\.0\.0\.1)(:\d+)?)$")
API_KEY = ""


def load_key(env_file):
    key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if env_file:
        with open(env_file, encoding="utf-8") as f:
            for line in f:
                m = re.match(r"\s*ELEVENLABS_API_KEY\s*=\s*['\"]?([^'\"\s#]+)", line)
                if m:
                    key = m.group(1)
    return key


def transcribe(audio, ctype):
    boundary = uuid.uuid4().hex
    ext = "ogg" if "ogg" in ctype else "mp4" if "mp4" in ctype else "webm"
    crlf = "\r\n"

    def field(name, value):
        return ("--" + boundary + crlf + 'Content-Disposition: form-data; name="' + name + '"' + crlf + crlf + value + crlf).encode()

    body = (
        field("model_id", "scribe_v1")
        + field("language_code", "en")
        + field("tag_audio_events", "false")
        + ("--" + boundary + crlf + 'Content-Disposition: form-data; name="file"; filename="speech.' + ext + '"' + crlf
           + "Content-Type: " + ctype + crlf + crlf).encode()
        + audio
        + (crlf + "--" + boundary + "--" + crlf).encode()
    )
    req = urllib.request.Request(
        "https://api.elevenlabs.io/v1/speech-to-text",
        data=body,
        headers={"xi-api-key": API_KEY, "Content-Type": "multipart/form-data; boundary=" + boundary},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read()).get("text", "").strip()


def speak(text, voice, model=MODEL):
    with open_speech(text, voice, model) as r:
        return r.read()


def open_speech(text, voice, model=MODEL, stream=False):
    """Asks ElevenLabs for speech and returns the open response. With stream=True the first
    audio arrives in about half a second instead of after the whole line is made."""
    url = (
        "https://api.elevenlabs.io/v1/text-to-speech/"
        + voice
        + ("/stream" if stream else "")
        + "?output_format=mp3_44100_64"
    )
    body = json.dumps(
        {
            "text": text,
            "model_id": model,
            # v3 only takes 0, 0.5 or 1 for stability
            "voice_settings": {"stability": 0.5 if model == "eleven_v3" else 0.4, "similarity_boost": 0.8},
        }
    ).encode()
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "xi-api-key": API_KEY,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
        },
    )
    return urllib.request.urlopen(req, timeout=20)


class Handler(BaseHTTPRequestHandler):
    server_version = "HotEntryVoice/1"

    def _origin_ok(self):
        origin = self.headers.get("Origin")
        return origin is None or bool(ORIGIN_RE.match(origin))

    def _cors(self):
        origin = self.headers.get("Origin")
        if origin and ORIGIN_RE.match(origin):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Max-Age", "600")
            # Chrome asks before a public page may reach a private address
            if self.headers.get("Access-Control-Request-Private-Network"):
                self.send_header("Access-Control-Allow-Private-Network", "true")

    def _json(self, code, obj):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self._cors()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):
        if not self._origin_ok():
            return self._json(403, {"error": "origin not allowed"})
        self.send_response(204)
        self._cors()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        if not self._origin_ok():
            return self._json(403, {"error": "origin not allowed"})
        if self.path.split("?")[0] == "/health":
            return self._json(200, {"ok": True, "model": MODEL})
        self._json(404, {"error": "not found"})

    def do_POST(self):
        if not self._origin_ok():
            return self._json(403, {"error": "origin not allowed"})
        path = self.path.split("?")[0]
        if path == "/stt":
            return self._stt()
        if path != "/tts":
            return self._json(404, {"error": "not found"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            req = json.loads(self.rfile.read(min(n, 4096)) or b"{}")
            text = re.sub(r"\s+", " ", str(req.get("text", ""))).strip()[:MAX_CHARS]
            voice = str(req.get("voice", ""))
            model = str(req.get("model") or MODEL)
        except (ValueError, TypeError):
            return self._json(400, {"error": "bad request"})
        if not text or not VOICE_RE.match(voice) or model not in MODELS:
            return self._json(400, {"error": "need text, a voice id and a known model"})
        try:
            audio = speak(text, voice, model)
        except urllib.error.HTTPError as e:
            detail = e.read()[:300].decode("utf-8", "replace")
            sys.stderr.write("ElevenLabs %s: %s\n" % (e.code, detail))
            return self._json(502, {"error": "ElevenLabs %s" % e.code})
        except Exception as e:  # network trouble, timeout
            sys.stderr.write("ElevenLabs request failed: %s\n" % e)
            return self._json(502, {"error": "ElevenLabs unreachable"})
        self.send_response(200)
        self._cors()
        self.send_header("Content-Type", "audio/mpeg")
        self.send_header("Content-Length", str(len(audio)))
        self.end_headers()
        self.wfile.write(audio)

    def _stt(self):
        n = int(self.headers.get("Content-Length") or 0)
        ctype = (self.headers.get("Content-Type") or "audio/webm").split(";")[0].strip()
        if n <= 0 or n > MAX_AUDIO or not ctype.startswith("audio/"):
            return self._json(400, {"error": "send recorded audio (up to 4 MB)"})
        audio = self.rfile.read(n)
        try:
            text = transcribe(audio, ctype)
        except urllib.error.HTTPError as e:
            detail = e.read()[:300].decode("utf-8", "replace")
            sys.stderr.write("ElevenLabs STT %s: %s\n" % (e.code, detail))
            return self._json(502, {"error": "ElevenLabs %s" % e.code})
        except Exception as e:  # network trouble, timeout
            sys.stderr.write("ElevenLabs STT failed: %s\n" % e)
            return self._json(502, {"error": "ElevenLabs unreachable"})
        self._json(200, {"text": text})

    def log_message(self, fmt, *args):
        sys.stderr.write("[voice] " + (fmt % args) + "\n")


def main():
    global API_KEY
    ap = argparse.ArgumentParser(description="Hot Entry suspect voice helper")
    ap.add_argument("--port", type=int, default=8090)
    ap.add_argument("--env-file", help="read ELEVENLABS_API_KEY from this .env file")
    a = ap.parse_args()
    API_KEY = load_key(a.env_file)
    if not API_KEY:
        sys.exit("No ElevenLabs key: set ELEVENLABS_API_KEY or pass --env-file")
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    print("Suspect voices on http://127.0.0.1:%d  (Ctrl+C to stop)" % a.port, flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
