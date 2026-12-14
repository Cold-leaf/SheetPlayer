// node tests/bench_meter.cjs browser-output.json report.csv
const fs=require("fs"),vm=require("vm"),ctx=vm.createContext({});
const h=fs.readFileSync("player.html","utf8");vm.runInContext(h.slice(h.indexOf("/* AUDIO-TEMPO-CORE */"),h.indexOf("/* AUDIO-TEMPO-END */")),ctx);
function solve(q,t,w,dur,bpm){
 const cuts=[0];for(let j=1;j<q.length-1;j++)if(q[j+1]-q[j]!==q[j]-q[j-1])cuts.push(j);cuts.push(q.length-1);
 if(cuts.length<3||cuts.length>5||cuts.some((x,i)=>i&&x-cuts[i-1]<8))return null;
 let beam=[{time:0,value:0,rates:[],grid:[]}];
 for(let i=1;i<cuts.length;i++){
  const start=cuts[i-1],end=cuts[i],beats=q[end]-q[start],next=[];
  for(const path of beam){
   for(let r=Math.max(30,Math.floor(.45*bpm));r<=Math.min(320,bpm*1.9);r++){
    const b=path.time+60*beats/r,tail=dur-b;
    if(i===cuts.length-1?(tail<-.5||tail>9):tail<60*(q.at(-1)-q[end])/(1.9*bpm))continue;
    let score=0;for(let j=0;j<t.length;j++){
     if(t[j]<path.time||t[j]>=b)continue;
     const c=Math.cos((t[j]-path.time-.035)*r*Math.PI/30);
     score+=Math.sqrt(w[j])*(.25*c+.75*(2*c*c-1));
    }
    const value=path.value+score-2*Math.abs(Math.log2(r/bpm))-(i===cuts.length-1?Math.abs(tail-2)*.4:0);
    next.push({value,time:b,rates:[...path.rates,r],grid:path.grid.concat(q.slice(start,end).map(v=>path.time+(v-q[start])*60/r))});
   }
  }
  beam=next.sort((a,b)=>b.value-a.value).slice(0,80);
 }
 if(cuts.length===3){
  let best=null;const k=cuts[1];
  for(let r=Math.floor(.45*bpm);r<=bpm*1.4;r++){
   const first=q[k]*60/r;
   for(let s=Math.floor(.6*bpm);s<=bpm*1.6;s++){
    const span=(q.at(-1)-q[k])*60/s;if(dur-first-span<0||dur-first-span>13)continue;
    for(let gap=0;gap<=4;gap+=.05){
     const cut=first+gap,tail=dur-cut-span;if(tail<0||tail>9)continue;
     let value=-3*Math.abs(tail-3)-.25*gap;
     for(let j=0;j<t.length;j++){
      const c=Math.cos((t[j]-.035-(t[j]>=cut?cut:0))*(t[j]>=cut?s:r)*Math.PI/30);
      value+=Math.sqrt(w[j])*(.15*c+.85*(2*c*c-1));
     }
     if(!best||best.value<value)best={value,time:cut+span,rates:[r,gap.toFixed(2)+"s",s],grid:q.slice(0,-1).map((v,j)=>j<k?v*60/r:cut+(v-q[k])*60/s)};
    }
   }
  }
  return best;
 }
 return beam[0];
}
module.exports={solve};
if(require.main===module){
const rows=["曲目,全局BPM,候选分段BPM,恒速命中,候选命中,点数,确认序号,单点辅助命中,留出数,尾差秒"];
for(const {name,q,t,w,dur,ref} of JSON.parse(fs.readFileSync(process.argv[2]))){
 const {bpm}=ctx.audioTempo(t,w,dur,q.at(-1)),plan=solve(q,t,w,dur,bpm);if(!plan)continue;
 const hits=g=>ref.filter((x,i)=>Math.abs(x-g[i])<=.15).length;
 const k=q.findIndex((v,j)=>j>0&&j+1<q.length&&q[j+1]-v!==v-q[j-1]);
 const corrected=plan.grid.map((v,j)=>j<k?v:v+ref[k]-plan.grid[k]);
 const held=ref.filter((v,j)=>j!==k&&Math.abs(corrected[j]-v)<=.15).length;
 rows.push([name,bpm,plan.rates.join("/"),hits(q.map(v=>60*v/bpm)),hits(plan.grid),ref.length,k+1,held,ref.length-1,(dur-plan.time).toFixed(2)].join(","));
}
console.log(rows.join("\n"));fs.writeFileSync(process.argv[3],"\ufeff"+rows.join("\n"));
}
