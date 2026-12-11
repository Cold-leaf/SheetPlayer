import asyncio, http.server, socketserver, threading, functools
from playwright.async_api import async_playwright
ROOT="/home/xiaoyuanzhu/my-life-db/data/assets"
PDF=ROOT+"/线谱合集/SK_斯卡布罗集市[线][TTBB+NA+WO].pdf"
H=functools.partial(http.server.SimpleHTTPRequestHandler,directory=ROOT+"/SheetPlayer")
socketserver.TCPServer.allow_reuse_address=True
srv=socketserver.TCPServer(("127.0.0.1",8767),H); threading.Thread(target=srv.serve_forever,daemon=True).start()
def ok(c): return "OK   " if c else "FAIL "

async def main():
    errs=[]
    async with async_playwright() as p:
        b=await p.chromium.launch(); pg=await b.new_page(viewport={"width":1280,"height":900})
        pg.on("pageerror",lambda e:errs.append(str(e)))
        await pg.goto("http://127.0.0.1:8767/player.html?direct=1")
        await pg.evaluate("localStorage.clear()"); await pg.reload()
        await pg.set_input_files("#fPdf",PDF)
        await pg.wait_for_function("()=>cvs[1]&&document.querySelector('.page[data-page=\"1\"]')?.dataset.done",timeout=40000)

        # 默认已横向，显式切回纵向再测切换
        await pg.evaluate("$('chkHoriz').checked=false;$('chkHoriz').onchange()"); await asyncio.sleep(0.2)

        # --- 横向/纵向：菜单「视图」里的一个**按钮**（一眼找得到的入口）。
        # 状态本体是紧挨着的 hidden #chkHoriz，按钮只是它的 .click() 壳（跟 #fPdf ↔ label 同一套） ---
        # v101：菜单拆成五个下拉，「视图」那一条就是方向按钮的家
        await pg.evaluate("document.querySelector('#menubar .mb[data-menu=view]').click()"); await asyncio.sleep(0.2)
        print(ok(await pg.is_visible("#bHoriz")), "菜单「视图」里能看到方向按钮")
        print(ok(await pg.evaluate("!!$('bHoriz').closest('#menu')")), "方向按钮在菜单里，工具栏上没有第二个入口")
        # 文案显示的是**当前**方向（不是点了会变成什么），所以横竖都读得出自己的状态
        print(ok(await pg.evaluate("$('bHoriz').textContent")=="纵向堆叠"), "按钮文案显示当前方向（刚切成纵向）")
        print(ok(await pg.evaluate("$('chkHoriz').checked")==False), "切回纵向后 chkHoriz 未勾选")
        print(ok(not await pg.evaluate("pagesEl.classList.contains('horiz')")), "纵向：没有 horiz 类")
        await pg.click("#bHoriz"); await asyncio.sleep(0.3)
        print(ok(await pg.evaluate("$('chkHoriz').checked") and await pg.evaluate("pagesEl.classList.contains('horiz')")), "点一下切到横向铺开")
        # 横向铺开实际生效：第2页在第1页右侧
        pos=await pg.evaluate("""()=>{const ps=[...document.querySelectorAll('.page')].map(p=>p.getBoundingClientRect());
            return ps[1].left>ps[0].left && Math.abs(ps[1].top-ps[0].top)<2}""")
        print(ok(pos), "页面确实左右铺开")
        print(ok(await pg.evaluate("$('bHoriz').textContent")=="横向铺开"), "按钮文案跟着状态变")
        await pg.click("#bHoriz"); await asyncio.sleep(0.3)
        print(ok(await pg.evaluate("$('chkHoriz').checked")==False and not await pg.evaluate("pagesEl.classList.contains('horiz')")), "再点一下切回纵向")
        await pg.evaluate("closeMenuUI()")

        # --- 工具栏按语义分四段（原来是「第 1 行精简 + 单独统计行」那种按历史堆的行） ---
        rows=await pg.eval_on_selector_all("#bar .row","e=>e.map(r=>r.id)")
        print(ok(rows==["rowMenu","rowPlay","rowEdit","rowState"]), f"工具栏四段: {rows}")
        statRow=await pg.evaluate("""()=>{const s=document.getElementById('stat');return s.closest('.row').id}""")
        print(ok(statRow=="rowState"), f"打点读数落在状态行里: {statRow}")
        # 统计文本横着排（一行内，不换行）
        wrap=await pg.evaluate("""()=>{const s=document.getElementById('stat');return getComputedStyle(s).whiteSpace}""")
        print(ok(wrap=="nowrap" or wrap=="normal"), f"stat 横排 white-space={wrap}")

        # --- 手机窄屏按钮文本不竖排 ---
        pg2=await b.new_page(viewport={"width":380,"height":800})
        await pg2.goto("http://127.0.0.1:8767/player.html?direct=1")
        await pg2.set_input_files("#fPdf",PDF)
        await pg2.wait_for_function("()=>document.querySelector('.page[data-page=\"1\"]')?.dataset.done",timeout=40000)
        ws=await pg2.evaluate("""()=>{const b=document.getElementById('bUndo');
            return {ws:getComputedStyle(b).whiteSpace, h:b.clientHeight, t:b.textContent}}""")
        print(ok(ws["ws"]=="nowrap"), f"窄屏按钮 white-space={ws['ws']}")
        print(ok(ws["h"]<30), f"「{ws['t']}」按钮高度 {ws['h']}px（正常，非竖排）")
        # 方向按钮收进菜单，窄屏（≤700px）照样点得到——它从工具栏搬走正是因为第 1 行
        # 390px 下只剩 2px 余量、放不下第二个入口，而不是"手机上不需要改方向"
        await pg2.evaluate("document.querySelector('#menubar .mb[data-menu=view]').click()"); await asyncio.sleep(0.2)
        bh=await pg2.evaluate("""()=>{const b=$('bHoriz'),r=b.getBoundingClientRect();
            return {shown:getComputedStyle(b).display!=='none', inMenu:!!b.closest('#menu'),
                    l:Math.round(r.left), rr:Math.round(r.right), vw:innerWidth, on:$('chkHoriz').checked}}""")
        print(ok(bh["shown"] and bh["inMenu"] and bh["l"]>=0 and bh["rr"]<=bh["vw"]+1),
              f"窄屏 380 菜单里的方向按钮在、且横向不出屏: [{bh['l']},{bh['rr']}] ⊆ 0–{bh['vw']}")
        print(ok(bh["on"]==False), f"窄屏 380 初始就是纵向堆叠: chkHoriz={bh['on']}")
        await pg2.click("#bHoriz"); await asyncio.sleep(0.3)
        print(ok(await pg2.evaluate("$('chkHoriz').checked")),
              "窄屏 380 点菜单里的按钮真的切得动方向")
        await pg2.click("#bHoriz"); await asyncio.sleep(0.3)
        await pg2.evaluate("closeMenuUI()")
        # 窄屏横滑：演奏行的滚动发生在**内容区** .rowScroll 上（行尾的 sysBox 不参与滚动），
        # 编辑行/状态行还是整行 .row 滚——所以横滑容器要数 .row 和 .rowScroll 两种。
        # v101 起不再按实测宽度把控件搬进菜单（搬家要凭一份"原始顺序"才能还原，
        # 那份顺序自己就是第二处状态），放不下就走横滑条——overflow-x:auto 仍在，且这是**设计**，
        # 不再是"保底"。所以断言也跟着翻过来：容器是横滑容器，且内容确实超宽（能滑）。
        rows2=await pg2.evaluate("""()=>[...document.querySelectorAll('#bar .row,#bar .rowScroll')].map(r=>
            ({id:r.id||String(r.className), ox:getComputedStyle(r).overflowX,
              sw:r.scrollWidth, cw:r.clientWidth}))""")
        print(ok(all(r["ox"]=="auto" for r in rows2)), f"窄屏每行仍是横滑容器: {[r['ox'] for r in rows2]}")
        # v105：播放条只剩三件，装得下；溢出的是菜单栏那一行（五个菜单名 + 曲名按钮 + 曲目库）
        over=[r for r in rows2 if r["sw"]>r["cw"]+2]
        print(ok(len(over)>0), f"放不下时由横滑条兜住（不搬家、不第二份状态）: {[(r['id'],r['sw'],r['cw']) for r in over]}")
        mv=await pg2.evaluate("""()=>({follow:!!document.getElementById('chkFollow').closest('#menu'),
            audio:!!document.getElementById('pickAudio').closest('#menu'),
            track:!!document.getElementById('trackSel').closest('#rowMenu'),
            rate:!!document.getElementById('rate').closest('#rowPlay'),
            loop:!!document.getElementById('bLoop').closest('#rowPlay'),
            mode:!!document.getElementById('lblMode').closest('#menu'),
            pick:!!document.getElementById('pickTrack').closest('#rowMenu'),
            perf:!!document.getElementById('bPerf').closest('#rowMenu')})""")
        # v105：跟随滚动搬进「视图 → 显示」（它跟编号/进度一样是"谱面怎么摆"的偏好，
        # 不是边放边拨的手柄）；速度与循环仍留在播放条上
        print(ok(mv["rate"] and mv["loop"]),
              f"走带手柄留在播放条上（边放边拨的东西不藏）: 速度={mv['rate']} 循环={mv['loop']}")
        print(ok(mv["follow"]), "跟随滚动在「视图」菜单里（v105 起跟编号/进度同档）")
        print(ok(mv["audio"] and mv["mode"]), f"音频版本与模式在菜单里: 音频={mv['audio']} 模式={mv['mode']}")
        print(ok(mv["track"] and mv["pick"]), "曲目与「现在是哪首」留在菜单栏（身份不该藏进下拉）")
        print(ok(mv["perf"]), "演奏/编辑锁在菜单栏右侧（演奏态也必须够得到，所以不在收掉的那几行里）")

        print("\npage errors:",errs or "(none)")
        await b.close()
asyncio.run(main())
