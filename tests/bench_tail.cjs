// node tests/bench_tail.cjs browser-output.json report.csv
const fs=require("fs");
const html=fs.readFileSync("player.html","utf8"),ctx={};
require("vm").runInNewContext(html.slice(html.indexOf("function tailShift("),html.indexOf("function audioStart(")),ctx);
const {tailShift}=ctx;
const out=["曲目,延长起始序号,原命中,新命中,总数"];
for(const {name,times,t,bpm,ref,dur} of JSON.parse(fs.readFileSync(process.argv[2]))){
 if(!times)continue;const k=tailShift(times,t,bpm);
 const pred=times.map((v,i)=>k>=0&&i>=k?v+60/bpm:v);
 if(pred.at(-1)>=dur)throw Error(name);
 const hits=g=>g.filter((v,i)=>Math.abs(v-ref[i])<=.15).length;
 out.push([name,k+1,hits(times),hits(pred),ref.length].join(","));
}
console.log(out.join("\n"));fs.writeFileSync(process.argv[3],"\ufeff"+out.join("\n"));
