# 手机演奏态快捷入口（v132）：
#   1. 第二行「全部曲目」在模式/音频/谱面左侧，使用同一份 #trackSel / #choiceDialog 选曲。
#   2. 第一行「沉浸排练」在⋯左侧，点一下直接收起工具栏露出排练胶囊。
#   3. 两个新入口的 44px 触控命中区、320–430px 排版、选曲/关闭回焦、播放不中断。
#   4. 曲名按钮仍开播放列表；⋯ 内不再重复沉浸排练；桌面布局保持原状。
# 用合成 PDF 和 WAV，不依赖本机曲库；测试文件只写在临时目录。
import asyncio, functools, http.server, json, os, pathlib, sys, tempfile, threading, wave, struct, math
from playwright.async_api import async_playwright

ROOT = pathlib.Path(__file__).resolve().parents[1]
PDF_FILES = [
    "ZS_轻舟已过万重山[线][SATB].pdf",
    "BG_半亩方塘[线][TTBB].pdf",
    "SG_山高水长[简][SATB].pdf",
]
PDF_NAMES = ["轻舟已过万重山", "半亩方塘", "山高水长"]
WIDTHS = [320, 360, 390, 412, 430]
results = []

def check(cond, label, detail=""):
    results.append(bool(cond))
    print(("OK   " if cond else "FAIL ") + label + ((" — " + str(detail)) if detail and not cond else ""), flush=True)

