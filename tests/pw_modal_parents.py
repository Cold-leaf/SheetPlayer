"""v135：模态父层保留、焦点返回、取消/导入路径与一次性命令收尾。
使用合成 PDF、WAV 与内存 WebDAV 桩，在真实 Chromium 中运行；不依赖本机曲库。
"""
import asyncio, base64, functools, http.server, math, os, pathlib, struct, sys, tempfile, threading, wave
from playwright.async_api import async_playwright

ROOT = pathlib.Path(__file__).resolve().parents[1]
ARGS = ["--autoplay-policy=no-user-gesture-required"]
checks, errors = [], []

def ok(value, label):
    checks.append(bool(value))
    print(("OK   " if value else "FAIL ") + label, flush=True)

def pdf(n):
    text = ("BT /F1 16 Tf 30 440 Td (SheetPlayer v135 synthetic score %d) Tj ET" % n).encode()
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 360 500] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length " + str(len(text)).encode() + b" >>\nstream\n" + text + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"); offs = []
    for i, obj in enumerate(objs, 1):
        offs.append(len(out)); out += str(i).encode() + b" 0 obj\n" + obj + b"\nendobj\n"
    start = len(out); out += b"xref\n0 " + str(len(objs) + 1).encode() + b"\n0000000000 65535 f \n"
    for pos in offs: out += f"{pos:010d} 00000 n \n".encode()
    out += b"trailer\n<< /Size " + str(len(objs)+1).encode() + b" /Root 1 0 R >>\nstartxref\n" + str(start).encode() + b"\n%%EOF\n"
    return bytes(out)

def wav(seconds=8, rate=8000):
    path = pathlib.Path(tempfile.mkdtemp(prefix="sheetplayer_v135_")) / "sample.wav"
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(4000 * math.sin(2 * math.pi * 440 * i / rate))) for i in range(int(seconds*rate))))
    return str(path)

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args): pass

async def ready(pg, url):
    pg.on("pageerror", lambda e: errors.append(str(e)))
    await pg.goto(url); await pg.wait_for_function("()=>idb!==null&&getComputedStyle($('lib')).display==='flex'")

async def stage_dav(pg, data, name, kind="pdf"):
    await pg.evaluate("""async ([b64,name,kind])=>{
      const bytes=Uint8Array.from(atob(b64),c=>c.charCodeAt(0));
      window.davList=async()=>[{name,path:name,dir:false,size:bytes.length}];
      window.davGet=async()=>new File([bytes],name,{type:kind==="pdf"?"application/pdf":"audio/wav"});
      DAV={base:"https://example.test/owncloud",kind:"webdav",user:"u",pass:"p"};
    }""", [base64.b64encode(data).decode(), name, kind])
    await pg.evaluate("davCwd=\"\";davRender()")
    await pg.locator("#davList .dRow").first.wait_for(state="visible")

async def state(pg):
    return await pg.evaluate("""()=>({
      stack:modalStack.map(x=>x.el.id), focus:document.activeElement?.id||"", focusText:document.activeElement?.textContent?.trim().slice(0,24)||"",
      display:Object.fromEntries(["choiceDialog","dlgPick","dlgProj","dlg","dlgMode","davPop","help","instPop"].map(id=>[id,getComputedStyle($(id)).display])),
      dimmed:$("choiceDialog").getAttribute("data-modal-parent"),
      inert:[...document.body.children].filter(x=>x.inert).map(x=>x.id||x.tagName),
      aria:modalStack.map(x=>x.el.getAttribute("aria-modal")),
      menus:getComputedStyle($("menu")).display, pop:getComputedStyle($("libPop")).display,
      choice:$("choiceTitle").textContent, current:$("choiceCurrent").textContent,
      davTarget, pid, activeMode, pdfName,
      auds:track?.audios?track.audios.map(x=>({hash:x.hash,mode:x.mode,name:x.name})):[],
      sheets:track?.sheets?track.sheets.map(x=>({id:x.id,name:x.name})):[],
      mark:document.querySelector(".mk.cur")?.dataset.m
    })""")

