"""Local voice helper for Hot Entry's "talk suspects down" feature.

Gives each suspect a real voice through ElevenLabs. The game sends the
suspect's line to this helper, and the helper asks ElevenLabs for the audio.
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
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODEL = "eleven_flash_v2_5"  # ElevenLabs' fastest model, made for real-time speech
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


def speak(text, voice):
    url = (
        "https://api.elevenlabs.io/v1/text-to-speech/"
        + voice
        + "?output_format=mp3_44100_64"
    )
    body = json.dumps(
        {
            "text": text,
            "model_id": MODEL,
            "voice_settings": {"stability": 0.4, "similarity_boost": 0.8},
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
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()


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
        if self.path.split("?")[0] != "/tts":
            return self._json(404, {"error": "not found"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            req = json.loads(self.rfile.read(min(n, 4096)) or b"{}")
            text = re.sub(r"\s+", " ", str(req.get("text", ""))).strip()[:MAX_CHARS]
            voice = str(req.get("voice", ""))
        except (ValueError, TypeError):
            return self._json(400, {"error": "bad request"})
        if not text or not VOICE_RE.match(voice):
            return self._json(400, {"error": "need text and a voice id"})
        try:
            audio = speak(text, voice)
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
