// node tests/bench_stop.cjs browser-output.json results.csv
const fs=require("fs"),vm=require("vm"),assert=require("assert/strict"),ctx=vm.createContext({Math});
const h=fs.readFileSync("player.html","utf8");
vm.runInContext(h.slice(h.indexOf("/* AUDIO-TEMPO-CORE */"),h.indexOf("/* AUDIO-TEMPO-END */")),ctx);
vm.runInContext(h.slice(h.indexOf("function nextBar("),h.indexOf("function preview(")),ctx);
vm.runInContext(h.slice(h.indexOf("/* ASSIST-CORE */"),h.indexOf("/* ASSIST-END */")),ctx);
const out=["曲目,零点命中,总数,确认数,停止原因,留出命中,留出数,留出百分比,确认顺序"],stats={zero:0,pass:0,used:0,hits:0,n:0};
for(const {name,q,ref,t,w,dur} of JSON.parse(fs.readFileSync(process.argv[2]))){
 const {base,step}=ctx.makeAudioAssistant(q,t,w,dur);
 const known=[],used=new Set();
 let result=step(known);
 while(result.next>=0){
  const j=result.next;assert(j<ref.length&&!used.has(j));
  used.add(j);known.push({k:j,t:ref[j]});known.sort((a,b)=>a.k-b.k);
  result=step(known);
 }
 const {pred,reason}=result;
 assert(known.every(p=>Math.abs(pred[p.k]-p.t)<1e-7));
 assert(pred.every((v,j)=>Number.isFinite(v)&&(!j||v>pred[j-1])));
 const n=ref.length-used.size,hits=pred.filter((v,j)=>!used.has(j)&&Math.abs(v-ref[j])<=.15).length;
 const zero=base.filter((v,j)=>Math.abs(v-ref[j])<=.15).length;
 stats.zero+=zero;stats.hits+=hits;stats.n+=n;stats.used+=used.size;if(hits>=.95*n)stats.pass++;
 out.push([name,zero,ref.length,used.size,reason,hits,n,(100*hits/n).toFixed(2),[...used].map(j=>j+1).join(";")].join(","));
}
console.log(stats);fs.writeFileSync(process.argv[3],"\ufeff"+out.join("\n"));