async def add_project(pg, n=1, project_name=None, pdf_name=None):
    name=pdf_name or (project_name if project_name is not None else f"合成曲{n}.pdf")
    data=pdf(n)
    count=await pg.evaluate("async()=>(await idbAll(idb,'projects')).length")
    await pg.set_input_files("#fPdf",{"name":name,"mimeType":"application/pdf","buffer":data})
    await pg.wait_for_function("getComputedStyle($('dlgProj')).display==='flex'")
    await pg.click("#dlgProjNew")
    # buildPages and save may resume asynchronously after the import promise returns.
    await pg.wait_for_function(f"async()=>{{if(!pid||!pdf||pdfName!=='{name}')return false;const t=await idbGet(idb,'projects',pid);return t&&t.pdf&&track&&track.id===pid&&(await idbAll(idb,'projects')).length=={count+1}&&document.querySelector('.page[data-page=\"1\"]')?.dataset.done===zoom+'@'+DPR}}")
    await pg.wait_for_timeout(80)
    await pg.wait_for_function("!modalStack.length")
    if project_name is not None:
        title=project_name[:-4] if project_name.endswith(".pdf") else project_name
        await pg.evaluate("async ([id,name])=>{const p=await idbGet(idb,'projects',id);p.name=name;await idbPut(idb,'projects',p);track=p;syncTrackSel()} ",[await pg.evaluate("pid"),title])
        await pg.wait_for_function("async name=>track?.name===name",arg=title)

