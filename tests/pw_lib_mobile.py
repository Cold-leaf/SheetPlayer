# 手机端曲目库：两列小卡 / 整卡可点 / ⋯ 菜单 / 底部「正在播放」条 / 右上角「回到谱面」。
#
# 起因：一屏只有 2.8 首（卡片 232px：两行标题 36 + 统计 15 + 时间戳 15 + 按钮 44 + 导出 44 +
# 内边距 32 + 5 段 gap 50），歌一多就翻不动。窄屏改成两列小卡后一屏 14 首。
#
# v96 起桌面也是同一套小卡（用户要求「电脑端也做成手机端一样的卡片形式」），卡片从 232px
# 降到 ~170px（触屏 44px 按钮下），区别只剩两处：桌面把五个动作排在卡底、「导出本曲标注」
# 是卡面上一行小字链接，不靠 ⋯；手机仍只露一个 ⋯。所以下面 834px 那条断言的判据从
# 「桌面板式完全没变」改成「桌面仍是卡面直出、不用 ⋯，但卡片同样是小卡」。
import asyncio, http.server, socketserver, threading, functools
from playwright.async_api import async_playwright
ROOT="/home/xiaoyuanzhu/my-life-db/data/assets"
PDF=ROOT+"/线谱合集/SK_斯卡布罗集市[线][TTBB+NA+WO].pdf"
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*a): pass
H=functools.partial(Quiet,directory=ROOT+"/SheetPlayer")
socketserver.TCPServer.allow_reuse_address=True
srv=socketserver.TCPServer(("127.0.0.1",8894),H); threading.Thread(target=srv.serve_forever,daemon=True).start()
URL="http://127.0.0.1:8894/player.html"
def ok(c): return "OK   " if c else "FAIL "

