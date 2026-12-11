# 播放列表：加入 / 排序 / 连播 / 循环 / 每首后暂停 / 音频缺失回退
import asyncio, glob, http.server, socketserver, threading, functools, wave, struct, math
from playwright.async_api import async_playwright
ROOT="/home/xiaoyuanzhu/my-life-db/data/assets"
P1=ROOT+"/线谱合集/SK_斯卡布罗集市[线][TTBB+NA+WO].pdf"
P2=ROOT+"/线谱合集/BW_不忘初心[线][SATB+NA+Pn].pdf"
def tone(path,sec,freq):
    with wave.open(path,'w') as w:
        w.setnchannels(1);w.setsampwidth(2);w.setframerate(22050)
        w.writeframes(b''.join(struct.pack('<h',int(9000*math.sin(2*math.pi*freq*i/22050)))
                               for i in range(int(22050*sec))))
A1="/tmp/pl_a.wav"; A2="/tmp/pl_b.wav"
tone(A1,1.0,440); tone(A2,1.0,330)      # 各 1 秒，方便测自动进下一首
H=functools.partial(http.server.SimpleHTTPRequestHandler,directory=ROOT+"/SheetPlayer")
socketserver.TCPServer.allow_reuse_address=True
srv=socketserver.TCPServer(("127.0.0.1",8802),H); threading.Thread(target=srv.serve_forever,daemon=True).start()
def ok(c):
    assert c, "播放列表回归检查失败"
    return "OK   "

async def add_track(pg,pdf,aud):
    await pg.set_input_files("#fPdf",pdf)
    await pg.wait_for_function("()=>document.querySelector('.page[data-page=\"1\"]')?.dataset.done",timeout=60000)
    await pg.set_input_files("#fAud",aud)
    await pg.wait_for_function("()=>$('dlgMode').style.display==='flex'",timeout=8000)
    await pg.click("#dlgModeOk")
    await pg.wait_for_function("()=>track&&track.audios.length>0",timeout=20000)


async def card_menu(pg, label, track=None):
    """卡面上的动作 v108 起全在 ⋯ 里（桌面也一样）：先开那张卡的菜单，再点菜单项。
    .acts 里那些按钮现在是 display:none——真实用户点不到，测试也不该绕过版式。"""
    await pg.evaluate("""(t)=>{
      const c=t?document.querySelector('.libCard[data-track="'+t+'"]'):document.querySelector('.libCard');
      c.querySelector('.dots').click()}""", track)
    await pg.wait_for_selector("#libPop button", state="visible")
    await pg.click(f"#libPop button:has-text('{label}')")

