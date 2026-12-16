const fs=require('fs'),vm=require('vm'),assert=require('assert');
const html=fs.readFileSync(require('path').join(__dirname,'../player.html'),'utf8');
const c=vm.createContext({});
vm.runInContext(html.slice(html.indexOf('/* AUDIO-TEMPO-CORE */'),html.indexOf('/* AUDIO-TEMPO-END */')),c);
for(const bpm of [52.5,72,100,126,192]){
  const times=Array.from({length:320},(_,i)=>.74+i*30/bpm);
  const r=c.audioTempo(times,null,160*60/bpm+3,160);
  assert(Math.abs(r.bpm-bpm)<.01);assert(r.score>.16);
}
assert.throws(()=>c.audioTempo([],[],120,160));
console.log('PASS tempo search, subdivisions, silence');
let applied=0,confirmed=false,notice='';
Object.assign(c,{readForm:()=>true,SPEC:{dur:83,onsets:Array.from({length:160},(_,i)=>i*.5)},
  METER:[{ranges:[]}],FORM:[{}],meterCovered:()=>true,meterAt:()=>[4,4],
  expandForm:()=>Array.from({length:40},(_,i)=>({m:i+1})),TEMPO:[{bpm:80}],
  drawSig:()=>applied++,save:()=>{},confirm:()=>confirmed,msg:s=>notice=s});
vm.runInContext(html.slice(html.indexOf('function suggestAudioTempo('),html.indexOf("$('gAudioTempo').onclick")),c);
c.suggestAudioTempo();assert.equal(c.TEMPO[0].bpm,80);
confirmed=true;c.suggestAudioTempo();assert.equal(c.TEMPO[0].bpm,120);assert.equal(applied,1);
c.TEMPO.push({bpm:86});c.suggestAudioTempo();assert.equal(applied,1);assert.match(notice,/未改/);
c.SPEC=null;c.suggestAudioTempo();assert.match(notice,/加载音频/);
console.log('PASS cancel, apply, multiple speeds and missing audio');
