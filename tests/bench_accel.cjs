// node tests/bench_accel.cjs browser-output.json results.csv
const fs=require("fs");
function accel(q,t,w,dur,bpm){
 const main=Math.round(bpm),p=60/main,tail=dur-q.at(-1)*p;
 if(tail<4||tail>16)return null;
 function fit(start,end,r){
  let score=0,n=0;
  for(let j=0;j<t.length&&t[j]<end;j++){
   if(t[j]<start)continue;
   const x=Math.cos((t[j]-start-.045)*r*Math.PI/30),y=2*x*x-1;
   score+=Math.sqrt(w[j])*(.1*x+.45*y+.45*(2*y*y-1));n++;
  }return {score,n};
 }
 let best=null;
 for(let a=1;a<=6;a++)for(let b=a+1;b<=Math.min(12,q.length-2);b++){
  for(let r=Math.ceil(main*.55);r<main*.95;r++){
   const first=q[a]*60/r,A=fit(0,first,r);if(A.n<6)continue;
   for(let s=r+1;s<Math.min(main,r*1.25);s++){
    const cut=first+(q[b]-q[a])*60/s,end=tail-cut+q[b]*p;
    if(end<0||end>6)continue;
    const B=fit(first,cut,s),C=fit(cut,cut+30,main);if(B.n<6||C.n<10)continue;
    const value=(A.score+B.score)/(A.n+B.n)+C.score/C.n-.012*Math.abs(end-3);
    if(!best||value>best.value)best={a,b,r,s,main,value,end,cut,grid:q.slice(0,-1).map((x,i)=>i<a?x*60/r:i<b?first+(x-q[a])*60/s:cut+(x-q[b])*p)};
   }
  }
 }return best;
}
function follow(grid,start,t,w,rate){
 const period=30/rate,omega=2*Math.PI/period;
 let offset=0,updates=0;
 const result=grid.slice();
 for(let i=start+1;i<grid.length;i++){
  const center=grid[i]+offset;let x=0,y=0,total=0,n=0;
  for(let j=0;j<t.length;j++){
   const d=t[j]-center;if(Math.abs(d)>3)continue;
   const weight=Math.sqrt(w[j])*(1-Math.abs(d)/3),angle=(t[j]-.045-grid[start]-offset)*omega;
   x+=weight*Math.cos(angle);y+=weight*Math.sin(angle);total+=weight;n++;
  }
  if(n>=6&&Math.hypot(x,y)>.85*total){offset+=Math.atan2(y,x)/omega;updates++}
  result[i]+=offset;
 }
 return {result,updates,offset};
}
const out=["曲目,引子首速,第二速度,主速,第一次切换序号,第二次切换序号,得分,命中,总点数,辅助命中,留出数,后段确认序号,双点命中,双点留出,单点跟踪命中,跟踪更新数,末端偏移秒,双点局部渐变命中,第三确认序号,共同留出双点命中,共同留出三点命中,共同留出数"];
for(const {name,q,t,w,dur,bpm,ref} of JSON.parse(fs.readFileSync(process.argv[2]))){
 if(!bpm)continue;const x=accel(q,t,w,dur,bpm);if(!x)continue;
 // Reveal only the proposed transition after selection.
 const anchor=ref[x.b],shift=anchor-x.grid[x.b];
 const corrected=x.grid.map((v,j)=>j<x.b?v*anchor/x.cut:v+shift);
 const held=ref.filter((v,j)=>j!==x.b&&Math.abs(corrected[j]-v)<=.15).length;
 // Cumulative change in half-beat phase; no later reference points used.
 const residual=t.map((u,i)=>[u,Math.sqrt(w[i])*Math.cos((u-anchor-.045)*x.main*Math.PI/15)]).filter(([u])=>u>=anchor);
 let best=0,k=-1,sum=0;const total=residual.reduce((s,v)=>s+v[1],0);
 residual.forEach(([u,v],i)=>{sum+=v;const gain=sum-(i+1)*total/residual.length;
  const j=corrected.findIndex(z=>z>=u);
  if(gain>best&&j>x.b+3&&j<q.length-4){best=gain;k=j}
 });
 if(k<0)k=Math.floor((x.b+ref.length)/2);
 const {result,updates,offset}=follow(corrected,x.b,t,w,x.main);
 if(!result.every((v,j)=>Number.isFinite(v)&&(!j||v>result[j-1]))||result[x.b]!==anchor&&Math.abs(result[x.b]-anchor)>1e-6)throw Error(name);
 const tracked=ref.filter((v,j)=>j!==x.b&&Math.abs(result[j]-v)<=.15).length;
 const lateShift=ref[k]-corrected[k];
 const twice=ref.filter((v,j)=>j!==x.b&&j!==k&&Math.abs(corrected[j]+(j>=k?lateShift:0)-v)<=.15).length;
 // Spread the measured residual only over the transition window.
 const width=Math.min(k-x.b,Math.max(1,Math.ceil(Math.abs(lateShift)/.04)));
 const ramp=corrected.map((v,j)=>v+lateShift*Math.min(1,Math.max(0,(j-k+width)/width)));
 const valid=ramp.every((v,j)=>!j||v>ramp[j-1])&&Math.abs(ramp[k]-ref[k])<1e-6;
 const smooth=valid?ref.filter((v,j)=>j!==x.b&&j!==k&&Math.abs(ramp[j]-v)<=.15).length:twice;
 // Select a late phase break without inspecting remaining labels.
 let third=-1,loss=-Infinity;
 for(let i=k+4;i<ramp.length-1;i++){
  let bad=0,mass=0;
  for(let z=0;z<t.length;z++){
   if(Math.abs(t[z]-ramp[i])>3)continue;
   const weight=Math.sqrt(w[z]);mass+=weight;
   bad+=weight*(1-Math.cos((t[z]-ramp[k]-.045)*x.main*Math.PI/15));
  }
  if(mass>1&&bad/mass>loss){loss=bad/mass;third=i}
 }
 if(third<0)third=ramp.length-1;
 const delta=ref[third]-ramp[third];
 const spread=Math.min(third-k,Math.max(1,Math.ceil(Math.abs(delta)/.2)));
 const adjusted=ramp.map((v,j)=>v+delta*Math.min(1,Math.max(0,(j-third+spread)/spread)));
 const three=ref.filter((v,j)=>![x.b,k,third].includes(j)&&Math.abs(adjusted[j]-v)<=.15).length;
 if(!adjusted.every((v,j)=>!j||v>adjusted[j-1]))throw Error(name);
 const common=ref.filter((v,j)=>![x.b,k,third].includes(j)&&Math.abs(ramp[j]-v)<=.15).length;
 for(const j of [x.b,k,third])if(Math.abs(adjusted[j]-ref[j])>1e-6)throw Error("anchor drift: "+name);
 out.push([name,x.r,x.s,x.main,x.a+1,x.b+1,x.value.toFixed(3),ref.filter((v,j)=>Math.abs(x.grid[j]-v)<=.15).length,ref.length,held,ref.length-1,k+1,twice,ref.length-2,tracked,updates,offset.toFixed(3),smooth,third+1,common,three,ref.length-3].join(","));
}
console.log(out.join("\n"));fs.writeFileSync(process.argv[3],"\ufeff"+out.join("\n"));
