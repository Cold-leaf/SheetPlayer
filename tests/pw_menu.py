import asyncio, http.server, socketserver, threading, functools
from playwright.async_api import async_playwright
ROOT="/home/xiaoyuanzhu/my-life-db/data/assets"
PDF=ROOT+"/线谱合集/SK_斯卡布罗集市[线][TTBB+NA+WO].pdf"
H=functools.partial(http.server.SimpleHTTPRequestHandler,directory=ROOT+"/SheetPlayer")
socketserver.TCPServer.allow_reuse_address=True
srv=socketserver.TCPServer(("127.0.0.1",8766),H); threading.Thread(target=srv.serve_forever,daemon=True).start()
def ok(c): return "OK   " if c else "FAIL "

async def main():
    errs=[]
    async with async_playwright() as p:
        b=await p.chromium.launch(); pg=await b.new_page(viewport={"width":1280,"height":900})
        pg.on("pageerror",lambda e:errs.append(str(e)))
        await pg.goto("http://127.0.0.1:8766/player.html?direct=1")
        await pg.evaluate("localStorage.clear()"); await pg.reload()
        await pg.set_input_files("#fPdf",PDF)
        await pg.wait_for_function("()=>cvs[1]&&document.querySelector('.page[data-page=\"1\"]')?.dataset.done",timeout=40000)

        # --- 缩放不设限 ---
        lo=await pg.evaluate("+document.getElementById('zoom').min")
        hi=await pg.evaluate("+document.getElementById('zoom').max")
        print(ok(lo<=0.05 and hi>=10), f"滑条范围 {lo}–{hi}（旧的是 0.35–3）")
        # zoomAt 能超过 3、低于 0.35
        await pg.evaluate("zoomAt(6, 300, 300)"); await asyncio.sleep(0.6)
        print(ok(await pg.evaluate("zoom")==6), f"zoomAt 到 6x（旧上限 3）: {await pg.evaluate('zoom')}")
        # 超大缩放 canvas 封顶 4096，不爆
        await pg.evaluate("zoomAt(10, 0, 0)"); await asyncio.sleep(0.8)
        cw=await pg.evaluate("cvs[1].width"); ch=await pg.evaluate("cvs[1].height")
        print(ok(max(cw,ch)<=4096), f"10x 渲染封顶: canvas {cw}x{ch}（≤4096）")
        await pg.evaluate("zoomAt(0.05, 0, 0)"); await asyncio.sleep(0.6)
        print(ok(await pg.evaluate("zoom")==0.05), f"zoomAt 到 0.05x（旧下限 0.35）: {await pg.evaluate('zoom')}")
        # 还原
        # zoomAt(10,0,0) → zoomAt(0.05,0,0) 之后 wrap 停在 scrollLeft=5754，页盒跑到 x=-4612
        # （视口外）——后面点谱面就点了个空、M 一直是 0，「标小节仍可用」那条红在这，不是标小节坏了。
        # 缩放假在 0 点也未必回到原点，得显式收回并等重排落地
        await pg.evaluate("zoomAt(1.3,0,0);applyZoom();scrollHome()"); await asyncio.sleep(0.5)

        # --- 菜单 ---
        # v103：☰「菜单」键删了。它打开的是一份索引，而索引指向的分组就在左端一行里排着；
        # 它独有的第三处「切成演奏态」跟行尾的 #bPerf 只隔几像素。现在菜单名自己就是入口
