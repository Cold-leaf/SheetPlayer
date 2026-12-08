import asyncio, http.server, socketserver, threading, functools
from playwright.async_api import async_playwright
ROOT="/home/xiaoyuanzhu/my-life-db/data/assets"
H=functools.partial(http.server.SimpleHTTPRequestHandler,directory=ROOT+"/SheetPlayer")
socketserver.TCPServer.allow_reuse_address=True
srv=socketserver.TCPServer(("127.0.0.1",8791),H); threading.Thread(target=srv.serve_forever,daemon=True).start()
def ok(c): return "OK   " if c else "FAIL "

async def main():
    errs=[]
    async with async_playwright() as p:
        b=await p.chromium.launch(); pg=await b.new_page(viewport={"width":1280,"height":900})
        pg.on("pageerror",lambda e:errs.append(str(e)))
        await pg.goto("http://127.0.0.1:8791/player.html?direct=1")
        await pg.evaluate("localStorage.clear()"); await pg.reload()
        await pg.wait_for_function("()=>idb!==null",timeout=15000)

        # --- 默认是夜晚，且色值跟改造前那套一模一样（白天主题必须一个像素都不影响默认值）---
        st=await pg.evaluate("""()=>({t:document.documentElement.dataset.theme,
            bg:getComputedStyle(document.body).backgroundColor,
            fg:getComputedStyle(document.body).color})""")
        print(ok(st["t"]=="dark"), f"默认主题: {st['t']}")
        print(ok(st["bg"]=="rgb(14, 17, 22)" and st["fg"]=="rgb(232, 235, 240)"),
              f"夜晚配色没变: bg={st['bg']} fg={st['fg']}")

        # --- 切到白天 ---
        await pg.click("#bTheme"); await pg.wait_for_timeout(300)
        lt=await pg.evaluate("""()=>({t:document.documentElement.dataset.theme,
            bg:getComputedStyle(document.body).backgroundColor,
            fg:getComputedStyle(document.body).color,
            meta:document.querySelector('meta[name=theme-color]').content,
            btn:$('bTheme').textContent})""")
        print(ok(lt["t"]=="light"), f"切到白天: {lt['t']}")
        print(ok(lt["bg"]=="rgb(247, 248, 250)"), f"白底: {lt['bg']}")
        print(ok(lt["fg"]=="rgb(26, 31, 38)"), f"深色字: {lt['fg']}")
        print(ok("白天" in lt["btn"]), f"按钮显示当前主题: «{lt['btn']}»")
        print(ok(lt["meta"]=="#f7f8fa"), f"theme-color 跟着换: {lt['meta']}")

        # --- 刷新后记住 ---
        await pg.reload(); await pg.wait_for_function("()=>idb!==null",timeout=15000)
        again=await pg.evaluate("document.documentElement.dataset.theme")
        print(ok(again=="light"), f"刷新后仍是白天: {again}")
        # 首屏就是白底，不是先黑后白（head 里那段在 body 渲染前就落上了）
        first=await pg.evaluate("getComputedStyle(document.body).backgroundColor")
        print(ok(first=="rgb(247, 248, 250)"), f"首屏直接是白底（不闪黑）: {first}")

        # --- 曲目库管理面板里也有一个，且跟菜单里那个同步 ---
        await pg.evaluate("showLib(true)"); await pg.wait_for_timeout(400)
        await pg.click("#libMore"); await pg.wait_for_timeout(300)
        lib=await pg.evaluate("({txt:$('libTheme').textContent,h:Math.round($('libTheme').getBoundingClientRect().height)})")
        print(ok("白天" in lib["txt"]), f"库里那份也显示当前主题: «{lib['txt']}»")
        print(ok(lib["h"]>=44), f"库里主题按钮触摸目标 {lib['h']}px")
        await pg.click("#libTheme"); await pg.wait_for_timeout(300)
        sync=await pg.evaluate("({t:document.documentElement.dataset.theme,m:$('bTheme').textContent})")
        print(ok(sync["t"]=="dark" and "夜晚" in sync["m"]),
              f"库里点一下两处一起回到夜晚: {sync['t']} / «{sync['m']}»")

        print("\npage errors:",errs or "(none)")
        await b.close()
asyncio.run(main())