async def mobile_case(browser, base):
    ctx=await browser.new_context(viewport={"width":390,"height":844},has_touch=True,is_mobile=True)
    pg=await ctx.new_page(); await ready(pg,base)
    await add_project(pg, 1)
    first=await pg.evaluate("pid")
    await add_project(pg, 2)
    second=await pg.evaluate("pid")
    ok(first!=second,"两个合成曲目经真实导入路径落库")
    await pg.evaluate("setPerf(true);setBarHidden(false);syncReh()"); await pg.wait_for_timeout(250)
    await pg.click("#mAll"); await pg.wait_for_function("getComputedStyle($('choiceDialog')).display==='flex'"); a=await state(pg)
    ok(a["stack"]==["choiceDialog"] and a["choice"]=="选择曲目" and await pg.locator("#choiceItems button[aria-pressed=true]").count()==1,"手机全部曲目打开选择层并勾选当前曲目")
    await pg.locator("#choiceItems button").filter(has_text="合成曲1").click(); await pg.wait_for_function(f"pid==='{first}'")
    a=await state(pg); ok(not a["stack"] and a["focus"]=="mAll" and await pg.evaluate("topModal()")==None,"实际选曲后关闭选择层，焦点返回全部曲目")
    await pg.wait_for_timeout(180); await pg.click("#mAudio"); await pg.wait_for_function("getComputedStyle($('choiceDialog')).display==='flex'"); a=await state(pg)
    ok(a["stack"]==["choiceDialog"] and a["choice"]=="选择音频" and a["display"]["dlgMode"]=="none","手机音频入口打开同一选择层")
    async with pg.expect_file_chooser() as chooser:
        await pg.get_by_role("button",name="＋ 添加音频…",exact=True).click()
    await (await chooser.value).set_files(wav())
    await pg.wait_for_selector("#dlgMode",state="visible"); a=await state(pg)
    ok(a["stack"]==["choiceDialog","dlgMode"] and "choiceDialog" not in a["inert"] and a["dimmed"] is not None,"音频→添加音频→选模式：原音频列表留在下层并标记为父层")
    ok(a["aria"]==["false","true"] and a["display"]["choiceDialog"]=="flex" and "dlgMode" not in a["inert"],"只有子层为当前模态，父层可见可操作恢复")
    dim=await pg.locator("#choiceDialog>div").evaluate("e=>({filter:getComputedStyle(e).filter, parentPE:getComputedStyle(e.parentElement).pointerEvents})")
    ok("brightness" in dim["filter"] and dim["parentPE"]=="none","父层变暗且不接受指针输入")
    await pg.keyboard.press("Escape"); a=await state(pg)
    ok(a["stack"]==["choiceDialog"] and a["focusText"]=="＋ 添加音频…" and a["auds"]==[] and a["dimmed"] is None,"取消模式子层后回到同一份音频选择列表与发起按钮，未误导入，父层恢复")
    before=await pg.get_by_role("button",name="＋ 从 ownCloud 添加音频…",exact=True).bounding_box()
    await pg.mouse.click(before["x"]+before["width"]/2,before["y"]+before["height"]/2); await pg.wait_for_selector("#davPop",state="visible")
    a=await state(pg); ok(a["stack"]==["choiceDialog","davPop"] and a["display"]["choiceDialog"]=="flex" and "dav" not in a["inert"] and "lib" in a["inert"],"从音频列表进入云曲库：保留音频列表作为父层，不要求返回重选")
    await pg.keyboard.press("Escape"); a=await state(pg); ok(a["stack"]==["choiceDialog"] and a["dimmed"] is None,"关闭云曲库回到原音频列表")
    # Choose dAv action again and perform real cloud audio import. Its project picker is a child of cloud panel.
    before=await pg.get_by_role("button",name="＋ 从 ownCloud 添加音频…",exact=True).bounding_box()
    await pg.mouse.click(before["x"]+before["width"]/2,before["y"]+before["height"]/2); await pg.wait_for_selector("#davPop",state="visible")
    await stage_dav(pg,pathlib.Path(wav()).read_bytes(),"demo.wav","audio")
    await pg.locator("#davList .dRow").first.click(); await pg.wait_for_selector("#dlgProj",state="visible")
    a=await state(pg); ok(a["stack"]==["choiceDialog","davPop","dlgProj"] and "choiceDialog" not in a["inert"] and "davPop" not in a["inert"] and "davList" not in a["inert"] and "lib" in a["inert"],"云曲库下载→选项目：两级父层都还在背景，两级父层都可恢复、外层曲库页 inert")
    await pg.locator("#dlgProj .pjRow").filter(has_text="合成曲1").click(); await pg.click("#dlgProjOk")
    await pg.wait_for_selector("#dlgMode",state="visible"); a=await state(pg)
    ok(a["stack"]==["choiceDialog","davPop","dlgMode"],"选项目→选模式：云面板与音频选择列表保持")
    await pg.keyboard.press("Escape"); a=await state(pg)
    ok(a["stack"]==["choiceDialog","davPop"] and a["auds"]==[] and a["display"]["davPop"]=="flex","取消模式选择回云曲库，音频没有导入")
    await pg.locator("#davList .dRow").first.click(); await pg.locator("#dlgProj .pjRow").filter(has_text="合成曲1").click(); await pg.click("#dlgProjOk"); await pg.wait_for_selector("#dlgMode",state="visible")
    await pg.click("#dlgModeOk"); await pg.wait_for_function("track?.audios?.length===1&&!modalStack.length")
    a=await state(pg); ok(len(a["auds"])==1 and a["display"]["choiceDialog"]=="none" and a["display"]["davPop"]=="none" and a["auds"][0]["mode"]=="标准","导入音频成功后收尾整个栈，绑定模式正确")
    # Real selection, refreshed list after delete. Dismiss first confirms list remains; accept refreshes.
    await pg.evaluate("setPerf(true);setBarHidden(false);syncReh()")
    await pg.wait_for_timeout(180);await pg.click("#mAudio"); await pg.wait_for_function("getComputedStyle($('choiceDialog')).display==='flex'"); await pg.wait_for_selector("#choiceDialog .audioChoiceRow")
    pg.once("dialog",lambda d:asyncio.create_task(d.dismiss()))
    await pg.locator("#choiceItems .audioChoiceRow button").filter(has_text="删除").click(); await pg.wait_for_timeout(260)
    a=await state(pg); ok(a["stack"]==["choiceDialog"] and len(a["auds"])==1 and await pg.locator("#choiceItems .audioChoiceRow").count()==1,"音频删除确认取消：音频列表与条目保持")
    pg.once("dialog",lambda d:asyncio.create_task(d.accept()))
    await pg.locator("#choiceItems .audioChoiceRow button").filter(has_text="删除").click(); await pg.wait_for_function("track.audios.length===0&&modalStack.length===1&&$('choiceCurrent').textContent.includes('还没有音频')")
    a=await state(pg); ok(a["choice"]=="选择音频" and await pg.locator("#choiceItems .audioChoiceRow").count()==0,"音频删除成功：留在已刷新列表，不交出父层")
    await pg.screenshot(path=os.path.join(tempfile.gettempdir(),"sheetplayer-ui-check","v135-choice.png"))
    await pg.keyboard.press("Escape"); ok(not (await state(pg))["stack"],"音频列表可正常关闭")
    await ctx.close()

