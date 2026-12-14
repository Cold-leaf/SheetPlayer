const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
const html=fs.readFileSync(require('path').join(__dirname,'../player.html'),'utf8');
const c=vm.createContext({TEMPO:[{m:1,bpm:120}],METER:[{sig:[4,4],ranges:[]}],FORM:[{from:1,to:6},{from:1,to:7}],M:[{m:1}],E:[{m:1,t:0,src:'tap'},{m:7,t:24.37,src:'tap'}]});
vm.runInContext(html.slice(html.indexOf('function measDurOf('),html.indexOf('function parseSig('))+html.slice(html.indexOf('function expandForm('),html.indexOf('function genTimeline('))+html.slice(html.indexOf('function genTimeline(')).split('\n}')[0]+'\n}',c);
const button={},old=c.TEMPO;let approved=false,saved=0;
Object.assign(c,{E:[],BEATS:{},M:Array.from({length:40},(_,j)=>({m:j+1})),
  SPEC:{dur:83,onsets:Array.from({length:160},(_,i)=>i*.5)},parseForm:()=>[{from:1,to:40}],
  $:()=>button,confirm:()=>approved,snap:()=>{},layout:()=>{},save:()=>saved++,hideModal:()=>{},msg:()=>{}});
vm.runInContext(html.slice(html.indexOf('/* AUDIO-TEMPO-CORE */'),html.indexOf('/* AUDIO-TEMPO-END */'))+html.slice(html.indexOf('function tailShift('),html.indexOf('function openGen(')),c);
assert.equal(c.quickAudioPlan().review,"");
const grid=Array.from({length:40},(_,i)=>2*i),late=grid.map((v,i)=>i>=36?v+.5:v);
assert.equal(c.tailShift(grid,late,120),36);
assert.equal(c.tailShift(grid,late.concat(72,74,76,78),120),-1);
assert.equal(c.tailShift(grid,late.slice(0,-1),120),-1);
const full=c.M;c.M=full.filter(p=>p.m!==3);
assert.match(c.quickAudioPlan().review,/小节 3.*没有谱面位置/);
button.onclick();assert.equal(saved,0);assert.equal(c.E.length,0);
c.M=[];assert.throws(()=>c.quickAudioPlan(),/没有已标记/);c.M=full;
c.SPEC.dur=86;assert.match(c.quickAudioPlan().review,/小节40/);c.SPEC.dur=83;
const shifted={onsets:c.SPEC.onsets.map(t=>t+.125)};
assert.match(c.quickReview(shifted,120,3,c.quickAudioPlan().r.grid),/小节4/);
button.onclick();assert.equal(saved,0);assert.equal(c.E.length,0);assert.equal(c.TEMPO,old);
approved=true;button.onclick();assert.equal(saved,1);assert.equal(c.E.length,40);assert.equal(c.E[39].t,78);
assert.throws(()=>c.quickAudioPlan(),/已有/);c.E=[];c.BEATS={a:{}};assert.throws(()=>c.quickAudioPlan(),/已有/);
console.log('PASS quick generation, cancel, protect existing annotations');