async def main():
    errs=[]
    async with async_playwright() as p:
        b=await p.chromium.launch()
        pg=await b.new_page(viewport={"width":390,"height":844},has_touch=True,device_scale_factor=2)
        pg.on("pageerror",lambda e:errs.append(str(e)))
        await pg.goto(URL)
        await pg.wait_for_function("()=>idb!==null",timeout=15000)
        await pg.wait_for_function("()=>$('lib').style.display==='flex'",timeout=15000)

        # --- 0. 冷启动没开过曲目：右上角那个键要收起来 ---
        # 原来写死成 ✕，点下去 #lib 直接 display:none，而曲库界面下 #bar 是 display:none，
        # 屏上连一个能点的东西都不剩（只剩 ▲ 和底部播放条），只能靠系统返回键捞回来
        st=await pg.evaluate("()=>{const b=$('libClose');return {txt:b.textContent.trim(),disp:getComputedStyle(b).display}}")
        print(ok(st["disp"]=="none"), f"没有谱面时「回到谱面」收起: {st}")
        n=await pg.evaluate("()=>{showLib(false);const k=document.querySelectorAll('.page').length;showLib(true);return k}")
        print(ok(n==0), f"空库时屏上没有谱面画布（{n} 个 .page），所以那个键本来也无处可去")

        # --- 1. 建一个项目、导入谱子，回库看版式 ---
        await pg.click("#libNew")
        await pg.wait_for_selector("#dlg",state="visible")
        await pg.fill("#dlgInp","触屏测试曲"); await pg.click("#dlgOk")
        await pg.wait_for_function("()=>document.querySelectorAll('.libCard').length===1",timeout=8000)
        card=pg.locator(".libCard",has_text="触屏测试曲").first
        await card.locator("button.open").click()          # 空项目 → 先问来源
        async with pg.expect_file_chooser() as fc:
            await pg.click("#dlgPickBtns button >> nth=0")
        await (await fc.value).set_files(PDF)
        await pg.wait_for_function("()=>$('lib').style.display==='none'",timeout=40000)
        await pg.wait_for_function("()=>document.querySelector('.page[data-page=\"1\"]')?.dataset.done",timeout=40000)
        # 进了谱面之后它才该露面
        st=await pg.evaluate("()=>{const b=$('libClose');return {txt:b.textContent.trim(),disp:getComputedStyle(b).display}}")
        print(ok(st["disp"]!="none" and "回到谱面" in st["txt"]), f"开着谱面时露出「▸ 回到谱面」: {st}")
        await pg.evaluate("$('bLib').onclick()")
        await pg.wait_for_function("()=>$('lib').style.display==='flex'",timeout=10000)
        await pg.wait_for_timeout(500)

        lay=await pg.evaluate("""()=>{const c=document.querySelector('.libCard');
          const l=$('libList');
          return {cols:getComputedStyle(l).gridTemplateColumns.split(' ').filter(Boolean).length,
                  w:Math.round(c.getBoundingClientRect().width),
                  h:Math.round(c.getBoundingClientRect().height)}}""")
        print(ok(lay["cols"]==2), f"390px 两列（卡片 {lay['w']}px 宽）")
        print(ok(lay["h"]<=125), f"卡片压到 {lay['h']}px（旧版 232px，一屏 2.8 首）")

        # 小字全都露出来：时间戳行原来窄屏是 display:none，统计行被省略号截一半。
        # 现在两行折完就停（line-clamp:2），高度由 grid-auto-rows 统一，不再各长各样
        small=await pg.evaluate("""()=>{const c=document.querySelector('.libCard');
          const g=s=>{const e=c.querySelector(s);if(!e)return null;
            const cs=getComputedStyle(e);
            return {disp:cs.display,h:Math.round(e.getBoundingClientRect().height),
                    cut:e.scrollHeight>e.clientHeight+2}};
          return {meta:g('.meta'),upd:g('.updateTimes'),tags:g('.nm .tags')}}""")
        print(ok(small["upd"] and small["upd"]["disp"]!="none" and small["upd"]["h"]>0),
              f"时间戳行在窄屏也露出来（原来 display:none）: {small['upd']}")
        print(ok(not small["meta"]["cut"] and not (small["upd"] or {}).get("cut")),
              f"统计行与时间戳行都没被裁掉一半: 统计{small['meta']} 时间{small['upd']}")

        # ⋯ 画出来的框必须整个待在第一行曲名里：落到第二行就会盖住
        #「已标 N 小节 …」那行小字（用户报的就是这个遮挡）
        box=await pg.evaluate("""()=>{const c=document.querySelector('.libCard');
          const d=c.querySelector('.dots'),r=c.getBoundingClientRect();
          const b=d.getBoundingClientRect(),pb=getComputedStyle(d,'::before');
          const fh=parseFloat(pb.height)+2*parseFloat(pb.borderTopWidth);
          const ft=b.top-r.top,fb=ft+fh;
          const t=c.querySelector('.nm .t').getBoundingClientRect();
          const m=c.querySelector('.meta').getBoundingClientRect();
          return {ft:Math.round(ft),fb:Math.round(fb),
                  titleTop:Math.round(t.top-r.top),metaTop:Math.round(m.top-r.top)}}""")
        print(ok(box["fb"]<=box["metaTop"]),
              f"⋯ 的框没压到统计行（框 {box['ft']}..{box['fb']}，统计行从 {box['metaTop']} 开始）")
        # 框只有 22px、第一行曲名 18px，二者差 2px，不可能整块塞进行盒里；
        # 判据取「框的中心落在第一行曲名里」——那才是"跟曲名同排"的意思
        print(ok(abs((box["ft"]+box["fb"])/2-(box["titleTop"]+9))<=9),
              f"⋯ 的框与第一行曲名同排（框 {box['ft']}..{box['fb']} 中心 {(box['ft']+box['fb'])/2:.1f}，"
              f"标题行 {box['titleTop']}..{box['titleTop']+18}）")

        # 五个动作一个没少，但只露一个 ⋯；「打开」摊成整张卡的透明热区
        # 覆盖判定给 2px 容差：卡片有 1px 边框，absolute inset:0 盖的是卡片自己的盒子
        acts=await pg.evaluate("""()=>{const c=document.querySelector('.libCard');
          const bs=[...c.querySelectorAll('.acts button')];
          const o=c.querySelector('.open'),o2=o.getBoundingClientRect(),cr=c.getBoundingClientRect();
          const d=c.querySelector('.dots'),dr=d.getBoundingClientRect();
          const dv=getComputedStyle(d,'::before'); // 画出来的框，不是 44×44 的命中盒
          return {n:bs.length,
                  hidden:bs.filter(x=>getComputedStyle(x).display==='none').map(x=>x.className),
                  openOpacity:getComputedStyle(o).opacity,
                  covers:Math.abs(o2.width-cr.width)<=2&&Math.abs(o2.height-cr.height)<=2,
                  dots:[Math.round(dr.width),Math.round(dr.height)],
                  dotsDisp:getComputedStyle(d).display,
                  dotsDrawn:[parseFloat(dv.width),parseFloat(dv.height)],
                  dotsFont:parseFloat(getComputedStyle(d).fontSize),
                  dotsBg:dv.backgroundColor, dotsBorder:dv.borderWidth,
                  titleFont:parseFloat(getComputedStyle(c.querySelector('.nm .t')).fontSize)}}""")
        print(ok(acts["n"]==5 and sorted(acts["hidden"])==sorted(["del","pladd","ren","repl"])),
              f"五个按钮都在，四个收进 ⋯（藏起来的: {acts['hidden']}）")
        print(ok(acts["openOpacity"]=="0" and acts["covers"]),
              f"「打开」变成透明热区、铺满整张卡（opacity={acts['openOpacity']}，覆盖={acts['covers']}）")
        print(ok(acts["dots"]==[44,44] and acts["dotsDisp"]!="none"),
              f"⋯ 的可点盒子仍是 {acts['dots'][0]}×{acts['dots'][1]}（44px 下限是硬的）")
        # 用户要的是「跟曲名的一个字差不多大」：画出来的框 22px 上下、圆心，
        # 不是原来那个占满 44px 的大方块。文字（三个点）也必须真的画出来——
        # ::before 若没挪到 z-index:-1，会把字整个埋掉（实测踩过）
        print(ok(acts["dotsDrawn"][0]<=acts["titleFont"]*1.6 and acts["dotsDrawn"][0]>=14
                 and acts["dotsBg"]!="rgba(0, 0, 0, 0)" and acts["dotsBorder"]!="0px"),
              f"⋯ 画出来的框只有 {acts['dotsDrawn'][0]}×{acts['dotsDrawn'][1]}px（曲名 {acts['titleFont']}px 一个字），有底有边")
        dotsTxt=await pg.evaluate("()=>document.querySelector('.libCard .dots').textContent.trim()")
        print(ok(dotsTxt=="⋯"), f"框里那三个点仍然看得见（DOM 文本 {dotsTxt!r}，靠 z-index:-1 才没被盖住）")

        # 命中归属：点名字落在热区上，点 ⋯ 落在 ⋯ 上
        hit=await pg.evaluate("""()=>{const c=document.querySelector('.libCard');
          const at=(el,dx,dy)=>{const r=el.getBoundingClientRect();
            const t=document.elementFromPoint(r.left+dx,r.top+dy);return t?t.className+'/'+t.tagName:''};
          return {name:at(c.querySelector('.nm .t'),8,6),dots:at(c.querySelector('.dots'),20,20)}}""")
        print(ok("open" in hit["name"]), f"点曲名落到的就是透明热区: {hit['name']}")
        print(ok("dots" in hit["dots"]), f"点 ⋯ 落在 ⋯ 自己身上（不被热区吃掉）: {hit['dots']}")

        # --- 2. ⋯ 菜单：五项 + 导出 + 改名/删除，全 ≥44 高、不出屏 ---
        await pg.click(".libCard .dots")
        await pg.wait_for_timeout(250)
        menu=await pg.evaluate("""()=>{const p=$('libPop'),r=p.getBoundingClientRect();
          const bs=[...p.querySelectorAll('button')];
          return {disp:getComputedStyle(p).display,
                  items:bs.map(x=>x.textContent),
                  minH:Math.min(...bs.map(x=>Math.round(x.getBoundingClientRect().height))),
                  inView:r.left>=0&&r.right<=innerWidth&&r.top>=0&&r.bottom<=innerHeight,
                  aria:document.querySelector('.libCard .dots').getAttribute('aria-expanded')}}""")
        print(ok(menu["disp"]=="flex" and len(menu["items"])==6 and menu["minH"]>=44 and menu["inView"]),
              f"⋯ 菜单 {len(menu['items'])} 项、每项 ≥{menu['minH']}px、整块在屏内: {menu['items']}")
        print(ok(menu["aria"]=="true"), "展开时 aria-expanded=true")

        # 点外面只关菜单，不顺手把那一首打开
        before=await pg.evaluate("()=>$('lib').style.display")
        await pg.mouse.click(200,700)          # 卡片下方空白
        await pg.wait_for_timeout(250)
        after=await pg.evaluate("()=>({pop:getComputedStyle($('libPop')).display,lib:$('lib').style.display})")
        print(ok(after["pop"]=="none" and after["lib"]==before),
              f"点外面只收起菜单、不触发卡片: 菜单={after['pop']} 库={after['lib']}")

        # 菜单里的动作真的生效：「加入播放列表」
        await pg.evaluate("()=>{PL.items.length&&(PL.items=[]);savePL();syncPL()}")
        await pg.click(".libCard .dots")
        await pg.wait_for_timeout(200)
        await pg.click("#libPop button:has-text('加入播放列表')")
        await pg.wait_for_timeout(400)
        npl=await pg.evaluate("()=>PL.items.length")
        print(ok(npl==1), f"⋯ 里「加入播放列表」真的加进去（列表 {npl} 首）")

        # --- 3. 整卡可点：点曲名就进这一首 ---
        # 只验「点下去有没有调 openTrack」：这一页没有真的 PDF，走完 openTrack 会停在
        # 「这份谱子不在本机」那一层，靠 $('lib') 的显隐判断不了。桩掉它，看参数
        await pg.evaluate("()=>{window.__opened=null;window.__want=pid;window.__realOpen=openTrack;"
                          "openTrack=id=>{window.__opened=id;return Promise.resolve()}}")
        await pg.evaluate("()=>{const r=document.querySelector('.libCard .nm .t').getBoundingClientRect();window.__pt=[r.left+8,r.top+6]}")
        pt=await pg.evaluate("()=>window.__pt")
        await pg.mouse.click(pt[0],pt[1])
        await pg.wait_for_timeout(400)
        opened=await pg.evaluate("()=>({got:window.__opened,want:window.__want})")
        print(ok(opened["got"]=="p" and opened["got"]==opened["want"]),
              f"点曲名（即整卡）直接打开这一首（openTrack 收到 {opened['got']}，就是当前项目）")
        await pg.evaluate("()=>{openTrack=window.__realOpen}")

        # --- 4. 曲库里的播放面：胶囊顶上来，不再另造一条播放条 ---
        # v101：原来底部那条 #libNow 删掉了。曲库一盖上来工具栏是 display:none、
        # 胶囊又被 #lib 压住，所以播放/上一首/下一首确实没有入口——但补法不是再画一条，
        # 而是把胶囊抬到 #lib 上面（body.libopen.hasplay #reh{z-index:41}）。
        # 一份控件一处实现：另造一条就得再同步一次"在放什么、放到哪、按下去会怎样"。
        st=await pg.evaluate("""()=>({cls:document.body.className,reh:getComputedStyle($('reh')).display})""")
        print(ok("hasplay" not in st["cls"] and st["reh"]=="none"),
              f"没载音频时胶囊不顶上来（body: {st['cls']}）")
        # 伪造一个已载入的音频：只校验版式与联动，不依赖真实解码
        await pg.evaluate("""()=>{
          const b=new Blob([new Uint8Array([1])],{type:'audio/mpeg'});
          aud.src=URL.createObjectURL(b);
          PL={items:[{pid:pid,audioHash:'x'}],loop:true,pauseEach:false};plOn=true;plIdx=0;
          savePL();drawLib();syncPL();syncReh();
        }""")
        await pg.wait_for_timeout(600)
        bar=await pg.evaluate("""()=>{const b=$('reh'),r=b.getBoundingClientRect();
          const bs=[...b.querySelectorAll('button')].map(x=>{const q=x.getBoundingClientRect();
            return {id:x.id,w:Math.round(q.width),h:Math.round(q.height),label:x.getAttribute('aria-label')}});
          return {disp:getComputedStyle(b).display,z:getComputedStyle(b).zIndex,
                  h:Math.round(r.height),
                  name:$('rehLblTxt').textContent,tip:$('rehLbl').title,
                  up:$('rehUp').getAttribute('aria-label'),
                  pad:getComputedStyle($('libBox')).paddingBottom,
                  bs:bs,
                  playing:document.querySelectorAll('.libCard.playing').length,
                  closeDisp:getComputedStyle($('libClose')).display}}""")
        print(ok(bar["disp"]=="flex" and bar["h"]<=70),
              f"载着音频时胶囊顶上来（高 {bar['h']}px，z={bar['z']}）")
        print(ok(all(x["w"]>=44 and x["h"]>=44 for x in bar["bs"])),
              f"胶囊上的控件都不小于 44: {[(x['id'],x['w'],x['h']) for x in bar['bs']]}")
        print(ok(bar["name"].startswith("触屏测试曲")),
              f"胶囊上写的是曲名: 「{bar['name']}」")
        print(ok(bar["up"]=="回到谱面"),
              f"胶囊那个 ⌃ 在曲库里改成「回谱面」（展开工具栏在这里没有意义）: 「{bar['up']}」")
        print(ok(bar["pad"]=="96px"),
              f"最后一行卡片给胶囊留出高度: padding-bottom={bar['pad']}")
        print(ok(bar["playing"]==1), f"正在播的那张卡挂了 .playing 标记（{bar['playing']} 张）")

        # --- 4b. 名字只留曲名 ---
        # 「XH_雪花的快乐[线][SATB+NA+Pn]」这种文件名铺上去，前面的来源前缀和后面的
        # 方括号全是废话，200px 的胶囊里只剩「XH_雪花的快…」。四处铺曲名的地方统一走
        # trackTitle（卡片 / 选择弹层 / 悬浮胶囊 / 底条 / 工具栏），完整名留在 title 里
        nm=await pg.evaluate("""()=>{
          const t='XH_雪花的快乐[线][SATB+NA+Pn]';
          return {t1:trackTitle(t), t2:trackTitle('牵手'), t3:trackTitle('四海[线]'),
                  a1:shortAudioName({name:t},{name:t+'_钢琴版.mp3',mode:'标准'}),
                  a2:shortAudioName({name:'牵手'},{name:'牵手_伴奏.mp3',mode:'标准'}),
                  a3:shortAudioName(null,{name:'ZS_在水一方[线][SATB+NA+Pn].mp3'})}}""")
        print(ok(nm["t1"]=="雪花的快乐" and nm["t2"]=="牵手" and nm["t3"]=="四海"),
              f"曲名只留曲名: {nm['t1']} / {nm['t2']} / {nm['t3']}")
        print(ok(nm["a1"]=="钢琴版" and nm["a2"]=="伴奏" and nm["a3"]=="在水一方"),
              f"音频名剪掉重复曲名: {nm['a1']} / {nm['a2']} / {nm['a3']}")

        # 悬浮胶囊（谱面态那个）同样只铺曲名——原来它是全串，用户看到「XH_雪花的快…」
        lbl=await pg.evaluate("""()=>{const keep=track;
          track={name:'XH_雪花的快乐[线][SATB+NA+Pn]',audios:[]};syncReh();
          const r={txt:$('rehLblTxt').textContent,title:$('rehLbl').title};
          track=keep;syncReh();return r}""")
        print(ok(lbl["txt"].startswith("雪花的快乐") and "XH_" not in lbl["txt"]),
              f"悬浮胶囊只铺曲名: 「{lbl['txt']}」")
        print(ok("XH_雪花的快乐" in lbl["title"]),
              f"完整曲名留在 title 里，鼠标停一下还看得到: 「{lbl['title']}」")

        # --- 4c. 清空播放器不许冒红字 ---
        # 旧代码用 aud.src='' 清源：空串会被按文档 URL 解析（aud.src 读回来是 player.html
        # 自己、非空为真），浏览器还会真去加载一次、失败、抛 MediaError 4，于是每次
        # 换音频 / 打开曲目都弹一条「这个音频文件打不开（可能损坏或格式不支持）」——
        # 而文件本身好好的（m4a 就是这样报的）。现在统一走 clearAudSrc()：摘属性、不赋值
        off=await pg.evaluate("""()=>{const m=$('msg');
          msg('占位',0);                       // 先确保提示区是活的，下面读到的变化才算数
          window.__msgErr=null;
          const real=msg;msg=function(s,e){if(e)window.__msgErr=s;return real.apply(this,arguments)};
          clearAudSrc();
          return {attr:aud.getAttribute('src'),src:aud.src,truthy:!!aud.src}}""")
        await pg.wait_for_timeout(800)
        err=await pg.evaluate("()=>({e:window.__msgErr,msg:$('msg').textContent,cls:$('msg').className})")
        print(ok(off["attr"] is None and off["src"]=="" and not off["truthy"]),
              f"清空播放器后 aud.src 是空串、属性被摘掉: {off}")
        print(ok(err["e"] is None and err["cls"]!="err"),
              f"清空播放器不冒红字（原来每次换音频都弹「这个音频文件打不开」）: {err}")

        # 最后一行卡片不能被底条压住：滚到底看间隙
        await pg.evaluate("()=>{$('lib').scrollTop=$('lib').scrollHeight}")
        await pg.wait_for_timeout(400)
        gap=await pg.evaluate("""()=>{const cs=[...document.querySelectorAll('.libCard')];
          const last=cs[cs.length-1].getBoundingClientRect();
          return Math.round($('reh').getBoundingClientRect().top-last.bottom)}""")
        print(ok(gap>=0), f"滚到底时最后一行卡片与底条不重叠（留 {gap}px）")

        # --- 5. 平板/桌面也是同一套小卡（v108 起连「五个按钮排一行」那套也没了）---
        # v96 只是把尺寸收小、按钮仍留在卡底；v108 把桌面也换成手机那套：
        # 卡面只剩一个 ⋯，五个动作 + 导出全进它肚子里。所以这里判的是「跟手机一模一样」，
        # 而不是「桌面不该跟着变」——那条例已经作废了。
        await pg.evaluate("()=>{aud.removeAttribute('src');aud.load();plOn=false;syncReh()}")
        await pg.set_viewport_size({"width":834,"height":1194}); await pg.wait_for_timeout(500)
        ipad=await pg.evaluate("""()=>{const c=document.querySelector('.libCard');
          const bs=[...c.querySelectorAll('.acts button')];
          const o=c.querySelector('.open'),o2=o.getBoundingClientRect(),cr=c.getBoundingClientRect();
          return {cols:getComputedStyle($('libList')).gridTemplateColumns.split(' ').filter(Boolean).length,
                  n:bs.length,
                  hidden:bs.filter(x=>getComputedStyle(x).display==='none').map(x=>x.className),
                  dots:getComputedStyle(c.querySelector('.dots')).display,
                  share:getComputedStyle(c.querySelector('.libShare')).display,
                  covers:Math.abs(o2.width-cr.width)<=2&&Math.abs(o2.height-cr.height)<=2,
                  h:Math.round(cr.height)}}""")
        print(ok(ipad["cols"]==2 and ipad["n"]==5
                 and sorted(ipad["hidden"])==sorted(["del","pladd","ren","repl"])),
              f"834px（iPad 竖屏）：两列、五个动作仍在 DOM 里、四个收进 ⋯（{ipad['hidden']}）")
        # 桌面不再是「五个按钮排一行 + 导出露在卡面」那套，而是跟手机同一套：
        # 卡面只有 ⋯、导出也在 ⋯ 里。钉的是这三条，不是像素
        print(ok(ipad["dots"]=="flex" and ipad["share"]=="none" and ipad["covers"]),
              f"834px 也是小卡（{ipad['h']}px）：卡面只剩 ⋯、导出进 ⋯、「打开」是整卡热区")

        # --- 6. 「选择曲目」弹层只显示曲名 ---
        # 库里 12 首有 10 首叫「XX_曲名[线][SATB+T+Pn]标注」。整串铺在按钮上，
        # 曲名只占中间一小截，得先跳过前缀和方括号才找得到歌
        # 再造几条「文件名那套约定」的项目：这个测试原来只有一条「触屏测试曲」，
        # 名字干净得像手写的，看不出拆不拆的区别
        await pg.evaluate("""async()=>{
          for(const [i,nm] of ['TQ_弹起我心爱的土琵琶[线][TTBB+T+Pn][刘燕平]',
                               'ZS_在水一方[线][SATB+NA+Pn][金巍].pdf',
                               'SH_松花江上[线][SATB+T+Pn]标注.pdf'].entries()){
            const p={id:'px'+i,name:nm,audios:[],updatedAt:Date.now()-i*1000,
                     mediaUpdatedAt:Date.now(),pdf:{hash:'hx'+i,bytes:9},
                     sheets:[{id:'default',name:'默认',pdf:{hash:'hx'+i,bytes:9},pdfHistory:[]}],lastSheet:'default'};
            await idbPut(idb,'projects',p);
          }
          drawLib();
        }""")
        # syncTrackSel 是 async（要 await 取项目名才填 options），不等它填完就开弹层
        # 只能看到「＋ 从本机导入谱子…」这两项，拆名的断言会假红
        await pg.evaluate("""async()=>{showLib(false);document.body.classList.remove('hidebar');
          pdfName='牵手.pdf';await syncTrackSel();openChoice('trackSel','曲目')}""")
        await pg.wait_for_selector("#choiceDialog",state="visible")
        await pg.wait_for_timeout(300)
        pick=await pg.evaluate("""()=>{const bs=[...document.querySelectorAll('#choiceItems button')];
          return {items:bs.map(b=>b.textContent),n:bs.length}}""")
        names=[t for t in pick["items"] if not t.startswith("＋")]
        print(ok("弹起我心爱的土琵琶" in names and "在水一方" in names and "松花江上" in names),
              f"选择曲目只留曲名（「TQ_弹起我心爱的土琵琶[线][TTBB+T+Pn][刘燕平]」→「弹起我心爱的土琵琶」）: {names}")
        print(ok(not any("[" in t or "_" in t for t in names)),
              "既没有 [线][TTBB+T+Pn] 这类标记，也没有 ZS_/TQ_/SH_ 这类来源前缀")
        print(ok(all(t.startswith("＋") for t in pick["items"] if t not in names)),
              "两个导入入口仍是原文案（没有方括号，拆不出也拆不坏）")
        # 音频选择不做这套拆解：音频名不是那套文件名约定，剪了只会白丢字
        # hash 也不能写成 '__xxx'：openChoice 认定「当前」时会跳过 __ 开头的那几项
        # （那是「＋ 添加音频…」这类动作项），打成 __ 就永远没有 ✓，断言会假红
        aud=await pg.evaluate("""()=>{hideModal('choiceDialog');
          track={id:pid,name:'ZS_在水一方[线][SATB+NA+Pn].pdf',
                 audios:[{hash:'zz1',name:'ZS_在水一方_钢琴版.mp3',mode:'标准'}],lastAudio:'zz1'};
          activeMode='标准';syncAudSel();openChoice('audSel','音频');
          const r=[...document.querySelectorAll('#choiceItems button')].map(b=>b.textContent);
          hideModal('choiceDialog');return r}""")
        print(ok("✓ ZS_在水一方_钢琴版.mp3" in aud),
              f"音频名保持原样（不是曲名那套约定，不该跟着剪）: {aud}")

        # --- 7. 卡片高度统一 ---
        # 原来参差来自两处：有第二份谱面的卡多一行 36px 的谱面选择器；曲名一行的卡比
        # 两行的矮 19px。用户要的是"统一标准化"，所以谱面选择器收成 20px 小胶囊，
        # 行高交给 #libList 的 grid-auto-rows:1fr（整张网格所有行等高，不只是同一行）
        await pg.evaluate("()=>{showLib(true);hideModal('choiceDialog')}")
        await pg.set_viewport_size({"width":390,"height":844}); await pg.wait_for_timeout(500)
        uni=await pg.evaluate("""()=>{const cs=[...document.querySelectorAll('.libCard')];
          const hs=cs.map(c=>Math.round(c.getBoundingClientRect().height));
          const sh=[...document.querySelectorAll('.libCard .libSheet')];
          return {n:cs.length,hs:hs,uniq:[...new Set(hs)],
                  sheets:sh.map(x=>Math.round(x.getBoundingClientRect().height)),
                  rows:getComputedStyle($('libList')).gridAutoRows}}""")
        print(ok(len(uni["uniq"])==1),
              f"{uni['n']} 张卡高度全部相同: {uni['hs']}（grid-auto-rows={uni['rows']}）")
        print(ok(not uni["sheets"] or all(h<=24 for h in uni["sheets"])),
              f"谱面选择器收成一行小胶囊、不再单独占一行: {uni['sheets']}")

        print("\npage errors:",errs or "(none)")
        await b.close()
asyncio.run(main())
