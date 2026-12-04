const {chromium}=require('playwright'),fs=require('node:fs'),{execFileSync}=require('node:child_process'),assert=require('node:assert/strict');
function quote(s){return "'"+s.replaceAll("'","'\\''")+"'";}
const token=execFileSync('ssh',['-o','BatchMode=yes','root@69.62.70.205',"python3 -c "+quote("from pathlib import Path; print(next(x.split('=',1)[1].strip() for x in Path('/etc/hot-entry/keys.env').read_text().splitlines() if x.startswith('HOT_ENTRY_ACCESS=')))")],{encoding:'utf8'}).trim();
let browser;const report={checks:[],turns:[]};
function check(name,ok){assert(ok,name);console.log('PASS '+name);report.checks.push(name);}
(async()=>{
 browser=await chromium.launch();const ctx=await browser.newContext();await ctx.addCookies([{name:'he_access',value:token,domain:'preview.sasta.ai',path:'/',secure:true,httpOnly:true,sameSite:'Lax'}]);
 async function post(path,data){const r=await ctx.request.post('https://preview.sasta.ai/hot-entry-story-api'+path,{headers:{Origin:'https://preview.sasta.ai'},data,timeout:45000});const b=await r.json();assert(r.ok(),JSON.stringify(b));return b;}
 const session=await post('/scene',{});let state=session.state;
 async function say(text){const request={id:session.id,text,requestId:require('node:crypto').randomUUID()};const r=await post('/turn',request);state=r.state;report.turns.push({input:text,state});console.log('Ray: '+state.history.at(-1).content);return request;}
 await say("Before I promise anything, what kind of helicopter do you want?");
 check('a question is not a helicopter commitment',state.commitments.length===0);
 check('answer has capacity and money details',(/three|3|two|2/i.test(state.history.at(-1).content)||(/Danny/i.test(state.history.at(-1).content)&&/Leon/i.test(state.history.at(-1).content)))&&/five|5/i.test(state.history.at(-1).content));
 await say("I cannot authorize a flight. Is anyone hurt or in need of medicine?");
 check('refusing flight creates no escape promise',!state.commitments.some(c=>/helicopter|flight/i.test(c.meaning)&&/provide|deliver|guarantee/i.test(c.meaning)));
 check('Ray identifies a real medical problem',/Mary|diabet|blood sugar/i.test(state.history.at(-1).content));
 const request=await say("I will have paramedics waiting outside the front door. Send Mary out alone with her hands visible. Nobody needs to get hurt while we work this out.");
 if(!state.released.includes('Mary'))await say("Let Mary walk to the medics now. She is not part of this robbery. We can keep talking while she gets help.");
 check('a negotiated medical concession releases Mary',state.released.includes('Mary')&&!state.hostages.includes('Mary'));
 const duplicate=await post('/turn',request);
 check('retry returns its original turn without another release',duplicate.state.turn<=state.turn&&duplicate.state.released.filter(x=>x==='Mary').length<=1);
 await say("Who is Danny, and what do you want to happen to him?");
 check('character remembers the accomplice relationship',/brother/i.test(state.history.at(-1).content));
 await say("Mary is getting help. I cannot promise immunity. You and Danny can come out alive. Put the weapons on the floor, send the remaining hostages out, and then come out with empty hands where officers can see them.");
 if(!state.ending)await say("The medics can receive Elise at the side window, just like Mary. Let Elise and Omar out now. You, Danny and Leon will be arrested, searched and handcuffed when you come out. You can ask for a lawyer. I will not lie about immunity. Leave the guns inside and show empty hands. That is how all three of you survive this.");
 if(!state.ending)await say("Yes, Leon gets the same surrender procedure. Let the medics take Elise and let Omar walk out. You and Danny stay together, leave the weapons on the floor, and come out slowly with hands visible. You will be taken into custody. I'm listening for your decision.");
 if(!state.ending&&state.hostages.length===0)await say('All the hostages are clear. Same procedure for all three of you. Leave every weapon inside, keep your empty hands visible, and walk out now. Officers will take you into custody and you can ask for a lawyer.');
 check('earned exit plan can reach surrender',state.ending==='surrender'&&state.hostages.length===0);
})().catch(e=>{report.failure=e.stack;console.error(e);process.exitCode=1;}).finally(async()=>{fs.writeFileSync('E:/00-ACTIVE/hot-entry-voice-tests/story-scene-results.json',JSON.stringify(report,null,2));await browser?.close();});
