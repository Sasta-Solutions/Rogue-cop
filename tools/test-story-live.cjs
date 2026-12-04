const {chromium}=require('playwright'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{execFileSync}=require('node:child_process');
const DIR='E:\\00-ACTIVE\\hot-entry-voice-tests',origin='https://preview.sasta.ai';
function quote(s){return "'"+s.replaceAll("'","'\\''")+"'";}
const cmd="python3 -c "+quote("from pathlib import Path; rows=Path('/etc/hot-entry/keys.env').read_text().splitlines(); print(next(x.split('=',1)[1].strip().strip(chr(34)).strip(chr(39)) for x in rows if x.startswith('HOT_ENTRY_ACCESS=')))");
const token=execFileSync('ssh',['-o','BatchMode=yes','root@69.62.70.205',cmd],{encoding:'utf8'}).trim();
const report={physicalMicrophoneTested:false,checks:[],events:[],errors:[]};let browser,page;
function check(name,value){assert(value,name);report.checks.push(name);console.log('PASS '+name);}
(async()=>{
 browser=await chromium.launch({headless:true,args:['--use-fake-ui-for-media-stream','--use-fake-device-for-media-stream','--use-file-for-fake-audio-capture='+path.join(DIR,'live-question.wav')]});
 const context=await browser.newContext({permissions:['microphone'],viewport:{width:1365,height:900}});
 await context.addCookies([{name:'he_access',value:token,domain:'preview.sasta.ai',path:'/',secure:true,httpOnly:true,sameSite:'Lax'}]);
 page=await context.newPage();page.on('pageerror',e=>report.errors.push(e.message));
 page.on('response',async r=>{if(r.url().includes('/live/session')){report.sessionStatus=r.status();if(!r.ok())console.log('Start error',await r.text());}});
 await page.goto(origin+'/hot-entry/story-lab/',{waitUntil:'networkidle'});await page.locator('#start').click();
 await page.waitForFunction(()=>!document.getElementById('line').disabled);
 await page.locator('#line').fill("I cannot promise a helicopter. I am asking what kind you need.");await page.locator('#send').click();
 await page.waitForFunction(()=>!document.getElementById('line').disabled,null,{timeout:45000});
 const state=await page.evaluate(()=>JSON.parse(window.render_game_to_text()).state);
 check('negation does not become an escape promise',!state.commitments.some(c=>/provide|deliver|guarantee/i.test(c.meaning)&&/helicopter/i.test(c.meaning)));
 check('capacity question receives specific answer',(/three|3|two|2/i.test(state.history.at(-1).content)||(/Danny/i.test(state.history.at(-1).content)&&/Leon/i.test(state.history.at(-1).content)))&&/bags|cash/i.test(state.history.at(-1).content));
 console.log('Ray: '+state.history.at(-1).content);
 await page.locator('#voiceStart').click();
 await page.waitForFunction(()=>window.hotEntryLiveReport().ready,null,{timeout:45000});
 check('real browser WebRTC starts GPT-Live',true);
 await page.waitForFunction(()=>voice.audio?.srcObject);
 await page.evaluate(()=>{window.__audioChunks=[];window.__audioRecorder=new MediaRecorder(voice.audio.srcObject);__audioRecorder.ondataavailable=e=>{if(e.data.size)__audioChunks.push(e.data);};__audioRecorder.start(100);});
 const timer=setInterval(async()=>{try{const r=await page.evaluate(()=>({live:window.hotEntryLiveReport(),record:document.getElementById("record").textContent,error:document.getElementById("error").textContent}));fs.writeFileSync(path.join(DIR,"story-current.json"),JSON.stringify(r,null,2));}catch{}},3000);timer.unref();
 await page.waitForFunction(()=>window.hotEntryLiveReport().events.some(e=>e.type==='session.input_transcript.delta'),null,{timeout:55000});
 await page.waitForFunction(()=>window.hotEntryLiveReport().state.turn>=2,null,{timeout:55000});
 await page.waitForFunction(()=>{const t=window.hotEntryLiveReport().events.filter(e=>e.type==='session.output_transcript.delta').map(e=>e.delta).join('');return /five|5/i.test(t)&&/bag|duffel/i.test(t)&&/three|3/i.test(t);},null,{timeout:30000});
 await page.waitForTimeout(3500);
 const live=await page.evaluate(async()=>{
  const stats=await voice.pc.getStats(),audio=[];stats.forEach(s=>{if(s.type==='inbound-rtp'&&s.kind==='audio')audio.push({bytes:s.bytesReceived,packets:s.packetsReceived,audioLevel:s.audioLevel,totalAudioEnergy:s.totalAudioEnergy});});
  return {report:window.hotEntryLiveReport(),audio,playing:voice.audio&&!voice.audio.paused,currentTime:voice.audio?.currentTime};
 });
 report.live=live;check('spoken fixture reaches live transcription',live.report.events.some(e=>e.type==='session.input_transcript.delta'&&e.delta.trim()));
 check('live speech reaches server story director',live.report.state.turn>=2);
 check('generated audio arrives and browser plays it',live.audio.some(x=>x.bytes>1000&&x.totalAudioEnergy>0)&&live.playing&&live.currentTime>0);
 await page.screenshot({path:path.join(DIR,'story-live-desktop.png'),fullPage:true});
 await page.locator('#voiceEnd').click();await page.waitForFunction(()=>window.hotEntryLiveReport().events.some(e=>e.type==='session.closed'),null,{timeout:20000});
 check('ending the call receives confirmed finalization',true);
 const transcription=await page.evaluate(async()=>{
  if(__audioRecorder.state!=='inactive')await new Promise(resolve=>{__audioRecorder.onstop=resolve;__audioRecorder.stop();});
  const blob=new Blob(__audioChunks,{type:__audioRecorder.mimeType});
  const r=await fetch('/hot-entry-api/stt',{method:'POST',headers:{'Content-Type':blob.type},body:blob});if(!r.ok)throw Error('Audio verification failed '+r.status);return r.json();
 });
 report.audioTranscript=transcription.text;
 check('independent transcription confirms spoken helicopter details',/five|5/i.test(transcription.text)&&/bag|duffel/i.test(transcription.text));
 console.log('Audio verified: '+transcription.text);
 await page.setViewportSize({width:390,height:844});await page.screenshot({path:path.join(DIR,'story-live-mobile.png'),fullPage:true});
 check('no browser script errors',report.errors.length===0);
})().catch(e=>{report.failure=e.stack;console.error(e);process.exitCode=1;}).finally(async()=>{if(page){try{report.snapshot=await page.evaluate(()=>({report:window.hotEntryLiveReport(),record:document.getElementById('record').textContent,error:document.getElementById('error').textContent}));await page.locator('#voiceEnd').click({timeout:1000});await page.waitForTimeout(1000);}catch{}}fs.writeFileSync(path.join(DIR,'story-live-results.json'),JSON.stringify(report,null,2));await browser?.close();});
