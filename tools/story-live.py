"""GPT-Live browser audio with server-owned story delegation and bounded sessions."""
import json, threading, time, datetime
from openai import OpenAI

class Live:
 def __init__(self,key,store,director,host,usage_path):
  self.client=OpenAI(api_key=key,max_retries=0,timeout=25)
  self.store,self.director,self.host=store,director,host
  self.lock=threading.Lock();self.active=None;self.records={};self.usage_path=usage_path
 def start(self,sid,sdp):
  if not isinstance(sdp,str) or not 1<len(sdp)<64000: raise ValueError("Invalid audio connection.")
  state=self.store.get(sid)
  if state["ending"]: raise ValueError("Start a new scene first.")
  with self.lock:
   if self.active: raise ValueError("A voice call is already running. End that call first.")
   day=datetime.date.today().isoformat()
   try: usage=json.loads(self.usage_path.read_text())
   except (OSError,ValueError): usage={"day":day,"starts":0}
   if usage["day"]!=day: usage={"day":day,"starts":0}
   if usage["starts"]>=24: raise ValueError("Today's voice test limit has been reached.")
   usage["starts"]+=1;self.usage_path.write_text(json.dumps(usage))
   self.active=sid
  try:
   instructions="""You are Ray Mercer in a fictional hostage-negotiation film. The caller plays the police officer.
Speak as a tired, guarded American man, not as an assistant or narrator. Listen while speaking.
You can briefly react naturally, but delegate each substantive officer question or request to the
story director before answering. The director knows the scene, remembered promises and world state.
Use its returned character line naturally. Do not invent hostage releases, surrender, authorization
or police actions. Never announce backend work or discuss tools. If interrupted, listen and adapt.
Start with your demand for a helicopter, three people and five bags. Keep sentences conversational.
Facts: """+json.dumps(self.director.SCENE["character"]["facts"])
   result=self.client.live.create(session={"model":"gpt-live-1.1","instructions":instructions,
    "input":[{"type":"message","role":m["role"],"content":[{"type":"input_text" if m["role"]=="user" else "output_text","text":m["content"]}]} for m in state["history"][-12:]],
    "audio":{"output":{"voice":"meridian"}},"delegation":{"type":"client"}},
    transport={"type":"webrtc","sdp":sdp})
   record={"sid":sid,"live":result.session.id,"connection":None,"status":"connecting",
    "input":"","revision":0,"lastInput":0,"seq":0,"seen":set(),"delegations":set(),"events":[],"closed":False}
   with self.lock: self.records[sid]=record
   threading.Thread(target=self.watch,args=(record,),daemon=True).start()
   threading.Timer(180,self.close,args=(sid,)).start()
   return result.model_dump()
  except Exception:
   with self.lock: self.active=None
   raise
 def note(self,r,event):
  r["events"].append(event)
  if len(r["events"])>300: r["events"]=r["events"][-300:]
 def watch(self,r):
  try:
   with self.client.live.sideband.connect(session_id=r["live"],max_retries=0) as connection:
    r["connection"]=connection;r["status"]="connected"
    for event in connection:
     e=event.model_dump(mode="json");kind=e["type"]
     if "audio" not in kind and "transcript" not in kind: self.note(r,{"type":kind})
     eid=e.get("event_id")
     if eid and eid in r["seen"]: continue
     if eid: r["seen"].add(eid)
     if kind=="session.closed":
      r["closed"]=True;r["status"]="closed";self.note(r,{"type":kind,"usage":e.get("usage"),"reason":e.get("reason")});break
     elif kind=="error":
      self.note(r,{"type":kind,"message":e.get("error",{}).get("message","Voice error")})
  except Exception as e:
   r["status"]="failed";self.note(r,{"type":"error","message":"Voice connection ended before finalization."})
  finally:
   if not r["closed"]:
    try: self.client.live.sessions.hangup(r["live"])
    except Exception: pass
   with self.lock:
    if self.active==r["sid"]: self.active=None
 def work(self,r,did):
  deadline=time.time()+20
  while time.time()<deadline and time.time()-r["lastInput"]<1.0: time.sleep(.15)
  with self.lock: text=r["input"].strip();revision=r["revision"]
  if not text or r["closed"]: return
  try:
   def run(state,line):
    if not self.host.spend("chat_calls",1): raise RuntimeError("Daily limit")
    new=self.director.direct(self.host.CLIENT,self.host.MODEL,state,line)
    if r["closed"] or r["revision"]!=revision: raise RuntimeError("Superseded utterance")
    return new
   state=self.store.turn(r["sid"],did,text,run)
   with self.lock:
    if r["revision"]!=revision or r["closed"]: return
    r["input"]="";self.note(r,{"type":"story.committed","turn":state["turn"]})
   line=state["history"][-1]["content"]
   r["connection"].send({"type":"session.commentary.append","delegation_id":did,
    "content":"Play Ray's next line naturally: "+line})
   r["connection"].send({"type":"session.thinking.append","delegation_id":did,
    "content":"Verified scene state: "+json.dumps({k:state[k] for k in ("hostages","released","commitments","ending")})})
  except Exception as exc:
   if str(exc)=="Superseded utterance" and not r["closed"]:
    threading.Thread(target=self.work,args=(r,did),daemon=True).start();return
   self.note(r,{"type":"director.error","message":type(exc).__name__+": "+str(exc)[:180]})
   if not r["closed"] and r["revision"]==revision:
    try: r["connection"].send({"type":"session.commentary.append","delegation_id":did,
     "content":"Stay in character. The phone connection crackled. Ask the officer to repeat; no story action has occurred."})
    except Exception: pass
 def ingest(self,sid,seq,events):
  r=self.records.get(sid)
  if not r or r["closed"]: raise ValueError("No active voice scene.")
  if not isinstance(seq,int) or not isinstance(events,list) or len(events)>100: raise ValueError("Invalid voice events.")
  with self.lock:
   if seq<=r["seq"]: return
   if seq!=r["seq"]+1: raise ValueError("Voice event batch out of order.")
   for e in events:
    kind=e.get("type")
    if kind=="session.input_transcript.delta":
     delta=e.get("delta")
     if not isinstance(delta,str) or len(delta)>1000: raise ValueError("Invalid transcript fragment.")
     r["input"]+=delta;r["revision"]+=1;r["lastInput"]=time.time()
     if len(r["input"])>4000: raise ValueError("Voice utterance too long.")
     self.note(r,{"type":kind,"delta":delta})
    elif kind=="session.delegation.created":
     did=e.get("delegation",{}).get("id")
     if not isinstance(did,str) or not 1<len(did)<150: raise ValueError("Invalid delegation.")
     if did not in r["delegations"]:
      r["delegations"].add(did)
      threading.Thread(target=self.work,args=(r,did),daemon=True).start()
   r["seq"]=seq
 def close(self,sid):
  r=self.records.get(sid)
  if r and not r["closed"] and not r["connection"]:
   try: self.client.live.sessions.hangup(r["live"]);r["closed"]=True;r["status"]="closed"
   except Exception: r["status"]="failed"
  if r and not r["closed"] and r["connection"]:
   try: r["status"]="closing";r["connection"].send({"type":"session.close"})
   except Exception: r["status"]="failed"
 def status(self,sid):
  r=self.records.get(sid)
  return {"status":r["status"],"events":r["events"]} if r else {"status":"idle","events":[]}