async def main():
    errs=[]
    async with async_playwright() as p:
        b=await p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
        pg=await b.new_page(viewport={"width":1500,"height":1000})
        pg.on("pageerror",lambda e:errs.append(str(e)))
        await pg.goto("http://127.0.0.1:8802/player.html")
        await pg.wait_for_function("()=>idb!==null",timeout=15000)

        await add_track(pg,P1,A1)
        await add_track(pg,P2,A2)
        await pg.evaluate("$('bLib').onclick()"); await pg.wait_for_timeout(400)
        cards=await pg.evaluate("document.querySelectorAll('.libCard').length")
        print(ok(cards==2), f"库里 {cards} 首曲目")

        # 加入播放列表（两首）
        # v108 起卡面上只剩 ⋯：逐张卡开菜单 → 点「加入播放列表」。
        # 不能一次把两张卡的 ⋯ 都点开——openLibPop 会把前一个关掉，只剩最后一张。
        for i in range(2):
            await pg.evaluate("""(i)=>{
              const cs=[...document.querySelectorAll('.libCard')];
              cs[i].querySelector('.dots').click()}""", i)
            await pg.wait_for_selector('#libPop button', state='visible')
            await pg.click("#libPop button:has-text('加入播放列表')")
            await pg.wait_for_timeout(250)
        await pg.wait_for_function("()=>PL.items.length===2",timeout=10000)
        print(ok(await pg.evaluate("PL.items.length")==2), "两首都加入播放列表")
        # 列表渲染到**两个**容器：曲目库屏上的 #plList + 弹层 #plPopList（同一个 renderPL 渲染两遍），
        # 所以全文档数 .plRow 是 4 行而不是 2 行。冷启动（没在播）时弹层打不开——#pickTrack 那个入口
        # 点开的是播放列表（v100），而曲名胶囊那个入口在演奏态——所以就用曲目库屏上这份（它本来开着）
        # PL.items 先更新，renderPL 还要异步读取 IndexedDB；等待实际渲染完成。
        await pg.wait_for_function("()=>document.querySelectorAll('#plList .plRow').length===2",timeout=10000)
        rows=await pg.evaluate("document.querySelectorAll('#plList .plRow').length")
        print(ok(rows==2), f"曲目库里的播放列表显示 {rows} 行")

        # 点 .pladd 会把人带回谱面（库屏收起），所以点行内按钮前把曲目库重新打开——
        # #plList 在库屏里，库屏收着的时候这些按钮是 display:none，点它只会超时
        if await pg.evaluate("getComputedStyle($('lib')).display")=="none":
            await pg.evaluate("$('bLib').onclick()"); await pg.wait_for_timeout(400)

        # 排序：把第 2 首上移。
        # 行内 ↑↓ 按钮已去掉（手机上每首一行，三个按钮都占宽度），排序统一走 plMoveTo——
        # 长按拖动（下面那条）和相邻交换殊途同归，所以这里直接测语义
        names0=await pg.evaluate("[...document.querySelectorAll('#plList .plRow .nm')].map(e=>e.textContent)")
        await pg.evaluate("plMove(1,-1)"); await pg.wait_for_timeout(300)
        names1=await pg.evaluate("[...document.querySelectorAll('#plList .plRow .nm')].map(e=>e.textContent)")
        print(ok(names1==[names0[1],names0[0]]), f"上移生效: {names0} → {names1}")

        # 行内只剩「移出列表」一个按钮，不再是四个（这是手机端能压成一行 52px 的前提）
        btns=await pg.evaluate("document.querySelectorAll('#plList .plRow')[0].querySelectorAll('button').length")
        print(ok(btns==1), f"每行只剩 {btns} 个按钮（移出列表）")

        # 音频版本那一列必须齐：<select> 默认按选中项的文字收缩，宽度交给内容的话
        # 「T（标准）」会比「T11（标准）」窄几像素，右边又都贴着固定的 ✕，左边缘就参差不齐
        cols=await pg.evaluate("""()=>[...document.querySelectorAll('#plList .plRow select')].map(s=>{
            const r=s.getBoundingClientRect();return{len:s.options[s.selectedIndex].text.length,
              x:Math.round(r.left),w:Math.round(r.width)}})""")
        xs={c["x"] for c in cols}; ws_={c["w"] for c in cols}
        print(ok(len(xs)==1 and len(ws_)==1), f"下拉宽度不随内容变: 左边缘{xs} 宽度{ws_}")

        # 长按拖动排序：行内按钮去掉之后，这是唯一的排序入口。
        # 按住要过 420ms 才算「长按」（短于系统长按菜单），松手那一下的 click 会被压掉——
        # 所以拖完不该顺带播起来。这里把它拖回原位，顺带验证落位后顺序确实换回来了
        rows=await pg.evaluate("""()=>[...document.querySelectorAll('#plList .plRow .nm')].map(e=>{
            const r=e.getBoundingClientRect();return{x:Math.round(r.left+40),y:Math.round(r.top+r.height/2)}})""")
        await pg.mouse.move(rows[0]["x"],rows[0]["y"]); await pg.mouse.down()
        await pg.wait_for_timeout(600)
        for i in range(1,9):
            await pg.mouse.move(rows[0]["x"],round(rows[0]["y"]+(rows[1]["y"]-rows[0]["y"])*i/8))
            await pg.wait_for_timeout(25)
        # 还没松手，下面那行已经流到上面来了（transform 让位，DOM 顺序仍未变）。
        # 位移量是行高，桌面 56px、手机 52px，所以只判正负，不写死像素
        mids=await pg.evaluate("[...document.querySelectorAll('#plList .plRow')].map(r=>r.style.transform||'-')")
        movedup=mids[1].startswith("translateY(-") and mids[0].startswith("translateY(")
        print(ok(movedup), f"拖动时下一行已经流上去了: {mids[:2]}")
        # 拖到末尾之后不能再往下飘：列表下面没有行了，还跟着手指走就成了「能无限拖」
        # 位移应停在最后一行——只有两首，所以最多一格
        await pg.mouse.move(rows[0]["x"],rows[0]["y"]+600); await pg.wait_for_timeout(200)
        far=await pg.evaluate("document.querySelector('#plList .dragging').style.transform")
        print(ok(far=="translateY(56px)"), f"拖到末尾后不再继续跟手: {far}")
        await pg.mouse.up(); await pg.wait_for_timeout(400)
        names2=await pg.evaluate("[...document.querySelectorAll('#plList .plRow .nm')].map(e=>e.textContent)")
        print(ok(names2==names0), f"长按拖动排序换回原位: {names1} → {names2}")
        print(ok(await pg.evaluate("plOn")==False), "拖动松手不会被当成点击播放")

        # 行内名字只显示曲名：文件名里的 ZS_ 前缀和 [线][SATB] 标记不该出现在这一行
        # （曲目库卡片是分两行显示的，播放列表一行 52px 放不下，标记会把曲名挤成省略号）
        await pg.evaluate("""async()=>{
            const p=await idbGet(idb,'projects',PL.items[0].pid);
            p.name='ZS_志愿军战歌[线][TTBB+NA+WO].pdf';
            await idbPut(idb,'projects',p);drawPL()}""")
        await pg.wait_for_timeout(400)
        shown=await pg.evaluate("document.querySelector('#plList .plRow .nm').textContent")
        full=await pg.evaluate("document.querySelector('#plList .plRow .nm').title")
        print(ok(shown=="志愿军战歌" and "ZS_" in full), f"列表里只显示曲名: 「{shown}」（完整名留在 title）")

        # 开始播放 → 第 1 首
        # 菜单里这个是 #plStart（弹层里那个叫 #plPopStart，两处同一个动作）
        await pg.click("#plStart")
        # 等状态条真正刷新（syncPL 在 loadPdfBlob 之后才跑）
        await pg.wait_for_function("()=>plOn&&plIdx===0&&$('plNow').textContent==='1/2'",timeout=30000)
        # v100：状态条搬进弹层，位置只写「1/2」（不再有「列表 」前缀，也不看窄屏）
        print(ok(await pg.evaluate("getComputedStyle($('plNav')).display")!="none"), "播放列表弹层里显示 ⏮ 1/2 ⏭")
        now=await pg.evaluate("document.getElementById('plNow').textContent")
        print(ok(now=="1/2"), f"状态: {now}")

        # 1 秒音频放完 → 自动进第 2 首
        await pg.wait_for_function("()=>plIdx===1",timeout=30000)
        print(ok(True), "第 1 首放完自动进第 2 首")
        await pg.wait_for_function("()=>$('plNow').textContent==='2/2'",timeout=15000)
        print(ok(await pg.evaluate("document.getElementById('plNow').textContent")=="2/2"), "状态更新为 2/2")

        # 循环开：第 2 首放完回到第 1 首
        await pg.wait_for_function("()=>plIdx===0",timeout=30000)
        print(ok(True), "循环开：末尾回到第 1 首")

        # 每首后暂停
        await pg.evaluate("aud.pause();PL.pauseEach=true;savePL()")
        await pg.evaluate("plPlay(0,true)")
        await pg.wait_for_function("()=>plIdx===1",timeout=30000)
        await pg.wait_for_timeout(400)
        print(ok(await pg.evaluate("aud.paused")), "「每首后暂停」：进下一首后停住等按播放")

        # 上一首 / 下一首
        await pg.evaluate("$('plPrev').onclick()")
        await pg.wait_for_function("()=>plIdx===0",timeout=20000)
        print(ok(True), "⏮ 上一首")
        await pg.evaluate("$('plNext').onclick()")
        await pg.wait_for_function("()=>plIdx===1",timeout=20000)
        print(ok(True), "⏭ 下一首")

        # 退出播放列表
        # v98：✕（退出播放列表）从工具栏状态条搬进弹层头部，改名「退出播放」
        await pg.evaluate("$('plPopExit').onclick()")
        await pg.wait_for_timeout(200)
        print(ok(await pg.evaluate("!plOn") and await pg.evaluate("getComputedStyle($('plNav')).display")=="none"), "「退出播放」退出播放列表（弹层里那行导航一并收起）")

        # 音频缺失回退：把条目的 audioHash 改成不存在的
        await pg.evaluate("PL.items[0].audioHash='deadbeef';savePL()")
        await pg.evaluate("plPlay(0,false)")
        await pg.wait_for_function("()=>plIdx===0&&pdf!==null",timeout=30000)
        print(ok(await pg.evaluate("!!audUrl")), "指定音频不在本机时回退到可用音频")

        # 刷新后播放列表还在（存在 IndexedDB）
        await pg.reload()
        await pg.wait_for_function("()=>idb!==null&&PL.items.length===2",timeout=20000)
        print(ok(await pg.evaluate("PL.items.length")==2), "刷新后播放列表仍在")

        print("\npage errors:",errs or "(none)")
        assert not errs, errs
        await b.close()
asyncio.run(main())
