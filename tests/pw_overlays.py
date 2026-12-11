import asyncio, http.server, socketserver, threading, functools
from playwright.async_api import async_playwright
ROOT="/home/xiaoyuanzhu/my-life-db/data/assets"
H=functools.partial(http.server.SimpleHTTPRequestHandler,directory=ROOT+"/SheetPlayer")
socketserver.TCPServer.allow_reuse_address=True
srv=socketserver.TCPServer(("127.0.0.1",8770),H); threading.Thread(target=srv.serve_forever,daemon=True).start()
def ok(c): return "OK   " if c else "FAIL "
OVERLAYS=["help","instPop","davPop","gen","beatPanel","libPop","plPop","loopPop","panel",
          "choiceDialog","dlg","dlgMode","dlgPick","dlgProj","menu"]

async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch()
        pg=await b.new_page(viewport={"width":1200,"height":900})
        await pg.goto("http://127.0.0.1:8770/player.html")
        await pg.wait_for_timeout(1800)

        # ① 每个浮层都必须是 body 的直接孩子。
        #    这一条曾经不成立：#lib 少一个闭合，浏览器把 #libPop / #help / #instPop /
        #    #davPop / #gen / #beatPanel 全挂进 #lib，而 #lib 默认 display:none ——
        #    弹层设成 flex 也一个像素不显示，同时整页已 inert，看着就是"点了没反应、然后卡住"
        parents=await pg.evaluate("(ids)=>Object.fromEntries(ids.map(i=>[i,$(i).parentElement.tagName]))", OVERLAYS)
        bad={k:v for k,v in parents.items() if v!="BODY"}
        print(ok(not bad), f"十几个浮层都是 body 的直接孩子（越界的：{bad or '无'}）")

        # ② 兜底：就算结构再被打乱（手写 HTML 难免），打开弹层之前也会被挪回 body
        adopted=await pg.evaluate("""()=>{
            const el=$('help'); const holder=document.createElement('div');
            holder.id='tmpHolder'; document.body.appendChild(holder); holder.appendChild(el);
            const movedInto=el.parentElement.id;
            showModal('help'); hideModal('help');
            return {movedInto,after:el.parentElement.tagName}}""")
        print(ok(adopted["movedInto"]=="tmpHolder" and adopted["after"]=="BODY"),
              f"结构被打乱时 showModal 会把浮层挪回 body（先在 {adopted['movedInto']}，之后 {adopted['after']}）")
        await pg.evaluate("if($('tmpHolder'))$('tmpHolder').remove()")

        # ③ 库关着的时候，帮助 / 安装 / ownCloud / 生成 四个弹层都真的打得开
        #    （以前这一档正是"点了没反应"的那种情形：从菜单进，库是关着的）
        await pg.evaluate("showLib(false)")
        await pg.wait_for_timeout(200)
        for js_,id_ in [("toggleHelp(true)","help"),("showModal('instPop')","instPop"),
                        ("showModal('gen')","gen"),("davOpen()","davPop")]:
            await pg.evaluate(js_)
            await pg.wait_for_timeout(400)
            st=await pg.evaluate("""(id)=>{const el=$(id),r=el.getBoundingClientRect();
                return {disp:getComputedStyle(el).display,w:Math.round(r.width),top:topModal()?.id}}""", id_)
            print(ok(st["disp"]!="none" and st["w"]>200 and st["top"]==id_),
                  f"库关着时 {id_} 打得开：{st}")
            await pg.evaluate("(id)=>hideModal(id)" if id_!="help" else "toggleHelp(false)", id_)
            await pg.wait_for_timeout(200)

        # ④ 「曲目 → 音频 ▾ → 从 ownCloud 添加音频」这一整条路走得通。
        #    这是用户报的那一条：点了没反应。它串了三层（菜单 → 选择弹层 → dav 面板），
        #    任何一层被困住都表现为"点了没反应"
        await pg.evaluate("""()=>{
            track={id:'t',name:'测试曲',sheets:[{id:'default',name:'谱面'}],
                   audios:[{id:'a1',hash:'h1',name:'测试.mp3',mode:'标准'}],modes:{}};
            pid='t';track.lastAudio='h1';showLib(true);syncAudSel()}""")
        await pg.wait_for_timeout(300)
        await pg.evaluate("showLib(false);document.querySelector('#menubar .mb[data-menu=play]').click()")
        await pg.wait_for_timeout(300)
        await pg.click("#pickAudio")
        await pg.wait_for_timeout(400)
        print(ok(await pg.evaluate("getComputedStyle($('choiceDialog')).display")=="flex"),
              "「曲目 → 音频 ▾」打开了选择弹层")
        clicked=await pg.evaluate("""()=>{
            const btn=[...$('choiceItems').querySelectorAll('button')]
              .find(x=>x.textContent.includes('ownCloud'));
            if(!btn)return 'missing'; btn.click(); return 'ok'}""")
        await pg.wait_for_timeout(900)
        st=await pg.evaluate("""()=>({choice:getComputedStyle($('choiceDialog')).display,
            dav:getComputedStyle($('davPop')).display,
            w:Math.round($('davPop').getBoundingClientRect().width),top:topModal()?.id})""")
        print(ok(clicked=="ok" and st["dav"]=="flex" and st["choice"]=="none" and st["w"]>200),
              f"「＋ 从 ownCloud 添加音频…」真的打开了面板：{st}")
        await pg.evaluate("hideModal('davPop')")

        await b.close()
asyncio.run(main())
