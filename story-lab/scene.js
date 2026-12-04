'use strict';
const $=id=>document.getElementById(id), API='/hot-entry-story-api';
let scene=null,busy=false,pending=null;
async function request(path,data){
 const r=await fetch(API+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data),signal:AbortSignal.timeout(45000)});
 const result=await r.json();if(!r.ok)throw Error(result.error||'The call could not connect.');return result;
}
function lock(on){busy=on;$('start').disabled=on;$('line').disabled=on||!scene||!!scene.state.ending;$('send').disabled=$('line').disabled;}
function error(message){$('error').textContent=message;$('error').hidden=!message;}
function render(){
 const s=scene.state;$('transcript').replaceChildren();
 for(const h of s.history){const row=document.createElement('div');row.className='line'+(h.role==='user'?' me':'');
 const who=document.createElement('span');who.className='who';who.textContent=h.role==='user'?'You':'Ray';
 const p=document.createElement('p');p.textContent=h.content;row.append(who,p);$('transcript').append(row);}
 $('transcript').scrollTop=$('transcript').scrollHeight;
 $('world').textContent=s.ending?'Everyone is out. Ray surrendered.':s.hostages.length+' hostages inside'+(s.released.length?' · '+s.released.join(', ')+' released':'');
 $('status').textContent=s.ending?'Scene complete · Everyone survived':'Connected · Turn '+s.turn;
 $('record').textContent=JSON.stringify({hostages:s.hostages,released:s.released,commitments:s.commitments,ending:s.ending,decisions:s.decisions},null,2);
 $('start').textContent='New scene';$('download').disabled=false;
}
$('start').onclick=async()=>{
 if(scene&&!confirm('Start over? You can save this conversation first.'))return;
 error('');lock(true);$('status').textContent='Connecting…';
 try{scene=await request('/scene',{});pending=null;render();}
 catch(e){error(e.message);$('status').textContent='Not connected';}
 finally{lock(false);if(scene)$('line').focus();}
};
$('form').onsubmit=async e=>{
 e.preventDefault();if(busy||!scene||scene.state.ending)return;
 const text=$('line').value.trim();if(!text)return;
 if(!pending||pending.text!==text)pending={id:scene.id,text,requestId:crypto.randomUUID()};
 lock(true);error('');$('status').textContent='Ray is considering your words…';
 try{const result=await request('/turn',pending);scene.state=result.state;pending=null;$('line').value='';render();}
 catch(e){error(e.message);$('status').textContent='Your line is saved below. Try again.';}
 finally{lock(false);if(!scene.state.ending)$('line').focus();}
};
$('line').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();$('form').requestSubmit();}};
$('download').onclick=()=>{
 if(!scene)return;const url=URL.createObjectURL(new Blob([JSON.stringify({version:'story-lab-1',...scene},null,2)],{type:'application/json'}));
 const a=document.createElement('a');a.href=url;a.download='hot-entry-story.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
};
window.render_game_to_text=()=>JSON.stringify({mode:'story-lab',voice:'not-connected',busy,state:scene?.state||null});
window.advanceTime=()=>{};
