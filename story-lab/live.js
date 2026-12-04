'use strict';
const voice={pc:null,stream:null,dc:null,audio:null,ready:false,closing:false,events:[],timer:null,poll:null,rows:{},packets:0};
let forwardQueue=[],forwardSeq=0,forwardBusy=false;
async function forwardEvents(){
 if(forwardBusy||!forwardQueue.length||!scene)return;
 forwardBusy=true;const events=forwardQueue.splice(0,100),seq=++forwardSeq;
 try{await request('/live/events',{id:scene.id,seq,events});}
 catch(e){forwardSeq--;forwardQueue.unshift(...events);if(voice.pc)error('The story connection is delayed. Please pause a moment.');}
 finally{forwardBusy=false;}
}
setInterval(forwardEvents,200);
const voiceButton=document.createElement('button');voiceButton.id='voiceStart';voiceButton.textContent='Start voice';voiceButton.disabled=true;
const endButton=document.createElement('button');endButton.id='voiceEnd';endButton.textContent='End call';endButton.hidden=true;
const playButton=document.createElement('button');playButton.id='voicePlay';playButton.textContent='Play Ray’s voice';playButton.hidden=true;
$('voiceNotice').replaceChildren('Voice experiment · Select Start voice to connect, or start a scene and type. You can speak naturally and interrupt. Calls end after three minutes. ');
$('voiceNotice').append(voiceButton,' ',endButton,' ',playButton);
setInterval(()=>{voiceButton.disabled=busy||!!scene?.state.ending||!!voice.pc;},500);
function appendCaption(kind,text,start,end){
 let row=voice.rows[kind];
 if(!row||(typeof start==='number'&&typeof voice.ends?.[kind]==='number'&&start-voice.ends[kind]>1800)){
  const el=document.createElement('div');el.className='line'+(kind==='user'?' me':'');
  const who=document.createElement('span');who.className='who';who.textContent=kind==='user'?'You':'Ray';
  const p=document.createElement('p');el.append(who,p);$('transcript').append(el);row=p;voice.rows[kind]=row;
 }
 row.textContent+=text;voice.ends??={};voice.ends[kind]=end;voice.lastKind=kind;$('transcript').scrollTop=$('transcript').scrollHeight;
}
function cleanupVoice(){
 forwardQueue=[];clearTimeout(voice.timer);clearInterval(voice.poll);voice.stream?.getTracks().forEach(t=>t.stop());
 voice.pc?.close();if(voice.audio){voice.audio.pause();voice.audio.srcObject=null;}
 voice.pc=voice.stream=voice.dc=voice.audio=null;voice.ready=false;voice.closing=false;
 endButton.hidden=true;playButton.hidden=true;$('voiceNotice').firstChild.textContent='Call ended. Select Start voice to reconnect, or continue by typing. ';lock(false);
}
async function endVoice(){
 if(!voice.pc||voice.closing)return;voice.closing=true;$('status').textContent='Ending call…';
 // Keep the data channel open until the service confirms closure.
 if(voice.ready&&voice.dc?.readyState==='open')voice.dc.send(JSON.stringify({type:'session.close'}));
 else if(scene)request('/live/close',{id:scene.id}).catch(()=>{});
 voice.timer=setTimeout(()=>{cleanupVoice();$('status').textContent='Disconnected · Call finalization could not be confirmed.';},15000);
}
endButton.onclick=endVoice;
playButton.onclick=()=>voice.audio?.play().then(()=>playButton.hidden=true).catch(()=>error('Your browser is blocking audio. Check the tab’s sound setting.'));
voiceButton.onclick=async()=>{
 if(voice.pc)return;error('');lock(true);voice.events=[];forwardQueue=[];forwardSeq=0;voice.rows={};voice.lastKind=null;
 try{
  const stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true}});
  if(!scene){scene=await request('/scene',{});render();}
  voice.stream=stream;const pc=new RTCPeerConnection();voice.pc=pc;
  const audio=new Audio();audio.autoplay=true;voice.audio=audio;
  pc.ontrack=e=>{audio.srcObject=e.streams[0];audio.play().catch(()=>playButton.hidden=false);};
  stream.getTracks().forEach(t=>pc.addTrack(t,stream));
  const dc=pc.createDataChannel('oai-events');voice.dc=dc;
  dc.onmessage=e=>{
   let event;try{event=JSON.parse(e.data);}catch{return;}
   if(!event.type?.includes('audio.'))voice.events.push(event);
   if(event.type==='session.input_transcript.delta'||event.type==='session.delegation.created')forwardQueue.push(event);
   if(event.type==='session.started'){
    voice.ready=true;endButton.hidden=false;$('status').textContent='Live · Speak naturally';$('voiceNotice').firstChild.textContent='Live voice connected · You can interrupt Ray. End the call when finished. ';
    clearTimeout(voice.timer);voice.timer=setTimeout(endVoice,170000);
   }else if(event.type==='session.input_transcript.delta')appendCaption('user',event.delta||'',event.start_ms,event.end_ms);
   else if(event.type==='session.output_transcript.delta')appendCaption('assistant',event.delta||'',event.start_ms,event.end_ms);
   else if(event.type==='error'&&!voice.closing&&voice.pc)error(event.error?.message||'Voice connection error.');
   else if(event.type==='session.closed'){
    error('');cleanupVoice();$('status').textContent='Call ended · Usage finalized';request('/state',{id:scene.id}).then(r=>{scene.state=r.state;render();$('status').textContent='Call ended · Usage finalized';}).catch(()=>{});
   }
  };
  dc.onclose=()=>{if(voice.pc&&!voice.closing){cleanupVoice();$('status').textContent='Voice connection lost · Final usage unconfirmed';}};
  pc.onconnectionstatechange=()=>{if(pc.connectionState==='failed'){error('Audio connection failed. Please end the call and retry.');endVoice();}};
  await pc.setLocalDescription(await pc.createOffer());
  if(pc.iceGatheringState!=='complete')await new Promise((resolve,reject)=>{
   const timer=setTimeout(()=>reject(Error('Microphone connection timed out.')),10000);
   pc.addEventListener('icegatheringstatechange',()=>{if(pc.iceGatheringState==='complete'){clearTimeout(timer);resolve();}});
  });
  $('status').textContent='Connecting live voice…';
  const result=await request('/live/session',{id:scene.id,sdp:pc.localDescription.sdp});
  await pc.setRemoteDescription({type:'answer',sdp:result.transport.sdp});
  voice.timer=setTimeout(()=>{error('Voice did not become ready.');endVoice();},20000);
  voice.poll=setInterval(async()=>{
   try{const r=await request('/state',{id:scene.id});scene.state=r.state;
    $('world').textContent=r.state.ending?'Everyone is out. Ray surrendered.':r.state.hostages.length+' hostages inside'+(r.state.released.length?' · '+r.state.released.join(', ')+' released':'');
    $('record').textContent=JSON.stringify({state:r.state,voice:r.voice},null,2);
    if(r.voice.status==='failed'){error('Voice connection failed.');endVoice();}
    if(r.state.ending&&!voice.closing)setTimeout(endVoice,6000);
   }catch(e){error(e.message);}
  },2000);
 }catch(e){if(voice.pc)request('/live/close',{id:scene.id}).catch(()=>{});cleanupVoice();error(e.name==='NotAllowedError'?'Allow microphone access in your browser, then try Start voice again.':e.message);$('status').textContent='Voice not connected';}
};
window.hotEntryLiveReport=()=>({ready:voice.ready,events:voice.events,state:scene?.state});
window.addEventListener('pagehide',()=>{if(voice.ready&&voice.dc?.readyState==='open')voice.dc.send(JSON.stringify({type:'session.close'}));voice.stream?.getTracks().forEach(t=>t.stop());});
