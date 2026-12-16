"""Unfinished timeline drafts restore in a real browser, including after reload.
Playwright only (no PDF library needed). Covers localStorage, IndexedDB and structure-only saves.
"""
import asyncio, base64, functools, http.server, json, os, threading
from pathlib import Path
from playwright.async_api import async_playwright

ROOT=Path(__file__).resolve().parents[1]
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args): pass
srv=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=str(ROOT)))
threading.Thread(target=srv.serve_forever,daemon=True).start()
URL=f"http://127.0.0.1:{srv.server_port}/player.html?direct=1"
# One legal blank 300x400 PDF. No objects are added later (no trailing xref update).
PDF = b"""%PDF-1.4
1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj
2 0 obj << /Type /Pages /Count 1 /Kids [3 0 R] >> endobj
3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 300 400] /Resources << >> /Contents 4 0 R >> endobj
4 0 obj << /Length 0 >> stream
endstream endobj
xref
0 5
0000000000 65535 f@
0000000009 00000 n@
0000000054 00000 n@
0000000105 00000 n@
0000000195 00000 n@
trailer << /Root 1 0 R /Size 5 >>
startxref
243
%%EOF""".replace(b"@",b" ")
CHECK="""()=>({name:pdfName,pid,mode:$('mode').value,activeMode,E:deepClone(E),M:deepClone(M),FORM:deepClone(FORM),TEMPO:deepClone(TEMPO),METER:deepClone(METER),hasSpec:!!SPEC,msg:$('msg').textContent})"""
async def main():
    errors=[];console=[]
    async with async_playwright() as p:
        browser=await p.chromium.launch(executable_path=os.environ.get("CHROME_PATH") or None,headless=True)
        ctx=await browser.new_context(viewport={"width":1440,"height":1000})
        page=await ctx.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: console.append(m.text) if m.type=="error" else None)
        await page.goto(URL);await page.wait_for_timeout(250)
        await page.evaluate("()=>localStorage.clear()")
        await page.reload();await page.wait_for_timeout(250)
        async def openPdf():
            await page.set_input_files("#fPdf", {"name":"草稿验证.pdf","mimeType":"application/pdf","buffer":PDF})
            await page.wait_for_function("()=>pdfName==='草稿验证.pdf'&&!!pdf&&pageVP[1]&&$('msg').textContent.includes('1 页')",timeout=15000)
        await openPdf()
        await page.evaluate("()=>{M=Array.from({length:12},(_,i)=>({m:i+1,page:1,nx:.1+i*.02,ny:.2,h:.05}));refresh()}")
        await page.evaluate("()=>document.getElementById('bGen').click()")
        await page.fill("#gForm","1-8, 3-8, 9-12")
        await page.click("#gAddT");await page.wait_for_timeout(60)
        await page.locator('#gTempo input[data-f="bpm"][data-i="0"]').fill("90");await page.locator('#gTempo input[data-f="bpm"][data-i="0"]').press("Tab");await page.wait_for_timeout(110)
        await page.locator('#gTempo input[data-f="bpm"][data-i="1"]').fill("60");await page.locator('#gTempo input[data-f="bpm"][data-i="1"]').press("Tab");await page.wait_for_timeout(110)
        await page.click("#gAddM");await page.wait_for_timeout(80)
        await page.locator('#gMeter input.sig[data-i="0"]').fill("3/4");await page.locator('#gMeter input.sig[data-i="0"]').press("Tab");await page.wait_for_timeout(110)
        await page.locator('#gMeter input.rng[data-i="0"]').fill("1-16");await page.locator('#gMeter input.rng[data-i="0"]').press("Tab");await page.wait_for_timeout(350)
        saved=await page.evaluate("""()=>{const raw=localStorage.getItem('player:'+pdfName),d=JSON.parse(raw),m=d.modes[d.activeMode];return {d,m,rawLen:raw.length,E:E.length,B:Object.keys(BEATS).length,preview:$('gPrev').textContent,run:$('gRun').disabled,form:$('gForm').value}}""")
        assert saved["d"]["M"] and len(saved["d"]["M"])==12,saved
        assert saved["m"]["FORM"]==[{"from":1,"to":8},{"from":3,"to":8},{"from":9,"to":12}] and saved["m"]["TEMPO"]==[{"m":1,"bpm":90},{"m":2,"bpm":60}],saved["m"]
        assert saved["m"]["METER"]==[{"sig":[3,4],"ranges":[{"from":1,"to":16}]},{"sig":[4,4],"ranges":[]}],saved["m"]
        assert not saved["E"] and not saved["B"] and len(saved["m"]["E"])==0 and not saved["run"],saved
        assert saved["form"]=="1-8, 3-8, 9-12" and "18" in saved["preview"] and saved["rawLen"]>300,saved
        print("OK   有效输入自动落盘：播放顺序 3 段、BPM 90/60、拍号 3/4→4/4；E/拍点仍为空且预览可生成18点")
        before=saved["m"]["FORM"]
        await page.fill("#gForm","1-x");await page.wait_for_timeout(300)
        bad=await page.evaluate("()=>{const d=JSON.parse(localStorage.getItem('player:'+pdfName));return {f:d.modes[d.activeMode].FORM,msg:$('gFormInfo').textContent,cls:$('gFormInfo').className}}")
        assert bad["f"]==before and bad["cls"]=="gerr" and "看不懂" in bad["msg"],bad
        await page.fill("#gForm","1-8, 3-8, 9-12");await page.wait_for_timeout(150)
        print("OK   非法顺序只提示，不覆盖上次有效草稿；改回合法后又可保存")
        # Normal reload: reset filename/memory. Re-open same local PDF; all structure returns before any generation.
        await page.reload();await page.wait_for_timeout(250)
        reset=await page.evaluate(CHECK);assert reset["name"]=="" and not reset["M"] and not reset["FORM"],reset
        await page.set_input_files("#fPdf",{"name":"草稿验证.pdf","mimeType":"application/pdf","buffer":PDF})
        await page.wait_for_function("()=>pdfName&&M.length===12&&FORM.length===3",timeout=15000)
        restored=await page.evaluate(CHECK)
        for k in ("FORM","TEMPO","METER","E","M"):
            assert restored[k]==saved["m"][k] if k!="M" else restored[k]==saved["d"]["M"],(k,restored,saved)
        assert "已恢复本地存档" in restored["msg"] and restored["activeMode"]=="标准" and restored["mode"]=="play",restored
        assert await page.evaluate("()=>!!idb") is False
        await page.select_option("#mode","time");await page.click("#bGen");await page.wait_for_timeout(160)
        again=await page.evaluate("()=>({form:$('gForm').value,tempo:Array.from(document.querySelectorAll('#gTempo input')).map(x=>x.value),meter:Array.from(document.querySelectorAll('#gMeter input')).map(x=>x.value),preview:$('gPrev').textContent,run:$('gRun').disabled})")
        assert again["form"]==saved["form"] and again["tempo"]==["1","90","2","60"] and again["meter"]==["3/4","1-16","4/4",""],again
        assert "18" in again["preview"] and not again["run"],again
        print("OK   真实刷新重开同一 PDF：12 条标线与完整结构恢复，面板/预览如初，生成时仍止于未应用状态")
        async with page.expect_download() as dl:
            await page.evaluate("()=>exportSharedSong(pid)")
        export=json.loads(Path(await (await dl.value).path()).read_text(encoding="utf-8-sig"))
        assert export["app"]=="sheetplayer-song" and export["v"]==1,export.keys()
        exported=export["item"]["data"]
        assert exported["M"]==saved["d"]["M"] and exported["modes"]["标准"]==saved["m"],exported
        assert exported["modes"]["标准"]["E"]==[],exported["modes"]["标准"]
        print("OK   导出检查：尚未打任何时间，公开导出仍包含相同的标线、播放顺序、速度与拍号")
        # Structure-only legacy data: no M and no E, yet TEMPO/METER/FORM must restore.
        only=await page.evaluate("""()=>{const d={v:6,M:[],activeMode:"标准",ts:Date.now(),modes:{"标准":{E:[],BEATS:{},TEMPO:[{m:1,bpm:77}],METER:[{sig:[6,8],ranges:[]}],FORM:[{from:2,to:4}],offset:0}}};const ok=applySave(d);return {ok,FORM,TEMPO,METER,E};}""")
        assert only=={"ok":True,"FORM":[{"from":2,"to":4}],"TEMPO":[{"m":1,"bpm":77}],"METER":[{"sig":[6,8],"ranges":[]}],"E":[]},only
        print("OK   只有结构（无标记/无时间点）的存档也能装载，不把生成结果当作恢复前提")
        # Isolated browser context: seed a PDF through the actual import dialog; project data is disposable.
        base=f"http://127.0.0.1:{srv.server_port}/player.html"
        lib=await ctx.new_page();lib.on("pageerror",lambda e:errors.append(str(e)));lib.on("console",lambda m:console.append(m.text) if m.type=="error" else None)
        await lib.goto(base);await lib.wait_for_function("()=>!!idb&&document.getElementById('lib').style.display==='flex'",timeout=15000)
        await lib.wait_for_function("()=>!!idb&&getComputedStyle(document.getElementById('lib')).display==='flex'&&pdf===null",timeout=15000)
        await lib.set_input_files("#fPdf",{"name":"库草稿.pdf","mimeType":"application/pdf","buffer":PDF})
        await lib.wait_for_selector("#dlgProjNew",state="visible",timeout=10000)
        await lib.click("#dlgProjNew")
        await lib.wait_for_function("()=>!!pid&&!!pdf&&!!pageVP[1]&&!sheetBusy",timeout=15000)
        await lib.evaluate("()=>{M=Array.from({length:8},(_,i)=>({m:i+1,page:1,nx:.1+i*.02,ny:.2,h:.05}));refresh();document.getElementById('bGen').click();}")
        await lib.fill("#gForm","1-4, 3-8");await lib.click("#gAddT");await lib.wait_for_timeout(70)
        await lib.locator('#gTempo input[data-f="bpm"][data-i="1"]').fill("66");await lib.locator('#gTempo input[data-f="bpm"][data-i="1"]').press("Tab");await lib.wait_for_timeout(180)
        await lib.click("#gAddM");await lib.wait_for_timeout(80);await lib.locator('#gMeter input.sig[data-i="1"]').fill("6/8");await lib.locator('#gMeter input.sig[data-i="1"]').press("Tab");await lib.wait_for_timeout(180)
        await lib.evaluate("()=>flushSave()")
        libsaved=await lib.evaluate("async()=>{const d=(await idbGet(idb,'marks',pid)).data;return {pid,modes:d.modes,local:localStorage.getItem('player:'+pdfName),name:pdfName}}")
        assert libsaved["local"] is None and libsaved["modes"]["标准"]["E"]==[],libsaved
        assert libsaved["modes"]["标准"]["FORM"]==[{"from":1,"to":4},{"from":3,"to":8}] and libsaved["modes"]["标准"]["TEMPO"][1]["bpm"]==66 and libsaved["modes"]["标准"]["METER"][1]["sig"]==[6,8],libsaved["modes"]
        await lib.close()
        reopened=await ctx.new_page();reopened.on("pageerror",lambda e:errors.append(str(e)));reopened.on("console",lambda m:console.append(m.text) if m.type=="error" else None)
        await reopened.goto(base);await reopened.wait_for_function("()=>!!idb&&$('lib').style.display==='flex'",timeout=15000)
        await reopened.locator("#libList .open").first.click()
        await reopened.wait_for_function("()=>pdf&&!sheetBusy&&pageVP[1]&&FORM.length===2",timeout=15000)
        got=await reopened.evaluate("async()=>{const mr=await idbGet(idb,'marks',pid);return {activeMode,FORM,TEMPO,METER,E,B:Object.keys(BEATS),mode:METER[1].sig,DOM:TEMPO[1].bpm,msg:document.getElementById('msg').textContent,idbSaved:mr.data.modes['标准'].FORM}}")
        assert got["FORM"]==[{"from":1,"to":4},{"from":3,"to":8}] and got["TEMPO"][1]["bpm"]==66 and got["mode"]==[6,8],got
        assert got["E"]==[] and not got["B"] and got["activeMode"]=="标准" and got["idbSaved"]==got["FORM"] and "已恢复本地存档" in got["msg"],got
        await reopened.select_option("#mode","time");await reopened.click("#bGen");await reopened.wait_for_timeout(140)
        dom=await reopened.evaluate("""()=>({form:$('gForm').value,bpm:document.querySelector('#gTempo input[data-f="bpm"][data-i="1"]').value,meter:document.querySelector('#gMeter input.sig[data-i="1"]').value,run:$('gRun').disabled})""")
        assert dom=={"form":"1-4, 3-8","bpm":"66","meter":"6/8","run":True},dom
        print("OK   曲目库真实点击覆测：未写入本地旧存储；关闭页面再点开同一项目，从 IndexedDB 恢复顺序/变速/拍号且 E 仍为空")
        assert not errors,errors
        assert not console,console
        print("PASS pw_gen_draft.py (localStorage + IndexedDB; no page/console errors)")
        await ctx.close();await browser.close()
try: asyncio.run(main())
finally: srv.shutdown();srv.server_close()
