const {chromium}=require('playwright');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const DIR=require('./voice-test-fixtures.cjs')(),base=process.env.HOT_ENTRY_TEST_URL||'http://127.0.0.1:8891';
const longLine='I am listening carefully and I want everyone to walk out safely. '.repeat(3)+'What kind of helicopter do you want?';
const reply='A civilian helicopter with room for me, two others, and five bags of cash.';
const passed=[],screens=[],audio=fs.readFileSync(path.join(DIR,'followup.mp3'));
let browser;
async function scenario(name,run,opts={}){
 const context=await browser.newContext({permissions:['microphone'],viewport:{width:1280,height:900}});
 const stats={chat:[],stt:[],tts:[],errors:[],sttDelay:opts.sttDelay||0};
 await context.addInitScript(()=>{
  window.__audioEvents=[];
  const NativeAudio=window.Audio;
  window.Audio=function(...args){const a=new NativeAudio(...args);
   for(const event of ['play','pause','ended','error'])a.addEventListener(event,()=>window.__audioEvents.push({event,src:a.src,at:performance.now()}));
   const play=a.play.bind(a);a.play=()=>window.__blockPlay&&a.src.startsWith('blob:')?Promise.reject(new Error('Blocked for test')):play();
   return a;};window.Audio.prototype=NativeAudio.prototype;
 });
 const page=await context.newPage();page.on('pageerror',e=>stats.errors.push(e.message));
 await context.route('**/*',async route=>{
  const u=new URL(route.request().url()),p=u.pathname;
  if(p.endsWith('/health'))return route.fulfill({json:{ok:true}});
  if(p.endsWith('/v1/chat/completions')){stats.chat.push(route.request().postDataJSON());return route.fulfill({json:{model:'regression-fixture',choices:[{message:{tool_calls:[{function:{arguments:JSON.stringify({say:reply,action:'keep_talking',mood:'same'})}}]}}]}});}
  if(p.endsWith('/stt')){stats.stt.push(route.request().postDataBuffer().length);if(stats.sttDelay)await new Promise(r=>setTimeout(r,stats.sttDelay));return route.fulfill({json:{text:longLine}});}
  if(p.endsWith('/tts')){stats.tts.push(route.request().postDataJSON());return route.fulfill({contentType:'audio/mpeg',body:audio});}
  return route.continue();
 });
 try{
  await page.goto(base,{waitUntil:'networkidle'});
  await page.evaluate(()=>{window.__oldRandom=Math.random;Math.random=()=>.99;});
  await page.locator('#negBtn').click();await page.evaluate(()=>Math.random=window.__oldRandom);
  await page.locator('#ngCall').click();await page.locator('#ngAnswer').click();
  await page.waitForTimeout(950);
  await run(page,stats);
  assert.deepEqual(stats.errors,[],'browser errors');
  const file=path.join(DIR,'regression-'+passed.length+'.png');await page.screenshot({path:file,fullPage:true});screens.push(file);
  passed.push(name);console.log('PASS '+name);
 }finally{await context.close();}
}
async function hold(page,ms=500){
 const b=await page.locator('#ngMic').boundingBox();await page.mouse.move(b.x+b.width/2,b.y+b.height/2);await page.mouse.down();
 await page.waitForFunction(()=>JSON.parse(window.render_game_to_text()).negotiator.microphone==='listen');
 await page.waitForTimeout(ms);await page.mouse.up();
}
(async()=>{
 browser=await chromium.launch({headless:true,args:['--use-fake-ui-for-media-stream','--use-fake-device-for-media-stream','--use-file-for-fake-audio-capture='+path.join(DIR,'question.wav'),'--use-gl=angle','--use-angle=swiftshader']});
 await scenario('recorded speech stays intact and reaches AI exactly once',async(page,stats)=>{
  await hold(page);
  await page.waitForFunction(()=>window.hotEntryVoiceReport().turns.some(t=>t.heard&&t.voice==='elevenlabs'),null,{timeout:15000});
  const t=await page.evaluate(()=>window.hotEntryVoiceReport().turns.find(t=>t.heard));
  assert.equal(t.heard,longLine);assert.equal(t.sent,longLine);assert.equal(t.replySource,'ai');
  assert.equal(stats.chat.length,1);assert(stats.chat[0].messages.at(-1).content.endsWith(longLine));assert(stats.stt[0]>0);
  assert.equal(t.spoken,reply);assert.equal(t.voice,'elevenlabs');
  fs.writeFileSync(path.join(DIR,'regression-voice-report.json'),JSON.stringify(t,null,2));
 });
 await scenario('input controls stay locked during transcription',async(page,stats)=>{
  await hold(page);
  await page.waitForFunction(()=>JSON.parse(window.render_game_to_text()).negotiator.microphone==='stt');
  assert(await page.locator('#ngIn').isDisabled());assert(await page.locator('#ngSend').isDisabled());
  assert(await page.locator('#ngMic').isDisabled());assert(await page.locator('#ngPicks button').first().isDisabled());
  await page.waitForFunction(()=>window.hotEntryVoiceReport().turns.some(t=>t.reply));
  assert.equal(stats.chat.length,1);
 },{sttDelay:1200});
 await scenario('interrupting dispatch lead-in prevents later speech',async(page,stats)=>{
  for(let turn=0;turn<2;turn++){
   await page.locator('#ngIn').fill(turn?'What happens next?':'What kind of helicopter?');await page.locator('#ngSend').click();
   await page.waitForFunction(n=>window.hotEntryVoiceReport().turns.filter(t=>t.events.some(e=>e.stage==='playback-ended')).length>=n,turn+1);
  }
  await page.waitForFunction(()=>window.__audioEvents.some(x=>x.event==='play'&&x.src.includes('/radio.mp3')));
  const before=stats.tts.filter(x=>x.voice==='EXAVITQu4vr4xnSDxMaL').length;
  const b=await page.locator('#ngMic').boundingBox();await page.mouse.move(b.x+20,b.y+20);await page.mouse.down();
  await page.waitForTimeout(800);
  assert.equal(stats.tts.filter(x=>x.voice==='EXAVITQu4vr4xnSDxMaL').length,before);
  await page.locator('#ngMic').dispatchEvent('pointercancel');await page.mouse.up();
  assert.equal(JSON.parse(await page.evaluate(()=>window.render_game_to_text())).negotiator.microphone,'idle');
 });
 await scenario('blocked audio has a visible retry instead of silent success',async(page)=>{
  await page.evaluate(()=>{window.__blockPlay=true;window.speechSynthesis.speak=u=>queueMicrotask(()=>u.onerror&&u.onerror(new Event('error')));});
  await page.locator('#ngIn').fill('What kind of helicopter?');await page.locator('#ngSend').click();
  await page.waitForSelector('#ngVoiceRetry:not([hidden])');
  assert((await page.locator('#ngStatus').textContent()).includes('Tap Play reply'));
  await page.evaluate(()=>window.__blockPlay=false);await page.locator('#ngVoiceRetry').click();
  await page.waitForFunction(()=>window.hotEntryVoiceReport().turns.some(t=>t.events.some(e=>e.stage==='playback-started')));
 });
 fs.writeFileSync(path.join(DIR,'browser-regression-results.json'),JSON.stringify({passed,screens},null,2));
 console.log(JSON.stringify({passed:passed.length,screens}));
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(async()=>{if(browser)await browser.close();});
