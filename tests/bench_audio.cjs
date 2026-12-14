// Run from project root: node tests/bench_audio.cjs prefix.json report.csv
// All tracks forced through estimation, including those declined by the UI.
function trackBars(q,t,w,dur,bpm){
 const p=60/bpm,step=.025;let beam=[{time:0,v:0,speed:1}];
 for(let j=1;j<q.length;j++){
  const next=new Map(),span=p*(q[j]-q[j-1]);
  for(const prev of beam){
   const a=prev.time;let lo=0,hi=t.length;while(lo<hi){const m=(lo+hi)>>1;if(t[m]<a-.02)lo=m+1;else hi=m}
   for(let k=-8;k<=20;k++){
    const speed=1+k*.025,b=a+speed*span;
    if(b+(q.at(-1)-q[j])*p*.8>dur+1)break;
    let v=prev.v-6*Math.abs(speed-1)-8*Math.abs(speed-prev.speed);
    for(let z=lo;z<t.length&&t[z]<b-.02;z++){
     const f=(t[z]-a-.035)/(speed*p),x=Math.cos(2*Math.PI*f);
     v+=Math.sqrt(w[z])*(.35*x+.65*(2*x*x-1));
    }
    const key=Math.round(b/step);if(!next.has(key)||next.get(key).v<v)next.set(key,{v,time:b,prev,speed});
   }
  }
  beam=[...next.values()].sort((a,b)=>b.v-a.v).slice(0,64);
 }
 const score=x=>x.v-.6*Math.abs(dur-2-x.time);
 let node=beam.sort((a,b)=>score(b)-score(a))[0];const pred=[];
 while(node?.prev){node=node.prev;pred.push(node.time)}return pred.reverse();
}
// Estimate on alternating events, score on excluded events (global BPM still shared).
function chooseTrack(q,t,w,dur,bpm,pred){
 const fixed=q.slice(0,-1).map(v=>v*60/bpm);
 if(pred.length!==fixed.length||pred.at(-1)>=dur)return {times:fixed,reason:"时长异常"};
 if(!pred.some((v,j)=>Math.abs(v-fixed[j])>.15))return {times:fixed,reason:"差异小"};
 const gains=[];
 for(let fold=0;fold<2;fold++){
  const train=(_,j)=>j%2!==fold;
  const test=trackBars(q,t.filter(train),w.filter(train).map(v=>4*v),dur,bpm);
  if(test.length!==fixed.length)return {times:fixed,reason:"验证路径不完整"};
  function fit(grid){
   let sum=0,weight=0,k=0;
   for(let j=fold;j<t.length;j+=2){
    while(k+1<grid.length&&grid[k+1]<=t[j]-.035)k++;
    const period=k+1<grid.length?(grid[k+1]-grid[k])/(q[k+1]-q[k]):60/bpm;
    const x=Math.cos(2*Math.PI*(t[j]-.035-grid[k])/period),a=Math.sqrt(w[j]);
    sum+=a*(.35*x+.65*(2*x*x-1));weight+=a;
   }
   return weight?sum/weight:0;
  }
  gains.push(fit(test)-fit(fixed));
 }
 const use=gains.every(g=>g>.02);
 return {times:use?pred:fixed,reason:use?"分段":"恒速",gains};
}
module.exports={trackBars,chooseTrack};
if(require.main===module){
const fs=require("fs"),vm=require("vm"),ctx=vm.createContext({});
const h=fs.readFileSync("player.html","utf8");vm.runInContext(h.slice(h.indexOf("/* AUDIO-TEMPO-CORE */"),h.indexOf("/* AUDIO-TEMPO-END */")),ctx);
const rows=JSON.parse(fs.readFileSync(process.argv[2]));
let sums=[0,0,0];const out=["曲目,点数,恒速命中,分段命中,选择命中,选择,验证A,验证B"];
for(const {name:n,q,ref,t,w,dur} of rows){const {bpm}=ctx.audioTempo(t,w,dur,q.at(-1));
const pred=trackBars(q,t,w,dur,bpm);if(pred.length!==ref.length)throw Error(n);
const {times,reason,gains=[]}=chooseTrack(q,t,w,dur,bpm,pred);
const hits=[q.slice(0,-1).map(v=>v*60/bpm),pred,times].map(x=>ref.filter((r,j)=>Math.abs(x[j]-r)<=.15).length);
hits.forEach((v,j)=>sums[j]+=v);out.push([n,ref.length,...hits,reason,...gains.map(v=>v.toFixed(3))].join(","));}
console.log(out.join("\n"),sums);fs.writeFileSync(process.argv[3],"\ufeff"+out.join("\n"))
}
