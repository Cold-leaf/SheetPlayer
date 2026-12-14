// node tests/bench_active.cjs browser-output.json results.csv
const {trackBars,chooseTrack}=require("./bench_audio.cjs");
const fs=require("fs"),vm=require("vm"),assert=require("assert/strict"),ctx=vm.createContext({});
const h=fs.readFileSync("player.html","utf8");
vm.runInContext(h.slice(h.indexOf("/* AUDIO-TEMPO-CORE */"),h.indexOf("/* AUDIO-TEMPO-END */")),ctx);
vm.runInContext(h.slice(h.indexOf("function nextBar("),h.indexOf("function preview(")),ctx);
const {nextBar,meterHint}=ctx;
function interpolate(base,known){
 if(!known.length)return base;
 if(known.length===1)return base.map(t=>t+known[0].t-base[0]);
 let i=1;return base.map((t,j)=>{
  while(j>known[i].k)i++;const a=known[i-1],b=known[i];
  return a.t+(t-base[a.k])*(b.t-a.t)/(base[b.k]-base[a.k]);
 });
}
vm.runInContext(h.slice(h.indexOf("function localDelays("),h.indexOf("function genTimeline(")),ctx);
function protect(base,known,q,t,w){
 const pred=interpolate(base,known);
 const beats=q.slice(1).map((v,j)=>v-q[j]);
 const delays=ctx.localDelays(base,beats,known,{onsets:t,onsetStr:w});
 for(let i=1;i<known.length;i++){
  const a=known[i-1],b=known[i],d=delays.get(a.k);
  if(!d)continue;
  for(let j=a.k+1;j<b.k;j++)pred[j]=a.t+base[j]-base[a.k]+(j>d.at?d.extra:0);
 }
 return pred;
}
function prefixFit(base,known,q,t,w){
 const pred=interpolate(base,known);
 for(let i=1;i<known.length;i++){
  const a=known[i-1],b=known[i],n=b.k-a.k;
  const delta=b.t-a.t-(base[b.k]-base[a.k]);
  if(n<16||Math.abs(delta)>Math.min(6,(b.t-a.t)*.12)||Math.abs(delta)<.18)continue;
  function quality(grid){
   let score=0,k=a.k;
   for(let z=0;z<t.length;z++){
    const u=t[z]-.035;if(u<a.t||u>=b.t)continue;
    while(k+1<b.k&&grid[k+1]<=u)k++;
    const f=(u-grid[k])*(q[k+1]-q[k])/(grid[k+1]-grid[k]);
    const c=Math.cos(2*Math.PI*f);score+=Math.sqrt(w[z])*(.35*c+.65*(2*c*c-1));
   }
   return score;
  }
  let best=quality(pred)+Math.max(2,.12*n),win=null;
  for(const side of [a]){
   const alt=pred.slice();
   for(let j=a.k+1;j<b.k;j++){
    alt[j]=base[j]+side.t-base[side.k];
    alt[j]=Math.max(a.t+.5*(base[j]-base[a.k]),Math.min(b.t-.5*(base[b.k]-base[j]),alt[j]));
   }
   if(alt[b.k-1]>=b.t||alt[a.k+1]<=a.t)continue;
   const score=quality(alt);if(score>best){best=score;win=alt}
  }
  if(win)for(let j=a.k+1;j<b.k;j++)pred[j]=win[j];
 }
 return pred;
}
function adaptive(base,known,q,t,w){
 const linear=interpolate(base,known),prefix=prefixFit(base,known,q,t,w);
 for(let i=1;i<known.length;i++){
  const a=known[i-1],b=known[i];
  if(prefix[a.k+1]===linear[a.k+1])continue;
  // Verify phase support in multiple parts rather than trusting one loud passage.
  const bins=Array.from({length:4},()=>({gain:0,weight:0,count:0}));
  function metric(grid,u,k){
   const f=(u-grid[k])*(q[k+1]-q[k])/(grid[k+1]-grid[k]);
   const c=Math.cos(2*Math.PI*f);return .35*c+.65*(2*c*c-1);
  }
  let l=a.k,p=a.k;
  for(let j=0;j<t.length;j++){
   const u=t[j]-.035;if(u<a.t||u>=b.t)continue;
   while(l+1<b.k&&linear[l+1]<=u)l++;
   while(p+1<b.k&&prefix[p+1]<=u)p++;
   const bin=bins[Math.min(3,Math.floor(4*(u-a.t)/(b.t-a.t)))],weight=Math.sqrt(w[j]);
   bin.gain+=weight*(metric(prefix,u,p)-metric(linear,u,l));bin.weight+=weight;bin.count++;
  }
  const beat=(base[a.k+1]-base[a.k])/(q[a.k+1]-q[a.k]);
  const votes=bins.filter(x=>x.count>=5&&x.gain>.06*x.weight).length;
  const drift=Math.abs(b.t-a.t-base[b.k]+base[a.k]);
  if(votes>=3&&drift<=2*beat)for(let j=a.k+1;j<b.k;j++)linear[j]=prefix[j];
 }
 return linear;
}
module.exports={interpolate,adaptive};
if(require.main===module){
const budgets=[0,1,2,3,5,8,12,16,24,32],out=["曲目,选点,输入数,留出数,命中,百分比,按确认顺序的小节序号"],stats={};
for(const {name,q,ref,t,w,dur} of JSON.parse(fs.readFileSync(process.argv[2]))){
 const {bpm}=ctx.audioTempo(t,w,dur,q.at(-1));
 const {times}=chooseTrack(q,t,w,dur,bpm,trackBars(q,t,w,dur,bpm));
 assert.equal(times.length,ref.length);
 for(const mode of ["均分","主动","局部延长","前段保护","多区验证","变拍优先"]){
  const known=[],used=new Set();
  for(let k=0;k<=budgets.at(-1)&&k<times.length;k++){
   if(k){const hint=mode==="变拍优先"&&k>=3?meterHint(q.slice(1).map((v,i)=>v-q[i]),known):-1;
    const j=hint>=0?hint:nextBar(times,known,mode!=="均分");assert(j>=0&&!used.has(j));
    used.add(j);known.push({k:j,t:ref[j]});known.sort((a,b)=>a.k-b.k)}
   if(!budgets.includes(k))continue;
   const fit=mode==="多区验证"?adaptive:mode==="前段保护"?prefixFit:mode==="局部延长"?protect:interpolate;
   const pred=fit(times,known,q,t,w);
   assert(pred.every((v,j)=>Number.isFinite(v)&&(!j||v>pred[j-1])));
   assert(known.every(p=>Math.abs(pred[p.k]-p.t)<1e-7));
   const n=times.length-k,hits=pred.filter((v,j)=>!used.has(j)&&Math.abs(v-ref[j])<=.15).length;
   const s=stats[k+mode]??={hits:0,n:0,pass:0};s.hits+=hits;s.n+=n;if(hits>=.95*n)s.pass++;
   out.push([name,mode,k,n,hits,(100*hits/n).toFixed(2),[...used].map(j=>j+1).join(";")].join(","));
  }
 }
}
for(const [k,s] of Object.entries(stats))console.log(k,(100*s.hits/s.n).toFixed(2),s.pass);
fs.writeFileSync(process.argv[3],"\ufeff"+out.join("\n"));
}
