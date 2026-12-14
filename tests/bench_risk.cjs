const fs=require("fs"),vm=require("vm"),h=fs.readFileSync("player.html","utf8");
const rows=require(process.argv[2]);
for(const {name,ref,q,t,w,dur,used} of rows.filter(r=>r.used.length>32)){
 for(const power of [0,.25,.5,.75,1,1.5,2]){
 const ctx=vm.createContext({Math});
 for(const id of ["AUDIO-TEMPO","ASSIST"])vm.runInContext(h.slice(h.indexOf(`/* ${id}-CORE`),h.indexOf(`/* ${id}-END`)).replace("(b.t-a.t)*(1.05",`(b.t-a.t)**${power}*(1.05`).replace('reason:"分段细分"','top,reason:"分段细分"'),ctx);
 const {step}=ctx.makeAudioAssistant(q,t,w,dur),known=[];let data=[];
 for(;;){const {next,pred,top}=step(known);
 if(pred){const miss=ref.filter((v,i)=>Math.abs(v-pred[i])>.15).length;data.push([known.length,miss,top.toFixed(2)])}
 if(next<0)break;known.push({k:next,t:ref[next]});known.sort((a,b)=>a.k-b.k)}
 console.log(name,power,data.filter(([k,m])=>m<=(ref.length-k)*.05).map(x=>x.join(":")).join(" "),data.slice(-1));
 }
}
