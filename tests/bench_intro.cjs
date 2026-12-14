// node tests/bench_intro.cjs browser-output.json intro.csv
function intro(q,t,w,dur,bpm){
 const main=Math.round(bpm*2)/2,p=60/main,tail=dur-p*q.at(-1);
 if(tail<3)return null;
 const weights=w.map(Math.sqrt),total=weights.reduce((a,b)=>a+b,0);
 function score(rate,start){
  let sum=0;for(let j=0;j<t.length;j++){
   const x=Math.cos((t[j]-.035-start)*rate*Math.PI/30);
   sum+=weights[j]*(.35*x+.65*(2*x*x-1));
  }return sum/total;
 }
 let best=null,base=score(main,0);
 for(let k=1;k<=Math.min(24,Math.floor(q.length/3));k++){
  for(let r=Math.ceil(main*.45);r<main*.98;r++){
   const cut=q[k]*60/r,delta=cut-p*q[k],end=tail-delta;
   if(end<-.3||end>8||delta<.2)continue;
   let sum=0,early=0,n=0;
   for(let j=0;j<t.length;j++){
    const first=t[j]<cut,x=Math.cos((t[j]-.035-(first?0:delta))*(first?r:main)*Math.PI/30);
    const v=weights[j]*(.35*x+.65*(2*x*x-1));sum+=v;if(first){early+=v;n+=weights[j]}
   }
   const gain=sum/total-base,boundary=t.some(x=>x>=cut-.02&&x<=cut+.11),rank=gain+(boundary?.025:0)-.002*Math.abs(end-2)+.04*early/(n||1);
   if(!best||rank>best.rank)best={k,r,rank,gain,early:early/n,end,grid:q.slice(0,-1).map((v,i)=>i<k?v*60/r:p*v+delta)};
  }
 }return best;
}
const {trackBars,chooseTrack}=require("./bench_audio.cjs");
const fs=require("fs"),vm=require("vm"),ctx=vm.createContext({});
const h=fs.readFileSync("player.html","utf8");vm.runInContext(h.slice(h.indexOf("/* AUDIO-TEMPO-CORE */"),h.indexOf("/* AUDIO-TEMPO-END */")),ctx);
let before=0,after=0,pass=0;const out=["曲目,总点数,原命中,新命中,引子小节数,引子BPM"];
for(const {name,q,t,w,dur,ref} of JSON.parse(fs.readFileSync(process.argv[2]))){
 const {bpm}=ctx.audioTempo(t,w,dur,q.at(-1)),a=intro(q,t,w,dur,bpm);
 const hits=g=>ref.filter((v,j)=>Math.abs(v-g[j])<=.15).length;
 const {times}=chooseTrack(q,t,w,dur,bpm,trackBars(q,t,w,dur,bpm));
 const use=a&&a.k>=4&&a.early>.4&&a.gain>.015&&a.end>=0&&a.end<=5;
 const old=hits(times),now=hits(use?a.grid:times);before+=old;after+=now;if(now>=.95*ref.length)pass++;
 out.push([name,ref.length,old,now,use?a.k:"",use?a.r:""].join(","));
 if(use)console.log(out.at(-1));
}
console.log(before,after,pass);fs.writeFileSync(process.argv[3],"\ufeff"+out.join("\n"));