# v106 又删掉了整个「帮助」菜单，剩四个：文件 / 编辑 / 视图 / 曲目
        print(ok(await pg.is_visible("#menu")==False), "菜单初始隐藏")
        await pg.click("#menubar .mb[data-menu=file]"); await asyncio.sleep(0.2)
        print(ok(await pg.is_visible("#menu")), "点菜单名打开那一组下拉")
        # 菜单里的控件在 DOM 里、事件仍绑定
        # bHelp 不在这个列表里：v97 把它连同安装/主题/构建号一起并进曲目库「管理」面板了
        # chkFollow 已不在这一组（v105 搬进「视图 → 显示」），仍在全页一份，下面单独查
        for iid in ["nextN","skipN","bSkip","bClr","off","shift","bShift","chkAlignY","chkSnapX","barWin","bExp","fMap"]:
            ex=await pg.evaluate(f"!!document.getElementById('{iid}')")
            if not ex: print("  MISSING", iid)
        # v101：菜单从一个"一屏装下全部设置"的抽屉拆成五个下拉（v102 又并掉一组），「命令类选中即关」。
        # #bClr 是命令（它写数据、且不可逆地清空时间点），所以点完菜单收起——
        # 原来的断言正好相反（那时候同一层里还装着十几个要连续调的旋钮）。
        # #bClr 住在「编辑」组里：一次只露一组，所以先换过去再点（否则它不可见、点不到）
        await pg.evaluate("document.querySelector('#menubar .mb[data-menu=edit]').click()"); await asyncio.sleep(0.2)
        await pg.evaluate("E=[{m:1,t:1,src:'tap'}];refresh()")
        await pg.click("#bClr"); await asyncio.sleep(0.2)
        print(ok(await pg.is_visible("#menu")==False), "命令类点完就收起（#bClr 清空时间点）")
        print(ok(await pg.evaluate("E.length")==0), "「清空时间」在菜单里照常工作")
        # ✓ 开关类相反：点完留在原地，否则看不见"点了一下变成什么"
        await pg.evaluate("document.querySelector('#menubar .mb[data-menu=view]').click()"); await asyncio.sleep(0.2)
        theme0=await pg.evaluate("document.documentElement.dataset.theme")
        await pg.click("#bTheme"); await asyncio.sleep(0.2)
        print(ok(await pg.is_visible("#menu")), "✓ 开关类不关菜单（#bTheme 主题）")
        print(ok(await pg.evaluate("document.documentElement.dataset.theme")!=theme0), "主题确实切了")
        await pg.evaluate("toggleTheme();1")   # 复位，后面的断言按夜晚主题来
        await asyncio.sleep(0.2)
        # 点菜单外关闭
        await pg.mouse.click(640, 850); await asyncio.sleep(0.2)
        print(ok(await pg.is_visible("#menu")==False), "点菜单外关闭")

        # 工具栏三段：演奏行 / 编辑行 / 状态行（见 pw_perf.py 的演奏态）
        # v101：工具栏四段——菜单栏 / 播放条 / 编辑行 / 状态栏
        rows=await pg.eval_on_selector_all("#bar .row","e=>e.map(r=>r.id)")
        print(ok(rows==["rowMenu","rowPlay","rowEdit","rowState"]), f"工具栏四段: {rows}")

        # 关键工作流仍可用：标小节 + 打时间 + 撤销 + 频谱
        await pg.select_option("#mode","mark")
        bb=await (await pg.query_selector('.page[data-page="1"]')).bounding_box()
        await pg.mouse.click(bb["x"]+bb["width"]*.3, bb["y"]+bb["height"]*.3)
        print(ok(await pg.evaluate("M.length")==1), "标小节仍可用")
        await pg.click("#bUndo"); await asyncio.sleep(0.2)
        print(ok(await pg.evaluate("M.length")==0), "撤销仍可用")
        # #bSpec 只在「打时间」档露面（player.html:4226），且切进这个档时频谱会自动展开——
        # 已经开着就别再点（那会把它收起）
        await pg.select_option("#mode","time"); await asyncio.sleep(0.2)
        if not await pg.is_visible("#specBox"): await pg.click("#bSpec")
        await asyncio.sleep(0.2)
        print(ok(await pg.is_visible("#specBox")), "频谱仍可用")

        print("\npage errors:",errs or "(none)")
        await b.close()
asyncio.run(main())
