// Synthetic officer speech; never contains a player's microphone recording.
const fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
module.exports=function(){
 const dir=process.env.HOT_ENTRY_TEST_DIR||path.join(__dirname,'..','output','voice-tests');
 fs.mkdirSync(dir,{recursive:true});
 for(const name of ['question.mp3','followup.mp3'])fs.copyFileSync(path.join(__dirname,'fixtures',name),path.join(dir,name));
 const wav=path.join(dir,'question.wav');
 if(!fs.existsSync(wav))execFileSync('ffmpeg',['-y','-v','error','-i',path.join(dir,'question.mp3'),'-ar','48000','-ac','1','-c:a','pcm_s16le',wav]);
 return dir;
};
