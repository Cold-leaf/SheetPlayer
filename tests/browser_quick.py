"""Run with Python 3 and Chrome (or set CHROME). No external packages."""
import os, subprocess, tempfile, threading, re, html, shutil
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
ROOT = Path(__file__).resolve().parents[1]
CHECK = """<script>
(async()=>{try {
  function check(ok, name){if(!ok)throw Error(name)}
  M=Array.from({length:40},(_,i)=>({m:i+1,p:0,x:.2,y:.2}));
  E=[];BEATS={};FORM=[];TEMPO=[{m:1,bpm:null}];METER=[{sig:[4,4],ranges:[]}];
  const pcm=new Float32Array(83*SP_SR);
  for(let i=0;i<160;i++)for(let j=0;j<SP_SR*.08;j++)
    pcm[Math.round((.1+i*.5)*SP_SR)+j]=Math.sin(2*Math.PI*440*j/SP_SR)*Math.exp(-60*j/SP_SR);
  const raf=window.requestAnimationFrame;
  window.requestAnimationFrame=f=>queueMicrotask(()=>f(performance.now()));
  try{await buildSpec(pcm,83,specSeq,null)}finally{window.requestAnimationFrame=raf}
  check(SPEC.onsets.length>=150,"missing onsets");
  let dialogs=0,accept=false;window.confirm=()=>{dialogs++;return accept};
  $("bGen").click();
  check(!$("gQuick").disabled,"quick disabled");
  const savedSpec=SPEC,late=new Float32Array(pcm.length);
  late.set(pcm.subarray(0,pcm.length-Math.round(.65*SP_SR)),Math.round(.65*SP_SR));
  window.requestAnimationFrame=f=>queueMicrotask(()=>f(performance.now()));
  try{await buildSpec(late,83,specSeq,null)}finally{window.requestAnimationFrame=raf}
  const delayed=quickAudioPlan().r.grid;SPEC=savedSpec;
  check(Math.abs(delayed[0].t-.75)<.08&&Math.abs(delayed[39].t-78.75)<.1,"shift: "+delayed[0].t);
  $("gQuick").click();
  check(dialogs===1&&!E.length&&TEMPO[0].bpm===null,"cancel: "+$("msg").textContent);
  accept=true;$("gQuick").click();
  check(dialogs===2&&E.length===40&&Math.abs(E[39].t-78)<.05&&Math.abs(TEMPO[0].bpm-120)<.05,"apply: "+$("msg").textContent);
  check($("msg").textContent.includes("已按音频"),"apply failed: "+$("msg").textContent);
  const before=JSON.stringify(E);$("bGen").click();$("gQuick").click();
  check(dialogs===2&&JSON.stringify(E)===before&&$("msg").textContent.includes("已有"),"overwrite");
  E=[{m:1,seg:0,t:0,src:"tap"},{m:40,seg:0,t:70,src:"tap"}];
  METER=[{sig:[3,4],ranges:[{from:1,to:16}]},{sig:[4,4],ranges:[]}];
  openGen();preview();
  check($("gPrev").textContent.includes("变拍处：第1段小节17"),$("gPrev").textContent);
  E.splice(1,0,{m:17,seg:0,t:24,src:"tap"});preview();
  check(!$("gPrev").textContent.includes("变拍处")&&!$("gRun").disabled,"marked boundary");
  const prior=JSON.stringify([E,FORM,TEMPO]);
  const assistant=makeAudioAssistant(Array.from({length:41},(_,i)=>4*i),SPEC.onsets,SPEC.onsetStr,83);
  const known=[];let result=assistant.step(known);
  while(result.next>=0){
    const k=result.next;check(k<40&&!known.some(p=>p.k===k),"repeat request");
    known.push({k,t:2*k});known.sort((a,b)=>a.k-b.k);result=assistant.step(known);
  }
  check(result.pred.length===40&&result.pred.every((v,i)=>Math.abs(v-2*i)<.05),"assisted grid");
  check(JSON.stringify([E,FORM,TEMPO])===prior,"analysis mutated annotations");
  E=[];METER=[{sig:[4,4],ranges:[]}];openGen();
  $("gaStart").click();check(guide?.k===0,"start: "+$("msg").textContent);
  $("gaTime").value="-1";$("gaNext").click();check(!guide.history.length,"invalid accepted");
  $("gaTime").value="0";$("gaNext").click();$("gaBack").click();check(guide.k===0,"back");
  $("gaCancel").click();check(!guide&&!E.length,"abandon");
  $("gaStart").click();
  for(let i=0;guide.k>=0&&i<10;i++){ $("gaTime").value=2*guide.k;$("gaNext").click() }
  check(guide.k<0&&guide.pred,"unfinished");
  accept=false;$("gaApply").click();check(!E.length&&guide,"cancel apply");
  const taps=guide.history.length;accept=true;$("gaApply").click();
  check(!guide&&E.length===40&&E.filter(p=>p.src==="tap").length===taps,"apply: "+$("msg").textContent);
  openGen();$("gaStart").click();check(!guide&&E.length===40,"overwrite guide");
  document.body.dataset.quickResult="PASS";
}catch(e){document.body.dataset.quickResult=String(e.stack||e)}
})();</script>"""
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/player.html":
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
    run = subprocess.run([chrome,"--headless","--disable-background-networking","--no-first-run",f"--user-data-dir={profile}","--dump-dom",url],capture_output=True,timeout=35,check=True)
    server.shutdown()
    result = re.search(r'data-quick-result="([^"]*)"',run.stdout.decode("utf8"))
    if not result or result[1]!="PASS":
        raise RuntimeError(html.unescape(result[1]) if result else "No browser result")
    print("PASS Chrome: PCM, spectrum, dialog, cancel, generate 40 bars, prevent overwrite")