async def desktop_case(browser, base):
    pg=await browser.new_page(viewport={"width":1280,"height":950}); await ready(pg,base)
    await add_project(pg, 21, project_name="甲曲")
    id1=await pg.evaluate("pid")
    await pg.click("#menubar .mb[data-menu=file]"); await pg.click("#lblPdf")
    await pg.set_input_files("#fPdf", {"name":"乙曲.pdf","mimeType":"application/pdf","buffer":pdf(22)}); await pg.wait_for_selector("#dlgProj")
    a=await state(pg); ok(a["menus"]=="block" and a["stack"]==["dlgProj"],"桌面文件菜单→选项目导入，保留原菜单")
    await pg.keyboard.press("Escape"); a=await state(pg)
    ok(a["menus"]=="block" and not a["stack"] and a["pid"]==id1 and await pg.is_visible("#menu"),"取消选项目后菜单仍开着且仍操作原曲目")
    await pg.keyboard.press("Escape"); ok(not await pg.is_visible("#menu"),"没有子层后 Esc 只收菜单")
    ok(await pg.evaluate("async()=>pid===track.id&&track.id==='"+id1+"'&&(await idbGet(idb,'projects',pid)).name==='甲曲'"),"取消导入后盘上数据与原选中曲目一致")
    # File menu can be reused after cancel, since native file picker cancels carry no data change.
    await pg.click("#menubar .mb[data-menu=file]"); await pg.click("#lblPdf")
    await pg.set_input_files("#fPdf", {"name":"乙曲.pdf","mimeType":"application/pdf","buffer":pdf(22)}); await pg.wait_for_selector("#dlgProj"); await pg.click("#dlgProjNew")
    await pg.wait_for_function("()=>pid&&pid!=='"+id1+"'&&pdfName==='乙曲.pdf'&&!modalStack.length")
    ok(not await pg.is_visible("#menu"),"PDF 导入成功关闭一次性菜单")
    id2=await pg.evaluate("pid")
    await pg.click("#menubar .mb[data-menu=play]"); await pg.click("#plAll"); await pg.wait_for_selector("#choiceItems button")
    a=await state(pg); ok(a["stack"]==["choiceDialog"] and a["menus"]=="block","桌面曲目菜单的换一首打开选择层，父菜单保留")
    await pg.locator("#choiceItems button").filter(has_text="乙曲").click(); await pg.wait_for_function(f"pid==='{id2}'")
    a=await state(pg); ok(not a["stack"] and a["menus"]=="none" and await pg.evaluate("topModal()")==None,"实际选曲完成后关闭选择层与一次性菜单")
    # Same track import -> mapping child layered over retained choice; cancel child then Esc closes choice, menu survives.
    await pg.click("#menubar .mb[data-menu=play]"); await pg.click("#plAll"); await pg.wait_for_selector("#choiceItems button")
    async with pg.expect_file_chooser() as chooser:
        await pg.get_by_role("button",name="＋ 从本机导入谱子…",exact=True).click()
    await (await chooser.value).set_files({"name":"补谱.pdf","mimeType":"application/pdf","buffer":pdf(23)}); await pg.wait_for_selector("#dlgProj",state="visible")
    a=await state(pg); ok(a["stack"]==["choiceDialog","dlgProj"] and a["display"]["choiceDialog"]=="flex" and a["menus"]=="block","全部曲目→从本机导入→选项目：曲目清单和菜单仍在下层")
    await pg.locator("#dlgProj .pjRow").filter(has_text="甲曲").click(); await pg.click("#dlgProjOk"); await pg.wait_for_selector("#dlgPick",state="visible")
    a=await state(pg); ok(a["stack"]==["choiceDialog","dlgPick"] and a["display"]["choiceDialog"]=="flex" and a["menus"]=="block","选目标后询问对应谱面，全部曲目列表和菜单仍保留")
    await pg.keyboard.press("Escape"); a=await state(pg)
    ok(a["stack"]==["choiceDialog"] and a["display"]["choiceDialog"]=="flex" and a["sheets"] and len(a["sheets"])==1 and a["menus"]=="block","取消谱面映射回到原曲目清单，没有误建或替换谱面")
    await pg.keyboard.press("Escape"); a=await state(pg); ok(not a["stack"] and a["menus"]=="block","取消曲目清单回到保留的桌面菜单")
    await pg.keyboard.press("Escape"); ok(not await pg.is_visible("#menu"),"最后 Esc 收菜单")
    # Library management is its own parent page; modal children survive close with manage expanded and focus restore.
    await pg.evaluate("showLib(true);setLibManage(true)"); await pg.click("#bHelp"); a=await state(pg)
    ok(a["stack"]==["help"] and await pg.is_visible("#libManage"),"曲库管理→帮助：管理区仍在背景")
    await pg.keyboard.press("Escape"); a=await state(pg); ok(await pg.is_visible("#libManage") and a["focus"]=="bHelp","关闭帮助回到展开的管理区与帮助键")
    await pg.click("#bInstall"); await pg.keyboard.press("Escape"); a=await state(pg)
    ok(await pg.is_visible("#libManage") and a["focus"]=="bInstall","关闭安装说明回到管理与安装键")
    await pg.evaluate("(async()=>{setLibManage(false);showLib(true);await drawLib()})()"); await pg.locator('.libCard[data-track="'+id1+'"] .dots').click()
    await pg.locator("#libPop button").filter(has_text="改名").click(); await pg.wait_for_selector("#dlg",state="visible")
    a=await state(pg); ok(a["stack"]==["dlg"] and a["pop"]=="flex","卡片⋯→改名：菜单留在背景、改名子层在前")
    await pg.click("#dlgCancel"); a=await state(pg); ok(not a["stack"] and a["pop"]=="flex","取消改名回到展开的卡片菜单，可再做其他动作")
    await pg.locator("#libPop button").filter(has_text="改名").click(); await pg.wait_for_selector("#dlg",state="visible")
    await pg.fill("#dlgInp","甲曲改名"); await pg.click("#dlgOk"); await pg.wait_for_function("async id=>document.querySelector('.libCard[data-track=\"'+id+'\"] .nm').textContent.includes('甲曲改名')&&getComputedStyle($('libPop')).display==='none'",arg=id1)
    await pg.wait_for_function("document.querySelectorAll('#libList .nm').length===2")
    a=await state(pg); await pg.wait_for_function("getComputedStyle($('libPop')).display==='none'"); a=await state(pg); ok(a["pop"]=="none","改名成功后收起一次性卡片菜单")
    await pg.wait_for_function(f"async () =>{{const p=await idbGet(idb,'projects','{id1}');return !!p&&p.name==='甲曲改名';}}");ok(True,"改名已落库")
    await pg.wait_for_function(f"document.querySelector('#libList .libCard[data-track=\"{id1}\"] .nm').textContent.includes('甲曲改名')")
    ok(await pg.locator("#libList .libCard").count()==2,"刷新后卡片仍保留且标题已更新")
    await pg.locator('.libCard[data-track="'+id1+'"] .dots').click(); await pg.locator("#libPop button").filter(has_text="删除").click()
    a=await state(pg); ok(a["pop"]=="flex" and await pg.evaluate("async()=>(await idbAll(idb,'projects')).length")==2,"删除前先确认且保留卡片菜单")
    pg.once("dialog",lambda d:asyncio.create_task(d.dismiss())); await pg.locator("#libPop button").filter(has_text="删除").click(); await pg.wait_for_timeout(230)
    a=await state(pg); ok(a["pop"]=="flex" and await pg.evaluate("async()=>(await idbAll(idb,'projects')).length")==2,"取消原生确认不丢菜单和项目")
    pg.once("dialog",lambda d:asyncio.create_task(d.accept())); await pg.locator("#libPop button").filter(has_text="删除").click(); await pg.wait_for_function("document.querySelectorAll('.libCard').length===1")
    a=await state(pg); ok(a["pop"]=="none" and await pg.evaluate("async()=>(await idbAll(idb,'projects')).length")==1,"确认删除成功才收菜单并删除项目")
    await pg.close()

