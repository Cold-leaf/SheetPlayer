"""From project root: python tests/browser_library.py files.json output_prefix (JSON array of T/T1 paths, CHROME optional)."""
import os, subprocess, tempfile, threading, re, html, shutil
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
ROOT = Path(__file__).resolve().parents[1]
import sys,json,csv,secrets
files=json.loads(Path(sys.argv[1]).read_text(encoding="utf8"))
token=secrets.token_hex(16)
cases=[]
for file in files:
 f=Path(file); n=f.parents[1].name if f.parent.name.lower()=="midi" else f.parent.name; n=n.split("_",1)[1].replace(" ","")
 d=json.loads((Path("annotations")/(n+".json")).read_text(encoding="utf-8-sig"))["item"]["data"]; a=d["modes"]["标准"] if "modes" in d else d
 form=a["FORM"] or [{"from":1,"to":max(x["m"] for x in d["M"])}]; seq=[(i,m) for i,r in enumerate(form) for m in range(r["from"],r["to"]+1)]
 if f.stem.endswith("T12"):continue
 lookup={(e["seg"],e["m"]):e for e in a["E"]};assert set(lookup)==set(seq) and len(lookup)==len(a["E"]),n
 cases.append((f,n,dict(form=form,meter=a["METER"],marks=[x["m"] for x in d["M"]]),[lookup[k]["t"] for k in seq]))
done=threading.Event(); results=[]
CHECK = """<img src="/wait" hidden><script>
(async()=>{
window.requestAnimationFrame=f=>setTimeout(()=>f(performance.now()),0);
for(let i=0;i<COUNT;i++){
 const row={i};try{
 const conf=await (await fetch("/TOKEN/conf"+i)).json();
 M=conf.marks.map(m=>({m}));METER=conf.meter;FORM=conf.form;E=[];BEATS={};TEMPO=[{m:1,bpm:null}];
 $("gForm").value=formText(FORM);
 await analyzeAudio(await (await fetch("/TOKEN/file"+i)).blob(),null);
 if(!SPEC)throw Error("decode failed");
 Object.assign(row,{dur:SPEC.dur,t:Array.from(SPEC.onsets),w:Array.from(SPEC.onsetStr)});
 try{ const plan=quickAudioPlan();row.review=plan.review;row.bpm=plan.bpm;row.times=plan.r.grid.map(p=>p.t);}catch(e){row.error=e.message}
 row.used=[];window.confirm=()=>true;
 openGen();$("gaStart").click();
 if(!guide)throw Error($("msg").textContent);
 $("gaBudget").value="BUDGET";$("gaBudget").onchange();
 while(guide.k>=0){
  const k=guide.k;if(row.used.includes(k))throw Error("Repeated anchor "+k);
  row.used.push(k);
  const v=await (await fetch("/TOKEN/anchor/"+i+"/"+k)).json();
  $("gaTime").value=v;$("gaNext").click();
 }
 $("gaApply").click();if(guide||!E.length)throw Error($("msg").textContent);
 row.points=E.map(({m,seg,t,src})=>({m,seg,t,src}));
 }catch(e){row.guideError=e.message;if(guide)endGuide()}
 await fetch("/TOKEN/result",{method:"POST",body:JSON.stringify(row)});
} })();</script>""".replace("TOKEN",token).replace("COUNT",str(len(cases))).replace("BUDGET",{"quick":"5","balanced":"10","fine":"0"}[os.getenv("GUIDE_MODE","fine")])
class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path!="/"+token+"/result":return self.send_error(404)
        row=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        results.append(row);print(cases[row["i"]][1],len(row.get("t",[])),row.get("error","ok"),flush=True)
        self.send_response(204);self.end_headers()
        if len(results)==len(cases):done.set()
    def do_GET(self):
        path = self.path.split("?")[0]
        if path=="/wait":
            done.wait(240);return self.send_error(404)
        if path.startswith("/"+token+"/anchor/"):
            i,k=map(int,path.split("/")[-2:]);data=json.dumps(cases[i][3][k]).encode();mime="application/json"
        elif path.startswith("/"+token+"/file"):
            data=cases[int(path.split("file")[-1])][0].read_bytes();mime="application/octet-stream"
        elif path.startswith("/"+token+"/conf"):
            data=json.dumps(cases[int(path.split("conf")[-1])][2]).encode();mime="application/json"
        elif path == "/player.html":
            data = ((ROOT / "player.html").read_text(encoding="utf8").replace("</body>", CHECK + "</body>")).encode()
            mime = "text/html;charset=utf-8"
        elif path in ("/lib/pdf.min.js", "/lib/fflate.min.js"):
            data = (ROOT / path[1:]).read_bytes()
            mime = "text/javascript"
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.end_headers()
        self.wfile.write(data)
    def log_message(self, *args): pass