def make_pdf(path, title):
    """最小的合法单页 PDF，避免为界面回归引入曲库或 PDF 生成依赖。"""
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 360 500] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
    ]
    stream = b"BT /F1 18 Tf 40 440 Td (SheetPlayer mobile test) Tj ET"
    objs += [f"<< /Length {len(stream)} >>\nstream\n" + stream.decode("ascii") + "\nendstream",
             "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for i, o in enumerate(objs, 1):
        offsets.append(len(out)); out += f"{i} 0 obj\n{o}\nendobj\n".encode("latin1")
    xref = len(out); out += f"xref\n0 {len(objs)+1}\n0000000000 65535 f \n".encode("ascii")
    for off in offsets[1:]: out += f"{off:010d} 00000 n \n".encode("ascii")
    out += f"trailer\n<< /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode("ascii")
    path.write_bytes(out)

def make_tone(path):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(11025)
        frames = [int(5000 * math.sin(2 * math.pi * 330 * i / 11025)) for i in range(11025 * 5)]
        w.writeframes(b"".join(struct.pack("<h", x) for x in frames))

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass

GEO = """() => {
  const ids = ['mLibrary','mTitle','mImmersive','mMore','mAll','mMode','mAudio','mSheet'];
  const rect = el => { const e=typeof el==='string'?$(el):el, r=e.getBoundingClientRect(); return {id:e.id,x:r.x,y:r.y,right:r.right,bottom:r.bottom,w:r.width,h:r.height,text:e.textContent.trim(),aria:e.getAttribute('aria-label'),title:e.title,bg:getComputedStyle(e).backgroundImage,color:getComputedStyle(e).color,fs:getComputedStyle(e).fontSize}; };
  return {vw:innerWidth,vh:innerHeight,dpr:devicePixelRatio,isMobile:matchMedia('(pointer:coarse)').matches,
    perf:document.body.classList.contains('perf'), hidebar:document.body.classList.contains('hidebar'),
    barRect:$('bar').getBoundingClientRect().toJSON(), mTop:$('mTop').offsetHeight,
    items: ids.map(rect),
    scroll:[$('mTop').scrollWidth,$('mTop').clientWidth,document.documentElement.scrollWidth],
    upper:[...$('mTop').children[0].children].map(rect),
    lower:[...$('mTop').children[1].children].map(rect),
    titleSpan: (()=>{const e=$('mTitle').querySelector('span'),cs=getComputedStyle(e);return {text:e.textContent,overflow:cs.textOverflow,whiteSpace:cs.whiteSpace,sw:e.scrollWidth,cw:e.clientWidth}})(),
    moreVisible:!!$('mMore').getClientRects().length, album:trSize($('mAll')), immersive:trSize($('mImmersive')),
    active:document.activeElement&&document.activeElement.id
  };
  function trSize(e){return {w:e.offsetWidth,h:e.offsetHeight,sw:e.scrollWidth,cw:e.clientWidth,sh:e.scrollHeight,ch:e.clientHeight};}
}"""

async def main():
    errors = []
    with tempfile.TemporaryDirectory(prefix="sheetplayer_mobile_") as td:
        tmp = pathlib.Path(td)
        for i, (nm, title) in enumerate(zip(PDF_FILES, PDF_NAMES)):
            make_pdf(tmp / nm, title)
        tone = tmp / "test_tone.wav"; make_tone(tone)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}/player.html"
        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
                ctx = await browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True, device_scale_factor=2)
                pg = await ctx.new_page()
                pg.on("pageerror", lambda e: errors.append("app: " + str(e)))
                await pg.goto(base)
                await pg.wait_for_function("()=>idb!==null", timeout=15000)

                # 通过真实导入路径建三首曲目（二进制相同也允许作为不同项目共用）。
                for i, nm in enumerate(PDF_FILES):
                    await pg.set_input_files("#fPdf", str(tmp / nm))
                    await pg.wait_for_function("()=>$('dlgProj')&&getComputedStyle($('dlgProj')).display==='flex'", timeout=8000)
                    await pg.click("#dlgProjNew")
                    await pg.wait_for_function(f'''async()=>{{if(typeof pid==='undefined'||!pid)return false;const t=await idbGet(idb,'projects',pid);return t&&t.pdf&&t.name.includes('{PDF_NAMES[i]}')&&pdf&&document.querySelector('.page[data-page="1"]')?.dataset.done;}}''', timeout=30000)
                await pg.evaluate("setPerf(true);setBarHidden(false);syncReh()")
                await pg.wait_for_timeout(350)
                ids = await pg.evaluate("async()=> (await idbAll(idb,'projects')).map(p=>({id:p.id,name:p.name}))")
                by_name = {title: next(x['id'] for x in ids if title in x['name']) for title in PDF_NAMES}
                check(len(ids) == 3 and len(by_name) == 3, "三个合成曲目导入成功", ids)
                current_third = await pg.evaluate("pid")
                check(current_third == by_name[PDF_NAMES[2]], "导入后打开第三首", current_third)

                # 几何、顺序、字号/背景、触控尺寸在常见手机宽度下逐档检查。
                for w in WIDTHS:
                    await pg.set_viewport_size({"width": w, "height": 844})
                    await pg.wait_for_timeout(180)
                    g = await pg.evaluate(GEO)
                    r = {x["id"]: x for x in g["items"]}
                    order_top = [x["id"] for x in g["upper"]]
                    order_bottom = [x["id"] for x in g["lower"]]
                    check(order_top == ["mLibrary", "mTitle", "mImmersive", "mMore"], f"[{w}] 第一行顺序：库、当前曲名、沉浸排练、⋯", order_top)
                    check(order_bottom == ["mAll", "mMode", "mAudio", "mSheet"], f"[{w}] 第二行顺序：全部曲目、模式、音频、谱面", order_bottom)
                    check(g["perf"] and not g["hidebar"] and g["isMobile"] and g["mTop"] > 0, f"[{w}] 手机演奏态工具栏展开")
                    check(all(r[k]["h"] >= 44 and r[k]["w"] >= 44 for k in r), f"[{w}] 八个入口命中尺寸 ≥44×44", {k:(round(r[k]["w"],1),round(r[k]["h"],1)) for k in r if r[k]["h"]<44 or r[k]["w"]<44})
                    same_top = max(x["y"] for x in g["upper"]) - min(x["y"] for x in g["upper"]) < 3
                    same_bottom = max(x["y"] for x in g["lower"]) - min(x["y"] for x in g["lower"]) < 3
                    xs = [x["x"] for x in g["items"] if x["id"] in ("mLibrary","mTitle","mImmersive","mMore")]
                    ys = [x["x"] for x in g["items"] if x["id"] in ("mAll","mMode","mAudio","mSheet")]
                    check(same_top and same_bottom and xs == sorted(xs) and ys == sorted(ys), f"[{w}] 两行各自单行、顺序不换行", (xs, ys, g["mTop"]))
                    no_overlap = all(x["right"] <= y["x"] + 0.5 for x, y in zip(g["upper"], g["upper"][1:])) and all(x["right"] <= y["x"] + 0.5 for x, y in zip(g["lower"], g["lower"][1:]))
                    within = all(x["x"] >= -0.5 and x["right"] <= w + 0.5 for x in g["upper"] + g["lower"])
                    check(no_overlap and within and g["scroll"][0] <= g["scroll"][1] and g["scroll"][2] <= w, f"[{w}] 无重叠、无横向溢出、全部在屏内", g["scroll"])
                    check(r["mAll"]["text"] == "全部曲目" and g["album"]["sw"] <= g["album"]["cw"] and r["mAll"]["fs"] == "13px" and g["album"]["h"] == 44, f"[{w}] 全部曲目完整显示、圆角胶囊 44px", g["album"])
                    check(r["mImmersive"]["text"] == "沉浸排练" and g["immersive"]["sw"] <= g["immersive"]["cw"] and r["mImmersive"]["fs"] == "13px" and g["immersive"]["h"] == 44, f"[{w}] 沉浸排练文字不截断、命中高 44px", g["immersive"])
                    check(not await pg.evaluate("$('mAll').classList.contains('pick')") and await pg.evaluate("getComputedStyle($('mAll'),'::after').content==='none' && getComputedStyle($('mMode'),'::after').content!=='none'") and r["mMode"]["bg"] != "none" and r["mAudio"]["bg"] != "none" and r["mSheet"]["bg"] != "none", f"[{w}] 全部曲目是一键动作按钮，模式/音频/谱面保留下拉标记")
                    check(r["mImmersive"]["right"] <= r["mMore"]["x"] and r["mImmersive"]["x"] >= r["mTitle"]["right"] - 0.5 and r["mImmersive"]["x"] > w * 0.5, f"[{w}] 沉浸排练位于第一行右半、紧邻⋯左侧", r["mImmersive"])
                    check(g["titleSpan"]["overflow"] == "ellipsis" and g["titleSpan"]["cw"] >= 70, f"[{w}] 曲名仍有足够宽度并可省略", g["titleSpan"])
                    check(r["mMode"]["x"] < r["mAudio"]["x"] + 0.5 and r["mAudio"]["w"] > r["mMode"]["w"] and r["mMode"]["x"] >= r["mAll"]["right"], f"[{w}] 三个下拉仍保留等分与音频加宽比例")
                    if w == 390:
                        await pg.screenshot(path=os.path.join(tempfile.gettempdir(), "sheetplayer-ui-check", "after-390.png"))

                # 长曲名在更窄的 320 宽度不挤走快捷按钮。
                await pg.set_viewport_size({"width": 320, "height": 700})
                await pg.evaluate("track.name='ZS_'+'非常非常非常非常非常长的合唱曲名'.repeat(5)+'[线][SATB]';syncReh()")
                await pg.wait_for_timeout(180)
                g = await pg.evaluate(GEO)
                check(g["titleSpan"]["overflow"] == "ellipsis" and g["titleSpan"]["sw"] > g["titleSpan"]["cw"] and g["scroll"][0] <= g["scroll"][1] and g["scroll"][2] <= 320 and len(g["lower"]) == 4, "[320] 超长曲名省略显示，不挤走两行入口", g["scroll"])
                await pg.reload(); await pg.wait_for_function("()=>idb!==null && typeof track!=='undefined'", timeout=15000)
                # 冷启动落到曲目库；刷新后曲目仍已落盘，通过真实卡片打开刚导入的第三首。
                await pg.wait_for_function("()=>document.querySelectorAll('.libCard').length===3", timeout=10000)
                if await pg.evaluate("getComputedStyle($('lib')).display==='none'"):
                    await pg.click("#bLib")
                await pg.wait_for_function("()=>getComputedStyle($('lib')).display==='flex' && document.querySelectorAll('.libCard').length===3", timeout=8000)
                await pg.locator('.libCard[data-track="' + by_name[PDF_NAMES[2]] + '"] button.open').click()
                await pg.wait_for_function("id=>pid===id&&pdf&&track&&document.querySelector('.page[data-page=\"1\"]')?.dataset.done", arg=by_name[PDF_NAMES[2]], timeout=20000)
                await pg.evaluate("showLib(false);setPerf(true);setBarHidden(false);syncReh()")
                await pg.wait_for_timeout(250)

                # 全部曲目：真实点击 → 同一弹层和三首可选清单，当前项勾选且仅一项。
                await pg.set_viewport_size({"width": 390, "height": 844}); await pg.wait_for_timeout(180)
                await pg.click("#mAll")
                await pg.wait_for_function("()=>getComputedStyle($('choiceDialog')).display==='flex'", timeout=10000)
                await pg.wait_for_timeout(150)
                dlg = await pg.evaluate("""()=>({title:$('choiceTitle').textContent,cur:$('choiceCurrent').textContent,
                    items:[...$('choiceItems').querySelectorAll('button')].map(b=>({txt:b.textContent,pressed:b.getAttribute('aria-pressed'),disabled:b.disabled})),
                    rect:$('choiceDialog').firstElementChild.getBoundingClientRect().toJSON(),plate:getComputedStyle($('choiceDialog')).display,
                    pl:$('plPop').style.display,focus:document.activeElement.id})""")
                check(dlg["title"] == "选择曲目" and dlg["cur"].startswith("当前：") and len(dlg["items"]) == 5, "全部曲目打开同一选择弹层（两项导入 + 三首曲目）", dlg)
                named = [x for x in dlg["items"] if any(x["txt"].endswith(n) for n in PDF_NAMES)]
                check(len(named) == 3 and sorted(x["txt"].removeprefix("✓ ") for x in named) == sorted(PDF_NAMES), "清单列出全部三首", named)
                check(any(x["txt"].startswith("✓ ") and "山高水长" in x["txt"] for x in dlg["items"]) and sum(x["pressed"] == "true" for x in dlg["items"]) == 1, "当前曲目恰有一项勾选", dlg["items"])
                check(dlg["pl"] != "block", "全部曲目与播放列表不混用")
                # 尚未选曲时先关掉验证回焦
                await pg.click("#choiceClose"); await pg.wait_for_timeout(100)
                check(await pg.evaluate("getComputedStyle($('choiceDialog')).display") == "none" and await pg.evaluate("document.activeElement.id") == "mAll", "关闭全部曲目后焦点回到第二行入口")

                # 再次打开并用真实点击换曲 → 当前曲目与第一行曲名同步、弹层收起、焦点返回。
                await pg.click("#mAll"); await pg.wait_for_selector("#choiceDialog", state="visible")
                choose = pg.locator("#choiceItems button", has_text="轻舟已过万重山")
                await choose.click()
                await pg.wait_for_function("id=>pid===id", arg=by_name[PDF_NAMES[0]], timeout=15000)
                await pg.wait_for_timeout(300)
                state = await pg.evaluate('''()=>({pid,title:$('mTitle').firstElementChild.textContent,focus:document.activeElement.id,dlg:getComputedStyle($('choiceDialog')).display,reh:$('mTitle').title,allTitle:$('mAll').title,pl:$('plPop').style.display,pageDone:!!document.querySelector('.page[data-page="1"]')?.dataset.done})''')
                check(state["pid"] == by_name[PDF_NAMES[0]], "选择后实际打开目标曲目", state)
                check("轻舟已过万重山" in state["title"] and "播放列表" in state["reh"], "第一行曲名/播放列表入口同步到新曲", state)
                check(state["dlg"] == "none" and state["focus"] == "mAll", "选中曲目后弹层关闭并回到全部曲目按钮", state)
                trackName = await pg.evaluate("track.name")
                check(state["reh"] == "播放列表 · " + state["title"] == "播放列表 · 轻舟已过万重山", "手机第一行曲名同步为当前曲目，title 提醒这里是播放列表", state)
                check(state["allTitle"] == "全部曲目 · 当前：" + trackName, "全部曲目 title 同步当前完整曲名", state)

                # 用 Escape 关掉也回到正确 opener（不同入口不共用错误焦点）。
                await pg.click("#mAll"); await pg.wait_for_selector("#choiceDialog", state="visible")
                await pg.keyboard.press("Escape"); await pg.wait_for_timeout(100)
                check(await pg.evaluate("getComputedStyle($('choiceDialog')).display==='none' && document.activeElement.id==='mAll'"), "Escape 关闭选择器后焦点回到 mAll")

                # 曲名仍只开播放列表，不会误开选曲面板。
                await pg.evaluate("$('plPop').style.display='none'")
                await pg.click("#mTitle"); await pg.wait_for_timeout(250)
                pl = await pg.evaluate("()=>({pl:$('plPop').style.display,choice:getComputedStyle($('choiceDialog')).display})")
                check(pl["pl"] == "block" and pl["choice"] == "none", "曲名按钮仍打开播放列表，而非全部曲目", pl)
                await pg.click("#plPopClose"); await pg.wait_for_timeout(120)
                check(await pg.evaluate("$('plPop').style.display==='none'"), "播放列表可正常关闭")

                # ⋯ 的设置面板不含重复的沉浸排练，其他设置仍在。
                await pg.click("#mMore")
                await pg.wait_for_function("()=>getComputedStyle($('dlgPick')).display==='flex'", timeout=5000)
                labels = await pg.locator("#dlgPickBtns button").all_text_contents()
                schedule_title = await pg.locator("#dlgPickMsg").text_content()
                check(schedule_title == "排练设置" and labels[:2] == ["关闭自动跟随", "日间模式"] and labels[-4:] == ["视图设置", "曲目与段落", "进入编辑工作台", "取消"] and "文件与导入" in labels and len(labels) == 7 and "沉浸排练" not in labels, "⋯ 去掉重复的沉浸排练，其他项目保持", (schedule_title, labels))
                await pg.locator("#dlgPickBtns button", has_text="取消").click()
                await pg.wait_for_timeout(120)
                check(await pg.evaluate("getComputedStyle($('dlgPick')).display==='none'"), "⋯ 取消关闭设置面板")

                # 加一条可播的合成音轨，确认直接进入沉浸排练时继续播放且状态不丢。
                await pg.set_input_files("#fAud", str(tone))
                await pg.wait_for_function("()=>getComputedStyle($('dlgMode')).display==='flex'", timeout=7000)
                await pg.click("#dlgModeOk")
                await pg.wait_for_function("()=>track&&track.audios.length===1&&aud.getAttribute('src')", timeout=15000)
                await pg.wait_for_timeout(250)
                await pg.click("#mPlay")
                await pg.wait_for_function("()=>!aud.paused && aud.currentTime>0.05", timeout=8000)
                before = await pg.evaluate("()=>({pid,t:aud.currentTime,playing:!aud.paused,hash:track.audios[0].hash})")
                await pg.click("#mImmersive")
                await pg.wait_for_timeout(300)
                after = await pg.evaluate('''()=>({pid,t:aud.currentTime,playing:!aud.paused,hash:track.audios[0].hash,hidebar:document.body.classList.contains('hidebar'),barDisp:getComputedStyle($('bar')).display,rehDisp:getComputedStyle($('reh')).display,reh:$('rehLblTxt').textContent,mdeck:getComputedStyle($('mDeck')).display,pickModal:$('dlgPick').style.display,headerBar:barHpx()})''')
                check(after["hidebar"] and after["barDisp"] == "none" and after["rehDisp"] in ("flex", "grid") and after["mdeck"] == "none", "沉浸排练一下收栏、显示底部排练胶囊、收起底栏", after)
                check(after["pid"] == before["pid"] and after["hash"] == before["hash"] and "轻舟" in after["reh"], "沉浸后当前曲目/音频版本/胶囊曲名一致", after)
                check(after["playing"] and after["t"] > before["t"] + 0.12 and after["headerBar"] == 0, "直接进入沉浸排练，正在播放的音频不中断且工具栏占高为 0", (before, after))
                await pg.click("#rehUp"); await pg.wait_for_timeout(250)
                restored = await pg.evaluate("()=>({hidebar:document.body.classList.contains('hidebar'),barDisp:getComputedStyle($('bar')).display,rehDisp:getComputedStyle($('reh')).display,mdeck:getComputedStyle($('mDeck')).display,playing:!aud.paused,pid})")
                check(not restored["hidebar"] and restored["barDisp"] != "none" and restored["rehDisp"] == "none" and restored["playing"], "⌃ 返回手机演奏工具栏，曲目/播放继续", restored)

                # 浅色主题下推荐色文字不落到低对比度浅色。
                await pg.evaluate("document.documentElement.dataset.theme='light'")
                accentLight = await pg.evaluate("()=>{const e=$('mImmersive');return {color:getComputedStyle(e).color,theme:document.documentElement.dataset.theme}}")
                check(accentLight["color"] != "rgb(255, 191, 99)", "日间主题沿用强调色变量", accentLight)
                await pg.evaluate("document.documentElement.dataset.theme='dark'")

                await ctx.close()

                # 桌面（细指针、宽窗口）快捷按钮不参与排版，桌面原来的菜单入口照旧。
                dc = await browser.new_context(viewport={"width": 1280, "height": 900})
                dp = await dc.new_page(); dp.on("pageerror", lambda e: errors.append("desktop: " + str(e)))
                await dp.goto(base); await dp.wait_for_function("()=>idb!==null", timeout=15000)
                desk = await dp.evaluate("()=>({mTop:getComputedStyle($('mTop')).display,mAll:$('mAll').getClientRects().length,mImmersive:$('mImmersive').getClientRects().length,rowMenu:getComputedStyle($('rowMenu')).display,plAll:$('plAll').closest('#menu')!==null,build:BUILD})")
                check(desk["mTop"] == "none" and desk["mAll"] == 0 and desk["mImmersive"] == 0 and desk["rowMenu"] != "none" and desk["plAll"], "桌面端不显示手机快捷入口，桌面原全库入口保留", desk)
                await dc.close()

                # 独立示意页也同步了位置与动作（不依赖真实曲库）。
                pc = await browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
                pp = await pc.new_page(); pp.on("pageerror", lambda e: errors.append("preview: " + str(e)))
                await pp.goto(f"http://127.0.0.1:{server.server_port}/mobile-preview.html")
                pv = await pp.evaluate('''()=>({upper:[...document.querySelector('header').firstElementChild.children].map(e=>e.id),
                  lower:[...document.querySelector('.chips').children].map(e=>e.id),
                  geometry:[...document.querySelectorAll('header button')].map(e=>{const r=e.getBoundingClientRect();return {id:e.id,x:r.x,y:r.y,r:r.right,h:r.height,text:e.textContent}}),
                  overflow:document.documentElement.scrollWidth>innerWidth})''')
                check(pv["upper"] == ["lib", "title", "immersive", "more"] and pv["lower"] == ["all", "mode", "audio", "sheet"] and not pv["overflow"], "示意页两行入口位置同步", pv)
                check(all(x["h"] >= 44 and x["r"] <= 390.5 and x["x"] >= -0.5 for x in pv["geometry"]), "示意页入口也在屏内且触控高 44px", pv["geometry"])
                await pp.click("#all"); await pp.wait_for_selector("dialog[open]")
                check(await pp.locator("dialog h2").text_content() == "全部曲目" and await pp.locator("#options button").count() == 4, "示意页全部曲目打开同名选曲面板")
                await pp.click("#close"); await pp.click("#immersive"); await pp.wait_for_timeout(100)
                check(await pp.evaluate("document.body.classList.contains('focus')&&getComputedStyle(document.querySelector('header')).display==='none'"), "示意页沉浸排练一下入专注态")
                await pp.screenshot(path=os.path.join(tempfile.gettempdir(), "sheetplayer-ui-check", "after-preview-390.png"))
                await pc.close()
                await browser.close()
        finally:
            server.shutdown(); server.server_close()
    check(not errors, "全程无脚本运行错误", errors)
    failed = len([x for x in results if not x])
    print(f"\n{len(results)-failed} checks passed; {failed} failed", flush=True)
    if failed: sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())