async def remote_case(browser, base):
    pg=await browser.new_page(viewport={"width":1440,"height":950}); await ready(pg,base)
    await add_project(pg,30,project_name="主曲")
    await pg.evaluate("(async()=>{showLib(true);await drawLib();setLibManage(true)})()"); await pg.click("#libDav"); await stage_dav(pg,pdf(31),"补充.pdf")
    await pg.locator("#davList .dRow").first.click(); await pg.wait_for_selector("#dlgProj",state="visible")
    a=await state(pg); ok(a["stack"]==["davPop","dlgProj"] and a["dimmed"]!="" and "lib" in a["inert"],"云曲库→选项目：云面板保留且变暗，外层曲库 inert")
    await pg.click("#dlgProjCancel"); a=await state(pg); ok(a["stack"]==["davPop"] and a["focus"]=="davPop" and a["dimmed"] is None,"取消项目选择回到下载面板")
    await pg.locator("#davList .dRow").first.click(); await pg.locator("#dlgProj .pjRow").first.click(); await pg.click("#dlgProjOk"); await pg.wait_for_selector("#dlgPick",state="visible")
    a=await state(pg); ok(a["stack"]==["davPop","dlgPick"] and a["dimmed"]!="","选好项目后询问对应谱面，云面板继续保留")
    await pg.keyboard.press("Escape"); a=await state(pg); ok(a["stack"]==["davPop"] and a["display"]["davPop"]=="flex" and a["dimmed"] is None,"取消谱面映射回到云面板，未导入")
    await pg.locator("#davList .dRow").first.click(); await pg.locator("#dlgProj .pjRow").first.click(); await pg.click("#dlgProjOk"); await pg.wait_for_selector("#dlgPick",state="visible")
    await pg.locator("#dlgPickBtns button").filter(has_text="新增谱面").click(); await pg.wait_for_function("track?.sheets?.length===2&&!modalStack.length")
    a=await state(pg); ok(a["display"]["davPop"]=="none" and a["display"]["choiceDialog"]=="none" and a["sheets"][-1]["name"]=="补充","新增谱面成功才退出云面板")
    ok(a["davTarget"]=="", "成功后清除本次云下载目标")
    # 从卡片⋯→换谱进入云库：取消子选择后云库仍开着；项目目标保留供重试，立即关闭后清空。
    await pg.evaluate("(async()=>{showLib(true);await drawLib()})()");
    card=pg.locator('.libCard[data-track="'+await pg.evaluate("pid")+'"]'); await card.locator(".dots").click(); await pg.locator("#libPop button").filter(has_text="换一份谱子").click(); await pg.wait_for_selector("#dlgPick",state="visible")
    await pg.locator("#dlgPickBtns button").filter(has_text="从 ownCloud").click(); await pg.wait_for_selector("#davPop",state="visible")
    a=await state(pg); ok(a["davTarget"]==a["pid"] and a["pop"]=="flex","卡片换谱→选来源→云库：目标曲目与卡片菜单都保留")
    await pg.locator("#davList .dRow").first.click(); await pg.wait_for_selector("#dlgProj",state="visible")
    a=await state(pg); ok(a["davTarget"]==a["pid"] and await pg.locator("#dlgProj .pjRow").count()==1,"从卡片打开云库后下载仍预选原目标")
    await pg.keyboard.press("Escape"); a=await state(pg); ok(a["stack"]==["davPop"] and a["davTarget"]==a["pid"],"取消换谱目标选择回到云面板，目标仍在供重试")
    await pg.keyboard.press("Escape"); a=await state(pg)
    ok(a["stack"]==[] and a["pop"]=="flex" and a["davTarget"]=="" and await pg.evaluate("getComputedStyle($('menu')).display")=="none","Esc 依层退出云库回卡片菜单，清目标且不丢菜单")
    await pg.keyboard.press("Escape"); ok((await state(pg))["pop"]=="none","最后 Esc 收卡片菜单")
    await pg.close()

async def main():
    server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=str(ROOT)))
    threading.Thread(target=server.serve_forever,daemon=True).start()
    try:
        async with async_playwright() as p:
            browser=await p.chromium.launch(args=ARGS); base=f"http://127.0.0.1:{server.server_port}/player.html"
            await mobile_case(browser,base)
            await desktop_case(browser,base)
            await remote_case(browser,base)
            await browser.close()
    finally: server.shutdown(); server.server_close()
    ok(not errors,"全程无浏览器脚本错误")
    failed=len([x for x in checks if not x]); print(f"{len(checks)-failed} checks passed; {failed} failed")
    if failed or errors: sys.exit(1)

if __name__=="__main__": asyncio.run(main())