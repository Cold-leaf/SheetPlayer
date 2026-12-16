"""Guide spectrum overlay and automatic-generation routes (real Chrome).
Run with Playwright + Chromium (or set CHROME_PATH). Synthetic PCM only.
"""
import asyncio, functools, http.server, json, os, threading
from pathlib import Path
from playwright.async_api import async_playwright
ROOT = Path(__file__).resolve().parents[1]
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_port}/player.html?direct=1"
HELP = """async () => {
 pdfName='引导流程测试.pdf';
 M=Array.from({length:8},(_,i)=>({m:i+1,p:0,x:.2,y:.2}));
 E=[];BEATS={};FORM=[];TEMPO=[{m:1,bpm:80}];METER=[{sig:[4,4],ranges:[]}];
 const dur=19,pcm=new Float32Array(dur*SP_SR);
 for(let i=0;i<33;i++)for(let j=0;j<SP_SR*.12;j++)
  pcm[Math.round((1+i*.5)*SP_SR)+j]+=.7*Math.sin(2*Math.PI*440*j/SP_SR)*Math.exp(-55*j/SP_SR);
 await buildSpec(pcm,dur,specSeq,null);
 M.forEach((x,i)=>byM.set(i+1,[document.createElement("span")]));
 syncMode();
}"""
ARGS = """() => {
 const legend=document.getElementById("specGuideLegend");
 const row=sel=>{const el=legend.querySelector(sel);return !!el&&getComputedStyle(el).display!=="none"};
 return {k:guide?.k,h:guide?.history.length,pred:!!guide?.pred,review:!document.getElementById("gaReview").hidden,
  legend:!legend.hidden,now:document.getElementById("specGuideNow").textContent,fixed:row(".gf"),predRow:row(".specGuidePred"),
  estimate:row(".specGuideEstimate"),reviewRow:row(".specGuideReview"),target:row(".specGuideTarget"),
  marks:guide?guideSpecMarks(guide,!document.getElementById("gaReview").hidden,{targetTime:document.getElementById("gaTime").valueAsNumber,duration:SPEC.dur}):[],
  t0:specT0(),t1:specT0()+specW()/specPPS,E:E.length,B:Object.keys(BEATS).length,time:aud.currentTime,paused:aud.paused};
}"""
# Count actual canvas primitives by delegating to the real 2d context methods.
# Patch the prototype so ctx.save()/restore() inside the renderer cannot remove the probe.
PROBE = """() => {
 const ctx=document.getElementById("specCv").getContext("2d");
 const proto=CanvasRenderingContext2D.prototype;
 const old={moveTo:proto.moveTo,lineTo:proto.lineTo,stroke:proto.stroke,setLineDash:proto.setLineDash,fillText:proto.fillText};
 const lines=[],labels=[];let path=[],dash=[],label="";
 proto.moveTo=function(x,y){path=[{x,y}]};
 proto.lineTo=function(x,y){if(path.length===1)old.lineTo.call(this,x,y);path.push({x,y})};
 proto.setLineDash=function(d){dash=d.slice();old.setLineDash.call(this,d)};
 proto.stroke=function(){
  old.stroke.call(this);
  if(path.length===2&&path[0].x===path[1].x&&path[0].y===0&&path[1].y>50&&this.globalAlpha>=.72)
   lines.push({color:this.strokeStyle,width:this.lineWidth,dash:dash.slice(),alpha:this.globalAlpha,label});
  label="";
 };
 proto.fillText=function(text,x,y){old.fillText.call(this,text,x,y);if(y>=26)labels.push(text)};
 try{
  const W=specW(),H=document.getElementById("specCv").clientHeight,t0=specT0(),X=t=>(t-t0)*specPPS;
  drawGuideSpectrum(ctx,X,W,H,t0,t0+W/specPPS);
  return {lines,labels};
 }finally{Object.assign(proto,old)}
}"""
async def main():
 errors=[];console=[]
 async with async_playwright() as p:
  browser=await p.chromium.launch(executable_path=os.environ.get("CHROME_PATH") or None,headless=True)
  ctx=await browser.new_context(viewport={"width":1440,"height":1000})
  page=await ctx.new_page()
  page.on("pageerror",lambda e:errors.append(str(e)))
  page.on("console",lambda m:console.append(m.text) if m.type=="error" else None)
  await page.goto(URL);await page.wait_for_timeout(250)
  await page.evaluate("()=>{window.__answers=[];window.confirm=()=>{window.__answers.push(1);return true};window.alert=()=>{}}")
  # Routes and original control IDs, then numbered manual steps.
  await page.evaluate("()=>document.getElementById('bGen').click()")
  flow=await page.evaluate("""() => {
   const routes=[...document.querySelectorAll("#gen .genRoutes .genRoute")].map(x=>x.textContent);
   const steps=[...document.querySelectorAll("#gen .genCustom .genStep")].map(x=>x.querySelector(".genNo").textContent);
   const ids=[...document.querySelectorAll("#gen [id]")].map(x=>x.id);
   const has=id=>!!document.getElementById(id);
   return {routes,steps,ids:[...new Set(ids)],all:["gQuick","gaStart","gMeter","gForm","gAncM","gTempo","gCal","gAudioTempo","gLocalDelay","gBrightEnabled","gBrightPreview","gPrev","gRun","gCancel"].every(has)};
  }""")
  assert len(flow["routes"])==2 and all(x in flow["routes"][0] for x in ("一键生成","不用估 BPM")) and all(x in flow["routes"][1] for x in ("引导补点","可听点确认")),flow
  assert flow["steps"]==["1","2","3","4","5"] and flow["all"],flow
  text=await page.locator("#gen").inner_text()
  for phrase in ("纯音频","按参数生成","原来的流程","⑤","不必先生成时间点","局部延长纠错","亮部辅助校准","从音频估算主 BPM"):
   assert phrase in text,phrase
  assert flow["ids"]==list(dict.fromkeys(flow["ids"]))
  print("OK   两条纯音频路线与五步手动流程，原有功能入口保留")
  await page.evaluate("()=>{document.getElementById('gCancel').click();document.getElementById('mode').value='time';document.getElementById('mode').dispatchEvent(new Event('change'));if(!specOn())document.getElementById('bSpec').click()}")
  await page.evaluate(HELP);await page.wait_for_timeout(200)
  assert await page.evaluate("()=>({h:document.getElementById('specGuideLegend').hidden,E:E.length})")=={"h":True,"E":0}
  await page.evaluate("()=>{document.getElementById('bGen').click();document.getElementById('gaStart').click()}")
  await page.wait_for_function("()=>!!guide&&guide.k===0")
  await page.wait_for_timeout(150)
  s=await page.evaluate(ARGS)
  assert s["legend"] and s["fixed"] and s["estimate"] and s["target"] and not any([s["predRow"],s["reviewRow"]]),s
  assert s["pred"] is False and s["k"]==0 and s["E"]==0 and s["B"]==0,s
  assert [m["status"] for m in s["marks"] if m["status"]=="target"]==["target"] and sum(m["status"]=="estimate" for m in s["marks"])==7,s
  assert s["t0"]<0<s["t1"] and "第 1/8 位" in s["now"],s
  probe=await page.evaluate(PROBE)
  # The 1.2 candidate is a concrete input, contrasted with only ~ estimates, so its guiding line is dashed.
  assert sum(x["color"]=="#ff4fa3" and x["width"]==2.5 and x["dash"]==[6,4] for x in probe["lines"])==1,probe
  assert "待确认 1段·1" in probe["labels"] and any(t.startswith("≈") for t in probe["labels"]),probe
  assert any(x["color"]=="#ffb74d" and x["dash"]==[2,4] and x["width"]==1.25 for x in probe["lines"]),probe
  print("OK   初始只在频谱叠层绘制待确认/初步估算，未写 E/拍点，图例按状态显示")
  # Invalid candidate hides the pending line/legend but keeps the last valid interval intact.
  await page.evaluate("()=>{const t=document.getElementById('gaTime');t.valueAsNumber=-1;t.dispatchEvent(new Event('input',{bubbles:true}))}")
  await page.wait_for_timeout(100)
  s=await page.evaluate(ARGS);assert not s["target"] and not any(m["status"]=="target" for m in s["marks"]) and s["E"]==0,s
  # Restore real value before the subsequent confirmation.
  await page.evaluate("()=>{const t=document.getElementById('gaTime');t.valueAsNumber=0;t.dispatchEvent(new Event('input',{bubbles:true}))}")
  s=await page.evaluate(ARGS);assert s["target"]==1 and s["t0"]==-5.25,s
  # Candidate moves the viewport anchor without pretending to write data.
  await page.evaluate("()=>{const t=document.getElementById('gaTime');t.valueAsNumber=1.2;t.dispatchEvent(new Event('input',{bubbles:true}))}")
  await page.wait_for_timeout(160)
  s=await page.evaluate(ARGS);assert s["E"]==0 and any(m["status"]=="target" and m["t"]==1.2 for m in s["marks"]) and s["t0"]<1.2<s["t1"] and s["now"].startswith("第 1/8 位"),s
  await page.click("#gaNext");await page.wait_for_timeout(180)
  s=await page.evaluate(ARGS)
  assert s["h"]==1 and s["k"]==7 and s["E"]==0 and s["time"]==0 and s["paused"],s
  assert any(m["status"]=="fixed" and m["t"]==1.2 for m in s["marks"]) and any(m["status"]=="target" and abs(m["t"]-15.2)<.001 for m in s["marks"]),s
  assert s["fixed"] and s["estimate"] and s["target"] and not s["predRow"] and not s["reviewRow"],s
  # At 160px/s with 10s lead, target is pinned inside the right margin; confirmed 1.2 anchor is outside this foresight window.
  await page.select_option("#gaLead","10")
  s=await page.evaluate(ARGS);assert s["t0"]<15.2<s["t1"]-70/160 and 0<s["t1"]-15.2<.65 and s["t0"]>1.2,s
  # Changing the lead alone does not seek; the next trial starts nearer the same visible target.
  await page.select_option("#gaLead","2")
  s=await page.evaluate(ARGS);assert s["time"]==0 and s["t0"]<15.2<s["t1"]-70/160,s
  await page.click("#gaListen");await page.wait_for_timeout(150)
  s=await page.evaluate(ARGS);assert s["time"]>=13.1 and s["t0"]<s["time"]<15.2<s["t1"] and s["E"]==0,s
  await page.evaluate("()=>{aud.pause();aud.currentTime=0}")
  await page.select_option("#gaLead","10")
  print("OK   确认后绿色硬锚线/琥珀估算更新；候选锚定视窗并留出右边距，修改提前量只移动试听位置")
  # Trial playback begins five seconds before the candidate; the guide anchors the target and leaves the playhead moving toward it.
  await page.click("#gaListen");await page.wait_for_timeout(180)
  s=await page.evaluate(ARGS)
  assert 5<=s["time"]<6 and not s["paused"] and s["t0"]<s["t1"] and s["E"]==0 and s["target"],s
  # Real playback moves the red cursor right, still in the anchored window on the audio's initial lead-in.
  await page.click("#gaPause");await page.wait_for_timeout(80);assert await page.evaluate("()=>aud.paused")
  await page.evaluate("()=>{aud.currentTime=0}")
  await page.wait_for_timeout(120);s=await page.evaluate(ARGS);assert s["time"]==0 and s["target"] and s["E"]==0,s
  # At 260px/s a 10-second lead does not fit, so the anchor moves left to the visible margin while the target stays in view.
  await page.select_option("#specZoom","260");s=await page.evaluate(ARGS);assert s["t0"]>1.2 and s["t1"]-15.2<80/260 and s["t0"]<15.2<s["t1"],s
  await page.select_option("#specZoom","160");s=await page.evaluate(ARGS);assert s["t0"]>1.2 and s["target"],s
  print("OK   试听只移动真实播放头，不改 E 或候选视野；放不下完整提前量时仍将候选留在右边界内")
  # Last anchor far away from first creates model predictions instead of provisional estimates.
  await page.locator("#gaTime").fill("15.02");await page.click("#gaNext");await page.wait_for_timeout(180)
  s=await page.evaluate(ARGS);assert s["h"]==2 and s["pred"] and s["E"]==0 and s["k"]==3,s
  assert s["fixed"] and s["predRow"] and s["reviewRow"] and s["target"] and not s["estimate"],s
  assert len([m for m in s["marks"] if m["status"]=="fixed"])==2 and len([m for m in s["marks"] if m["status"]=="review"])>=1,s
  assert [m["status"] for m in s["marks"] if m["status"]=="target"]==["target"],s
  assert s["t0"]<7.123<s["t1"] and "第 4/8 位" in s["now"] and "已确认 2" in s["now"] and not s["review"],s
  assert s["now"].count("已确认 2") and "预览" not in s["now"],s
  probe=await page.evaluate(PROBE)
  # All five interior predictions differ from the coarse estimate by >.15s, so each is an orange review line; blue predictions are tested by the pure helper below.
  assert all(m["status"]=="review" and m["color"]=="#ffb74d" for m in s["marks"] if 0<m["i"]<7 and m["status"]!="target"),s["marks"]
  assert len([m for m in s["marks"] if m["status"]=="review"])==5,s["marks"]
  assert not s["estimate"] and len([m for m in s["marks"] if m["status"]=="target"])==1,s["marks"]
  for color,width in [("#ffb74d",1.75),("#ff4fa3",2.5)]:
   assert any(x["color"]==color and x["width"]==width and x["dash"]==[6,4] for x in probe["lines"]),probe
  assert any(t.startswith("复核") for t in probe["labels"]) and "待确认 1段·4" in probe["labels"],probe["labels"]
  # At 160px/s the edit view centers the candidate in a foresight window. Wide-canvas visibility: temporarily narrow the browser window to check zoom-independent time mapping.
  await page.evaluate("()=>{aud.pause();aud.currentTime=0}")
  await page.select_option("#specZoom","60");s=await page.evaluate(ARGS);assert s["t0"]<1.2<s["t1"] and s["t0"]<15.02<s["t1"] and s["fixed"] and s["target"],s
  probe=await page.evaluate(PROBE);assert any(x["color"]=="#4ade80" and x["width"]==2.25 and x["dash"]==[] for x in probe["lines"]),"缺少确认锚线："+str(probe)
  assert "✓ 1段·1" in probe["labels"] and "待确认 1段·4" in probe["labels"],probe["labels"]
  await page.select_option("#specZoom","160");await page.wait_for_timeout(160)
  s=await page.evaluate(ARGS);assert s["k"]==3 and s["target"] and s["h"]==2 and not s["review"],s
  assert s["t0"]<7.123<s["t1"] and "第 4/8 位" in s["now"] and "已确认 2" in s["now"],s
  # Blue predictions: model-only copy with small deltas, never applied or saved. Actual range marks are orange review.
  blue=await page.evaluate("""() => {
   const g={...guide,history:[{k:0,t:1.2},{k:7,t:15.02}],k:3,colors:null,pick:-1};
   g.pred=g.model.estimate.map((t,i)=>i===0?1.2:i===7?15.02:t+.01);
   const marks=guideSpecMarks(g,false,{targetTime:7.2,duration:SPEC.dur});
   return {pred:marks.filter(x=>x.status==="pred").map(x=>x.color),review:marks.filter(x=>x.status==="review").length,target:marks.filter(x=>x.status==="target").length};
  }""")
  assert blue["pred"]==["#5ab0ff"]*5 and blue["review"]==0 and blue["target"]==1,blue
  await page.click("#gaPreview");await page.wait_for_timeout(150)
  s=await page.evaluate(ARGS);assert s["review"] and s["pred"] and s["E"]==0 and not s["target"],s
  assert s["fixed"] and s["predRow"] and s["reviewRow"] and not s["estimate"],s
  assert s["h"]==2 and len(s["marks"])==8 and all(m["status"] in ("fixed","pred","review") for m in s["marks"]),s
  assert len([m for m in s["marks"] if m["status"]=="fixed"])==2 and "预览 8 位" in s["now"],s
  assert all(m["color"] in ("#ffb74d","#5ab0ff","#4ade80") for m in s["marks"]),s["marks"]
  await page.click("#gaPreview");await page.wait_for_timeout(150)
  s=await page.evaluate(ARGS);assert s["k"]==3 and s["target"] and s["h"]==2 and not s["review"],s
  assert not s["review"] and s["time"]==0 and s["t0"]<7.123<s["t1"] and s["predRow"] and s["reviewRow"] and s["target"],s
  await page.click("#gaCancel");await page.wait_for_timeout(180)
  s=await page.evaluate("()=>({guide:!!guide,hidden:document.getElementById('specGuideLegend').hidden,E:E.length,B:Object.keys(BEATS).length,answers:window.__answers.length})")
  assert s=={"guide":False,"hidden":True,"E":0,"B":0,"answers":1},s
  print("OK   预览只读、可返回并还原补点谱图例，取消后无叠加层或时间点残留")
  await page.evaluate("()=>{document.getElementById('bGen').click();document.getElementById('gaStart').click()}")
  await page.wait_for_function("()=>!!guide&&guide.k===0")
  await page.locator("#gaTime").fill("1.25");await page.click("#gaNext");await page.wait_for_timeout(170)
  await page.locator("#gaTime").fill("15.02");await page.click("#gaNext");await page.wait_for_timeout(170)
  await page.click("#gaPreview");await page.wait_for_timeout(150)
  preview=await page.evaluate("()=>({pred:guide.pred.slice(),history:guide.history.slice(),tempo:JSON.stringify(TEMPO)})")
  await page.click("#gaApply");await page.wait_for_timeout(550)
  result=await page.evaluate("""() => {
   const saved=JSON.parse(localStorage.getItem("player:"+pdfName)),md=saved.modes[saved.activeMode];
   return {E:E.map(x=>x.t),sources:E.map(x=>x.src),savedE:md.E.length,storedSources:md.E.map(x=>x.src),tempo:JSON.stringify(TEMPO),savedTempo:JSON.stringify(md.TEMPO),guide:!!guide,legend:document.getElementById("specGuideLegend").hidden,mode:document.getElementById("mode").value,answers:window.__answers.length};
  }""")
  assert result["E"]==preview["pred"] and result["sources"]==["tap"]+["gen"]*6+["tap"] and result["savedE"]==8 and result["storedSources"]==result["sources"],result
  assert result["tempo"]==preview["tempo"]==result["savedTempo"] and not result["guide"] and result["legend"] and result["answers"]==2,result
  assert result["mode"]=="time",result
  print("OK   确认后才应用 8 点、固定实测/推算来源、落盘且退出叠加层")
  assert not errors,errors
  assert not console,console
  print("PASS pw_gen_flow.py (7 groups; no page/console errors)")
  await ctx.close();await browser.close()
try: asyncio.run(main())
finally: srv.shutdown();srv.server_close()
