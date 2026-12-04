"""Private story lab. Reuses existing authentication, voice services and daily limits."""
import argparse, importlib.util, json, os, sys
from pathlib import Path
from http.server import ThreadingHTTPServer

def load(name, filename):
 spec=importlib.util.spec_from_file_location(name,Path(__file__).with_name(filename))
 module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
host=load("hosted","hosted-server.py")
director=load("director","story-director.py")
STORE=None
LIVE=None
ORIGIN="https://preview.sasta.ai"

class Handler(host.Handler):
 def do_GET(self):
  if self.path=="/capabilities":
   if not self._allowed(): return self._json(403,{"error":"Open your private game link first."})
   return self._json(200,{"text":True,"live":LIVE is not None,
    "voiceStatus":"OpenAI Live connection has not been verified yet."})
  return super().do_GET()
 def do_POST(self):
  if not self._allowed(): return self._json(403,{"error":"Open your private game link first."})
  if self.headers.get("Origin")!=ORIGIN:
   return self._json(403,{"error":"Unexpected request origin."})
  path=self.path.split("?")[0]
  if path not in ("/scene","/turn","/state","/live/session","/live/close","/live/events"): return super().do_POST()
  try:
   raw=self._body(32768)
   if raw is None: raise ValueError("Invalid request.")
   req=json.loads(raw)
   if not isinstance(req,dict): raise ValueError("Invalid request.")
   if path=="/state":
    state=STORE.get(req.get("id"))
    return self._json(200,{"state":director.public(state),"voice":LIVE.status(req.get("id")) if LIVE else {"status":"unavailable"}})
   if path=="/live/session":
    if not LIVE: return self._json(503,{"error":"OpenAI voice is not connected."})
    return self._json(201,LIVE.start(req.get("id"),req.get("sdp")))
   if path=="/live/events":
    if not LIVE: raise ValueError("Voice unavailable.")
    LIVE.ingest(req.get("id"),req.get("seq"),req.get("events"))
    return self._json(200,{"ok":True})
   if path=="/live/close":
    if LIVE: LIVE.close(req.get("id"))
    return self._json(200,{"ok":True})
   if path=="/scene":
    sid,state=STORE.create()
    return self._json(201,{"id":sid,"title":director.SCENE["title"],"brief":director.SCENE["brief"],"state":director.public(state)})
   sid,text,rid=req.get("id"),req.get("text"),req.get("requestId")
   if not isinstance(sid,str) or len(sid)!=43: raise ValueError("Invalid scene.")
   if not isinstance(text,str) or not 1<=len(text.strip())<=4000: raise ValueError("Use 1-4000 characters.")
   def run(state,line):
    if not host.spend("chat_calls",1): raise RuntimeError("Daily conversation limit reached.")
    return director.direct(host.CLIENT,host.MODEL,state,line)
   state=STORE.turn(sid,rid,text,run)
   return self._json(200,{"state":director.public(state)})
  except (ValueError,TypeError,KeyError) as e:
   return self._json(400,{"error":str(e)[:160]})
  except Exception as e:
   sys.stderr.write("Story director unavailable: "+type(e).__name__+"\n")
   return self._json(503,{"error":"The story director could not answer. Your scene was not advanced. Retry your line."})

def main():
 global STORE,LIVE
 ap=argparse.ArgumentParser();ap.add_argument("--port",type=int,default=8096)
 ap.add_argument("--env-file",required=True);ap.add_argument("--data",required=True)
 args=ap.parse_args();env={**os.environ,**host.read_env(args.env_file)}
 host.ACCESS=env["HOT_ENTRY_ACCESS"];host.voice.API_KEY=env["ELEVENLABS_API_KEY"]
 host.CLIENT=host.anthropic.Anthropic(api_key=env["ANTHROPIC_API_KEY"],max_retries=1,timeout=25)
 root=Path(args.data);root.mkdir(parents=True,exist_ok=True)
 host.STATE_FILE=str(root/"usage.json")
 if Path(host.STATE_FILE).exists(): host._used.update(json.loads(Path(host.STATE_FILE).read_text()))
 host.LIMITS.update(chat_calls=100,tts_chars=15000,stt_bytes=10*1024*1024)
 STORE=director.Store(str(root/"stories.sqlite"))
 if env.get("OPENAI_API_KEY"):
  from openai import OpenAI
  host.CLIENT=OpenAI(api_key=env["OPENAI_API_KEY"],max_retries=0,timeout=30)
  host.MODEL=env.get("HOT_ENTRY_STORY_MODEL","gpt-5.6-terra")
  live_module=load("story_live","story-live.py")
  LIVE=live_module.Live(env["OPENAI_API_KEY"],STORE,director,host,root/"live-usage.json")
 ThreadingHTTPServer(("127.0.0.1",args.port),Handler).serve_forever()
if __name__=="__main__": main()
