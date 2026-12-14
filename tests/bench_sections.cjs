// node tests/bench_sections.cjs browser-output.json sections.csv
const fs=require("fs");
function sections(t,w,dur,bpm){
 const blocks=[];
 for(let a=0;a+6<dur;a+=12){
  const samples=[];
  for(let j=0;j<t.length;j++)if(t[j]>=a&&t[j]<a+12)samples.push([t[j]-a,Math.sqrt(w[j])]);
  let best=-1,rate=0,main=0;
  function coherence(r){
   let x=0,y=0,s=0;
   for(const [u,v] of samples){const p=u*r*Math.PI/15;x+=v*Math.cos(p);y+=v*Math.sin(p);s+=v}
   return s?Math.hypot(x,y)/s:0;
  }
  main=coherence(bpm);
  for(let r=Math.max(25,Math.floor(bpm*.55));r<=Math.min(320,bpm*1.8);r++){
   const score=coherence(r)-.16*Math.abs(Math.log2(r/bpm));
   if(score>best){best=score;rate=r}
  }
  // A 3:2 spectral peak can be a subdivision of the same pulse.
  const ratio=rate/bpm;
  const ambiguous=[2/3,1.5,4/3,.75].some(x=>Math.abs(ratio/x-1)<.012);
  const state=samples.length<8||best<.38?"不明确":best-main>.15&&Math.abs(rate/bpm-1)>.035?(ambiguous?"拍频歧义":"异速"):"主速";
  const last=blocks.at(-1);
  if(last&&last.state===state&&(state!=="异速"||Math.abs(last.rate/rate-1)<.045)){last.end=Math.min(dur,a+12);last.n++;last.rate+=(rate-last.rate)/last.n}
  else blocks.push({start:a,end:Math.min(dur,a+12),state,rate,n:1});
 }
 return blocks;
}
const vm=require("vm"),ctx=vm.createContext({}),h=fs.readFileSync("player.html","utf8");
vm.runInContext(h.slice(h.indexOf("/* AUDIO-TEMPO-CORE */"),h.indexOf("/* AUDIO-TEMPO-END */")),ctx);
const out=["曲目,全曲估速,开始秒,结束秒,状态,局部候选BPM,连续窗口"];
for(const {name,t,w,dur,q} of JSON.parse(fs.readFileSync(process.argv[2]))){
 const {bpm}=ctx.audioTempo(t,w,dur,q.at(-1)),blocks=sections(t,w,dur,bpm);
 for(const b of blocks)out.push([name,bpm,b.start,b.end.toFixed(2),b.state,b.state==="不明确"?"":b.rate.toFixed(1),b.n].join(","));
 console.log(name,blocks.filter(b=>b.state==="异速"&&b.n>=2).map(b=>b.start+":"+Math.round(b.rate)).join(" "));
}
fs.writeFileSync(process.argv[3],"\ufeff"+out.join("\n"));