chrome = os.getenv("CHROME") or shutil.which("chromium") or shutil.which("google-chrome") or "C:/Program Files/Google/Chrome/Application/chrome.exe"
with ThreadingHTTPServer(("127.0.0.1",0), Handler) as server, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
    threading.Thread(target=server.serve_forever,daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/player.html?direct=1"
    run = subprocess.run([chrome,"--headless","--disable-background-networking","--no-first-run",f"--user-data-dir={profile}","--dump-dom",url],capture_output=True,timeout=265,check=True)
    server.shutdown()
assert len(results)==len(cases),len(results)
# Full references are attached offline; the browser received only requested anchors.
for row in results:
    _, name, conf, ref = cases[row["i"]]
    q = [0]
    for part in conf["form"]:
        for m in range(part["from"], part["to"] + 1):
            meters = conf["meter"]
            fallback = next((r["sig"] for r in meters if not r["ranges"]), None)
            sig = next((r["sig"] for r in meters if any(g["from"] <= m <= g["to"] for g in r["ranges"])), fallback)
            q.append(q[-1] + 4 * sig[0] / sig[1])
    row.update(name=name, q=q, ref=ref)
Path(sys.argv[2]+".json").write_text(json.dumps(results))
with open(sys.argv[2]+".csv","w",encoding="utf-8-sig",newline="") as output:
 writer=csv.writer(output);writer.writerow(["曲目","点数","命中","百分比","BPM","说明"])
 for row in results:
  _,name,_,ref=cases[row["i"]];pred=row.get("times",[])
  assert not pred or len(pred)==len(ref)
  hits=sum(abs(x-y)<=.15 for x,y in zip(ref,pred))
  writer.writerow([name,len(ref),hits if pred else None,round(100*hits/len(ref),2) if pred else None,row.get("bpm"),row.get("error") or row.get("review")])
with open(sys.argv[2]+"-guide.csv","w",encoding="utf-8-sig",newline="") as output:
 writer=csv.writer(output);writer.writerow(["曲目","总数","确认数","留出命中","留出数","百分比","确认顺序","错误"])
 for row in results:
  _,name,conf,ref=cases[row["i"]];used=set(row.get("used",[]));points=row.get("points",[])
  if not points:
   writer.writerow([name,len(ref),len(used),"","","","",row.get("guideError","missing")]);continue
  seq=[(i,m) for i,r in enumerate(conf["form"]) for m in range(r["from"],r["to"]+1)]
  assert [(p["seg"],p["m"]) for p in points]==seq,name
  assert {i for i,p in enumerate(points) if p["src"]=="tap"}==used,name
  assert all(abs(points[i]["t"]-ref[i])<1e-6 for i in used),name
  hits=sum(abs(p["t"]-ref[i])<=.15 for i,p in enumerate(points) if i not in used);n=len(ref)-len(used)
  writer.writerow([name,len(ref),len(used),hits,n,round(100*hits/n,2),";".join(str(k+1) for k in row["used"]),row.get("guideError","")])
