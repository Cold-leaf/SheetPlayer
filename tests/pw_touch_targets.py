# 触控目标：粗指针设备上每个可点控件的命中区都要 ≥44×44，且相邻命中区不许交叠。
#
# 两个容易搞错的点，这里各有一条断言盯着：
#   1. 尺寸查询用 (pointer:coarse),(any-pointer:coarse) —— 二合一笔记本插着鼠标时
#      pointer 是 fine，但手指点下去还是需要大目标。
#   2. 版式查询只能用 (pointer:coarse) —— 否则触屏笔记本会被当成手机排版。
# Playwright 的 has_touch 会把 pointer 和 any-pointer 一起置成 coarse，模拟不出
# 「主指针 fine + 有触屏」那种组合，所以第 1 条额外用样式表结构断言兜底。
import asyncio, http.server, socketserver, threading, functools
from playwright.async_api import async_playwright
ROOT="/home/xiaoyuanzhu/my-life-db/data/assets"
PDF=ROOT+"/线谱合集/SK_斯卡布罗集市[线][TTBB+NA+WO].pdf"
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*a): pass
H=functools.partial(Quiet,directory=ROOT+"/SheetPlayer")
socketserver.TCPServer.allow_reuse_address=True
srv=socketserver.TCPServer(("127.0.0.1",8821),H); threading.Thread(target=srv.serve_forever,daemon=True).start()
def ok(c): return "OK   " if c else "FAIL "

MIN=44
# 每个面板：(名字, 面板根选择器, 根内的可点控件)
PANELS=[
  ("工具栏",   "#bar",     "button,label,select,input[type=checkbox]"),
  ("菜单",     "#menu",    "button,.mbtn,input,select,label"),
  ("播放列表", "#plPop",   "#plPopHd button,#plPopHd label,.plRow button,.plRow select"),
  ("曲目库",   "#lib",       "#libHd button,#libManage button,#libManage label.libBtn,#libTools button,#libTools input,.libCard button"),
  ("生成面板", "#gen",     "button,input,select,label"),
  ("频谱头",   "#specHdr", "button,input,select,label"),
  ("ownCloud", "#davPop",  "#davHd button,#davCfgBox button,#davCfgBox input,#davCfgBox select"),
  ("标记面板", "#panel",   "button,input"),
  ("对话框",   "#dlg",     "button,input"),
  ("模式对话框","#dlgMode","button,input,select"),
  ("安装卡片", "#instPop", "button"),
  ("选项目弹窗","#dlgProj","button,input,.pjRow"),
  # 播放列表面板单独量：#plPanel 就在曲目库卡片列表上方，和 .libCard 按钮塞进同一次扫描既会重复
  # 也会互相报命中区交叠，所以从「曲目库」那条里拆出来。
  # 新条目只能往末尾加——前面那些是按 PANELS[n] 下标取的，插在中间会把后面全部推错
  ("播放列表面板","#plPanel","#plHd button,#plHd label,.plRow button,.plRow select"),
]

JS = r"""
// 命中区：含 ::before/::after 绝对定位撑出来的那部分（B 层控件视觉盒不到 44，全靠它）
// 绝对定位元素的 getComputedStyle().height 返回的是已用值(px)而不是 auto，
// 所以不能按 height==='auto' 判断，得优先用 top/bottom、left/right 直接算。
window.__hit=el=>{
  const r=el.getBoundingClientRect();
  let l=r.left,t=r.top,rr=r.right,b=r.bottom;
  for(const pe of ['::before','::after']){
    const cs=getComputedStyle(el,pe);
    if(cs.content==='none'||cs.display==='none'||cs.position!=='absolute')continue;
    const n=v=>{const x=parseFloat(v);return isNaN(x)?null:x};
    const bw=n(cs.borderTopWidth)||0,bh=n(cs.borderBottomWidth)||0;
    const lw=n(cs.borderLeftWidth)||0,rw=n(cs.borderRightWidth)||0;
    const top=n(cs.top),bottom=n(cs.bottom),left=n(cs.left),right=n(cs.right);
    let t2,b2;
    if(top!==null&&bottom!==null){t2=r.top+bw+top;b2=r.bottom-bh-bottom}
    else{const h=n(cs.height);if(h===null)continue;t2=r.top+bw+(top||0);b2=t2+h}
    let l2,r2;
    if(left!==null&&right!==null){l2=r.left+lw+left;r2=r.right-rw-right}
    else{const w=n(cs.width);if(w===null)continue;l2=r.left+lw+(left||0);r2=l2+w}
    l=Math.min(l,l2);t=Math.min(t,t2);rr=Math.max(rr,r2);b=Math.max(b,b2);
  }
  return {l,t,r:rr,b};
};
// 勾选框/单选框的命中区其实是外层 <label>（标签内点哪儿都切换），按 label 量才算数
window.__target=el=>{
  if(el.tagName==='INPUT'&&/^(checkbox|radio)$/.test(el.type)){
    const lb=el.closest('label');
    if(lb)return {el:lb,via:el.id||el.type};
  }
  return {el,via:''};
};
window.__scan=root=>{
  const out=[];
  document.querySelectorAll(root).forEach(raw=>{
    const cs0=getComputedStyle(raw);
    if(cs0.display==='none'||cs0.visibility==='hidden')return;
    const {el,via}=window.__target(raw);
    if(el!==raw&&getComputedStyle(el).display==='none')return;
    const r=el.getBoundingClientRect();
    if(r.width<1&&r.height<1)return;
    const h=window.__hit(el);
    out.push({tag:raw.tagName.toLowerCase(),id:raw.id||'',
      cls:raw.className&&raw.className.baseVal===undefined?String(raw.className):'',
      txt:(raw.textContent||'').trim().slice(0,14),via,
      w:Math.round(h.r-h.l),h:Math.round(h.b-h.t),
      l:h.l,t:h.t,rr:h.r,b:h.b});
  });
  return out;
};
// 滚动容器（overflow auto/scroll/hidden）会裁掉溢出部分，被裁掉的区域不响应点击。
// 量交叠得按「裁剪后」的命中区算——否则滚动区里还没滑出来的控件会跟容器外的东西
// 假性交叠：bLoopMore 在 .rowScroll 里静止时只露 2px，getBoundingClientRect 却报全宽，
// 跟行尾的 bPerf 算出 34×44 的假交叠（裁剪后两者根本不相交）。
// 注意只用于交叠判定：尺寸判定（≥44）不能用裁剪后的值——滑出来的空间是用户的，
// 滚一下就有完整 44px，按裁剪值量会把所有半露的控件都误判成不达标
window.__clip=(h,el)=>{
  let {l,t,r:rr,b}=h;
  for(let a=el.parentElement;a;a=a.parentElement){
    const cs=getComputedStyle(a),r=a.getBoundingClientRect();
    if(/^(auto|scroll|hidden|clip)$/.test(cs.overflowX)){
      const bl=parseFloat(cs.borderLeftWidth)||0,br=parseFloat(cs.borderRightWidth)||0;
      l=Math.max(l,r.left+bl);rr=Math.min(rr,r.right-br);
    }
    if(/^(auto|scroll|hidden|clip)$/.test(cs.overflowY)){
      const bt=parseFloat(cs.borderTopWidth)||0,bb=parseFloat(cs.borderBottomWidth)||0;
      t=Math.max(t,r.top+bt);b=Math.min(b,r.bottom-bb);
    }
  }
  return {l,t,r:rr,b};
};
// 相邻命中区不能交叠：交叠会让 DOM 靠后的那个偷走点击。
// 祖先/后代不算（label 套 select、label 套 checkbox），同一个 label 收进来的也不算
window.__overlaps=root=>{
  const raw=[...document.querySelectorAll(root)].filter(el=>{
    const cs=getComputedStyle(el);
    return cs.display!=='none'&&cs.visibility!=='hidden'&&el.getBoundingClientRect().width>0});
  const bad=[];
  for(let i=0;i<raw.length;i++)for(let j=i+1;j<raw.length;j++){
    const A=raw[i],B=raw[j];
    if(A.contains(B)||B.contains(A))continue;
    // 透明热区不算交叠：曲目库窄屏那套版式里「打开」被拉成整张卡的透明热区（opacity:0），
    // 它盖住同卡里的名字/统计/⋯ 是设计本身，不是谁偷谁——谁在上由 z-index 决定，
    // 命中归属另有断言（tests/pw_lib_mobile.py 用 elementFromPoint 量）
    if(getComputedStyle(A).opacity==='0'||getComputedStyle(B).opacity==='0')continue;
    const a=window.__target(A).el,b=window.__target(B).el;
    if(a===b||a.contains(b)||b.contains(a))continue;
    const x=window.__clip(window.__hit(a),a),y=window.__clip(window.__hit(b),b);
    const ox=Math.min(x.r,y.r)-Math.max(x.l,y.l), oy=Math.min(x.b,y.b)-Math.max(x.t,y.t);
    if(ox>1&&oy>1)bad.push({a:A.tagName+(A.id?'#'+A.id:'.'+String(A.className).split(' ')[0]),
                            b:B.tagName+(B.id?'#'+B.id:'.'+String(B.className).split(' ')[0]),
                            ow:Math.round(ox),oh:Math.round(oy)});
  }
  return bad;
};
// 样式表结构：把每条规则连同它所在的 @media 条件一起取出来
window.__rules=()=>{
  const out=[];
  const walk=(rs,cond)=>{for(const r of rs){
    if(r.selectorText!==undefined&&r.selectorText)out.push({cond:cond||'',sel:r.selectorText,body:r.cssText||''});
    else if(r.cssRules)walk(r.cssRules, r.conditionText||cond);
  }};
  for(const sh of document.styleSheets){try{walk(sh.cssRules,'')}catch(e){}}
  return out;
};
"""

def line(it):
    name=it['tag']+('#'+it['id'] if it['id'] else ('.'+it['cls'].split(' ')[0] if it['cls'] else ''))
    via=f"（经 {it['via']} 的 label）" if it['via'] else ''
    return f"    FAIL {name} 「{it['txt']}」 命中 {it['w']}×{it['h']}{via}"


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
        b=await p.chromium.launch()
        pg=await b.new_page(viewport={"width":834,"height":1194},has_touch=True,device_scale_factor=2)
        pg.on("pageerror",lambda e:errs.append(str(e)))
        await pg.goto("http://127.0.0.1:8821/player.html?direct=1")
        await pg.evaluate("localStorage.clear()")
        # 手机/平板现在打开就收起工具栏（player.html 里 pointer:coarse 那段）。
        # 这个文件量工具栏/菜单/胶囊的触摸目标，按展开态量；不展开的话 #bar 是
        # display:none，量到的全是 0，而且 Playwright 的 click 会一路等到超时
        await pg.evaluate("setBarHidden(false)")
        # 触屏开机同时进演奏态（只留演奏行、不给编辑）。这个文件要把工具栏里所有控件
        # 都量一遍触摸目标，所以展开之外还要解锁——否则编辑行整行 display:none，
        # 那些控件全被跳过，等于没量；后面 select_option("#mode") 也会等到超时
        await pg.evaluate("setPerf(false)")
        await pg.set_input_files("#fPdf",PDF)
        await pg.wait_for_function("()=>document.querySelector('.page[data-page=\"1\"]')?.dataset.done",timeout=40000)
        await pg.wait_for_timeout(300)
        await pg.evaluate(JS)

        # --- 0. 前提 ---
        mq=await pg.evaluate("""()=>({coarse:matchMedia('(pointer:coarse)').matches,
                                      any:matchMedia('(any-pointer:coarse)').matches})""")
        print(ok(mq["coarse"] and mq["any"]), f"该视口下 pointer/any-pointer 都是 coarse: {mq}")

        # --- 1. 样式表结构：尺寸规则带 any-pointer，版式规则不许带 ---
        rules=await pg.evaluate("()=>window.__rules()")
        # Chromium 把条件规范化成 "(any-pointer: coarse)"，比对前先把空格去掉
        norm=lambda c:c.replace(" ","")
        sizeCond=sorted({r["cond"] for r in rules
                         if norm("min-height:44px") in norm(r["body"])})
        print(ok(any(norm("any-pointer:coarse") in norm(c) for c in sizeCond)),
              f"尺寸规则带 any-pointer:coarse: {sizeCond}")
        rowRules=[r for r in rules if ".row" in r["sel"] and "nowrap" in r["body"]]
        badRow=[r["cond"] for r in rowRules if "any-pointer" in norm(r["cond"])]
        print(ok(bool(rowRules) and not badRow),
              f"版式(.row 横滑)只用 pointer、不带 any-pointer: {[r['cond'] for r in rowRules]}")
        helpGest=[r for r in rules if "#helpGest" in r["sel"] and "order" in r["body"]]
        print(ok(len(helpGest)>=2 and any("any-pointer" in norm(r["cond"]) for r in helpGest)),
              f"帮助面板的段落排序也算上触屏笔记本: {[r['cond'] for r in helpGest]}")

        async def scan(label,root,sub,page=None):
            px=page or pg
            sel=",".join(f"{root} {s.strip()}" for s in sub.split(","))
            items=await px.evaluate("s=>window.__scan(s)",sel)
            bad=await px.evaluate("s=>window.__overlaps(s)",sel)
            small=[i for i in items if i["w"]<MIN or i["h"]<MIN]
            print(ok(not small and not bad),
                  f"[{label}] {len(items)} 个控件全部 ≥{MIN}×{MIN}、无交叠"
                  + (f" —— 不达标 {len(small)} 个、交叠 {len(bad)} 处" if (small or bad) else ""))
            for it in small: print(line(it))
            for x in bad: print(f"    FAIL 命中区交叠: {x['a']} ↔ {x['b']} 重叠 {x['ow']}×{x['oh']}px")

        # --- 2. 工具栏 ---
        await scan("工具栏",PANELS[0][1],PANELS[0][2])
        # 段落条：真的切出 RUNS（小节号往回跳 = 新的一遍）。
        # v105 起它住在「曲目」菜单里，量之前得先把那一组打开（关着时 chip 的 rect 恒为 0×0）
        await pg.evaluate("""()=>{M=[];E=[];
          for(let r=0;r<4;r++)for(let m=1;m<=4;m++){
            if(r===0)M.push({page:1,nx:.1+.11*m,ny:.3,m,h:.06});
            E.push({m,t:(r*4+m)*2,src:'tap'});}
          M.push({page:1,nx:.7,ny:.3,m:5,h:.06});syncNext();layout()}""")
        await pg.wait_for_timeout(400)
        await pg.evaluate("document.querySelector('#menubar .mb[data-menu=play]').click()")
        await pg.wait_for_timeout(250)
        n=await pg.evaluate("document.querySelectorAll('#chips .chip').length")
        print(ok(n>0), f"段落条切出 {n} 个 chip")
        await scan("段落 chips","#chips",".chip")
        await pg.evaluate("closeMenuUI()"); await pg.wait_for_timeout(150)

        # --- 3. 各浮层 ---
        # v101：菜单拆成多组，一次只露一组，所以逐组打开各扫一遍。
        # v103 删掉了 ☰「菜单」键与它打开的索引组；v106 又删掉了整个「帮助」菜单
        # （它那三件在曲库「管理 → 应用」与行尾 #bPerf 里都有正门）
        for gname in ["file","edit","view","play"]:
            await pg.evaluate(f"document.querySelector('#menubar .mb[data-menu={gname}]').click()")
            await pg.wait_for_timeout(220)
            await scan(f"菜单·{gname}",PANELS[1][1],PANELS[1][2])
        await pg.evaluate("closeMenuUI()"); await pg.wait_for_timeout(200)

        # 做成按钮样子的 <label>（导入本曲标注 / 导入全部标注）必须跟相邻 <button> 齐平：
        # <button> 把内容纵向居中、<label> 不会，min-height 一撑到 44 基线就差 9px
        # 这两件都在「文件」组里，量之前得把它打开——盒子里没有这一组就量到 0×0
        await pg.evaluate("document.querySelector('#menubar .mb[data-menu=file]').click()")
        await pg.wait_for_timeout(220)
        al=await pg.evaluate("""()=>{
          const pair=(a,b)=>{const x=document.querySelector(a).getBoundingClientRect(),
                                 y=document.querySelector(b).getBoundingClientRect();
            return {dt:Math.round(y.top-x.top),dh:Math.round(y.height-x.height),
                    disp:getComputedStyle(document.querySelector(b)).display}};
          // 菜单里有两个 label.mbtn（「谱子 → 导一份新谱子」在前面），指名道姓找导入本曲标注
          return {exp:pair('#bExp','#menu label:has(#fMap)'), lib:pair('#libExpAll','#libManage label.libBtn')};
        }""")
        # 容差 1px：button 和 label 是两套不同的盒模型，静态时实测完全重合，
        # 但布局刚变化时会读到 1px 的亚像素抖动。原来偏 9px，量级差在这里
        print(ok(abs(al["exp"]["dt"])<=1 and al["exp"]["dh"]==0),
              f"「导出本曲标注」与「导入本曲标注」齐平: top 差 {al['exp']['dt']}px / 高 差 {al['exp']['dh']}px"
              f"（label display={al['exp']['disp']}）")
        print(ok(abs(al["lib"]["dt"])<=1 and al["lib"]["dh"]==0),
              f"曲目库「导入全部标注」与相邻按钮齐平: top 差 {al['lib']['dt']}px / 高 差 {al['lib']['dh']}px")

        # v97：帮助 / 安装 / 主题 / 构建号整块从曲目菜单搬进了曲库「管理」面板。
        # 那块讲的都是整页层面的事（与打开哪首曲子无关），而菜单在手机上要滚半屏——
        # 面板本身一屏装得下，所以判据从「菜单第一屏可见」改成「就在面板里、且不在菜单里」
        await pg.evaluate("closeMenuUI();$('lib').style.display='flex';setLibManage(true)")
        await pg.wait_for_timeout(300)
        rc=await pg.evaluate("""()=>({inManage:!!$('bInstall').closest('#libManage'),
            inMenu:!!$('bInstall').closest('#menu'),
            helpManage:!!$('bHelp').closest('#libManage'),
            themeManage:!!$('libTheme').closest('#libManage')})""")
        print(ok(rc["inManage"] and rc["helpManage"] and rc["themeManage"] and not rc["inMenu"]),
              f"帮助/安装/主题都在曲库管理面板里、曲目菜单里不再有: 面板={rc['inManage']},{rc['helpManage']},{rc['themeManage']} 菜单={rc['inMenu']}")
        await pg.evaluate("setLibManage(false);$('lib').style.display='none'")

        await pg.evaluate("closeMenuUI();openGen()"); await pg.wait_for_timeout(350)
        # 锚点 chip 只在实测点 ≤12 个时逐个列出来；造 4 个 src='tap' 的点让 B 层规则真的被量到
        await pg.evaluate("""()=>{E=[{m:1,t:0,src:'tap'},{m:2,t:4,src:'tap'},
            {m:3,t:8,src:'tap'},{m:4,t:12,src:'tap'}];drawAnchors()}""")
        await pg.wait_for_timeout(250)
        await scan("生成面板",PANELS[4][1],PANELS[4][2])
        anc=await pg.evaluate("document.querySelectorAll('#gAncList .anc button').length")
        print(ok(anc>0), f"锚点 chip 渲染出 {anc} 个 × 按钮（B 层规则针对的就是它）")
        got=await pg.evaluate("""()=>{const b=document.querySelector('#gAncList .anc button');
            const h=window.__hit(b),r=b.getBoundingClientRect();
            const anc=b.closest('.anc').getBoundingClientRect();
            return {w:Math.round(h.r-h.l),h:Math.round(h.b-h.t),
                    vw:Math.round(r.width),vh:Math.round(r.height),
                    an:Math.round(anc.height)}}""")
        print(ok(got["w"]>=MIN and got["h"]>=MIN and abs(got["w"]-got["vw"])<=2),
              f"锚点 × ：命中 {got['w']}×{got['h']}px 没有靠 ::after 外扩（视觉 {got['vw']}×{got['vh']}，"
              f"胶囊整体 {got['an']}px 高）")
        await scan("生成面板·锚点 ×","#gAncList",".anc button")
        await pg.evaluate("hideModal('gen')")

        await pg.evaluate("specShow(true)"); await pg.wait_for_timeout(400)
        await scan("频谱头",PANELS[5][1],PANELS[5][2])
        await pg.evaluate("specShow(false)")

        await pg.select_option("#mode","mark"); await pg.wait_for_timeout(200)
        await pg.evaluate("openPanel(1)"); await pg.wait_for_timeout(300)
        await scan("标记面板",PANELS[7][1],PANELS[7][2])
        await pg.evaluate("$('panel').style.display='none'")

        await pg.evaluate("$('plPop').style.display='block'"); await pg.wait_for_timeout(300)
        await scan("播放列表",PANELS[2][1],PANELS[2][2])
        await pg.evaluate("$('plPop').style.display='none'")

        await pg.evaluate("$('menu').style.display='block';$('bNewMode').onclick()")
        await pg.wait_for_timeout(350)
        await scan("对话框",PANELS[8][1],PANELS[8][2])
        await pg.evaluate("$('dlgCancel').onclick()"); await pg.wait_for_timeout(250)

        await pg.evaluate("showModal('instPop')"); await pg.wait_for_timeout(250)
        await scan("安装卡片",PANELS[10][1],PANELS[10][2])
        await pg.evaluate("hideModal('instPop')")
        # 管理面板里点得开、卡片按浏览器分列、装过也不藏入口
        await pg.evaluate("$('lib').style.display='flex';setLibManage(true)"); await pg.wait_for_timeout(250)
        print(ok(await pg.evaluate("$('bInstall').style.display!=='none'")),
              f"浏览器里显示「安装到主屏幕」入口（isStandalone={await pg.evaluate('isStandalone()')}）")
        await pg.click("#bInstall"); await pg.wait_for_timeout(250)
        itxt=await pg.evaluate("$('instPop').innerText")
        print(ok(await pg.evaluate("getComputedStyle($('instPop')).display")=="flex"), "点管理面板里的入口能打开安装卡片")
        print(ok(await pg.evaluate("!$('libManage').hidden")), "打开卡片时管理面板留在原处（z-index 46 > 40，回来还在）")
        print(ok("添加到主屏幕" in itxt and "重新添加" in itxt),
              "卡片按浏览器分列步骤，且提醒「改过图标要重新添加」")
        print(ok(await pg.evaluate("$('instGo').style.display==='none'")),
              "没有 beforeinstallprompt 时不显示「立即安装」")
        await pg.click("#instClose"); await pg.wait_for_timeout(200)
        print(ok(await pg.evaluate("getComputedStyle($('instPop')).display")=="none"), "关闭键能关安装卡片")
        await pg.evaluate("showModal('instPop')"); await pg.wait_for_timeout(150)
        await pg.mouse.click(6,6); await pg.wait_for_timeout(200)
        print(ok(await pg.evaluate("getComputedStyle($('instPop')).display")=="none"), "点遮罩也能关安装卡片")

        # --- 4. 收起工具栏：▼ 和排练胶囊（这两个只在 hidebar 之后才在视口里） ---
        await pg.evaluate("setBarHidden(true)"); await pg.wait_for_timeout(350)
        await scan("展开工具栏 ▼","#barShow","")
        await scan("排练胶囊","#reh","button,select")
        tr=await pg.evaluate("""()=>{const t=document.querySelector('#reh .prog .track');
            const h=window.__hit(t),r=t.getBoundingClientRect();
            return {w:Math.round(h.r-h.l),h:Math.round(h.b-h.t),
                    vw:Math.round(r.width),vh:Math.round(r.height)}}""")
        print(ok(tr["h"]>=MIN and tr["vh"]<=10 and abs(tr["w"]-tr["vw"])<=2),
              f"进度条轨道：视觉 {tr['vw']}×{tr['vh']}px，命中 {tr['w']}×{tr['h']}px（≥44 高、视觉仍细）")
        await pg.evaluate("setBarHidden(false)"); await pg.wait_for_timeout(250)

        # --- 5. 曲目库 / ownCloud：走真实入口（?direct=1 会跳过整个库层，
        #        而 iPad 上的主用路径恰恰全在这里：同步、打开曲目、挂音频） ---
        await pg.close()                      # 库和 direct 模式互斥，单开一页
        pgl=await b.new_page(viewport={"width":834,"height":1194},has_touch=True,device_scale_factor=2)
        pgl.on("pageerror",lambda e:errs.append(str(e)))
        await pgl.goto("http://127.0.0.1:8821/player.html")
        # 手机/平板现在打开就收起工具栏（player.html 里 pointer:coarse 那段）。
        # 这个文件量工具栏/菜单/胶囊的触摸目标，按展开态量；不展开的话 #bar 是
        # display:none，量到的全是 0，而且 Playwright 的 click 会一路等到超时
        await pgl.evaluate("setBarHidden(false)")
        await pgl.wait_for_function("()=>idb!==null",timeout=20000)
        await pgl.wait_for_function("()=>$('lib').style.display==='flex'",timeout=20000)
        await pgl.wait_for_timeout(400)
        await pgl.evaluate(JS)
        await scan("曲目库（空）",PANELS[3][1],PANELS[3][2],pgl)
        # 走真实用户路径：先「＋ 新建项目」起名，再在那一行点「＋ 导入谱子」选 PDF
        await pgl.click("#libNew")
        await pgl.wait_for_selector("#dlg",state="visible")
        await pgl.fill("#dlgInp","触屏测试曲"); await pgl.click("#dlgOk")
        await pgl.wait_for_function("()=>document.querySelectorAll('.libCard').length===1",timeout=8000)
        await pgl.click(".libCard button.open")               # 空项目 → 先问来源
        async with pgl.expect_file_chooser() as fc:
            await pgl.click("#dlgPickBtns button >> nth=0")
        await (await fc.value).set_files(PDF)
        await pgl.wait_for_function("()=>document.querySelector('.page[data-page=\"1\"]')?.dataset.done",timeout=40000)
        await pgl.wait_for_timeout(600)
        await pgl.evaluate("$('bLib').onclick()"); await pgl.wait_for_timeout(800)
        cards=await pgl.evaluate("document.querySelectorAll('.libCard').length")
        print(ok(cards>0), f"曲目库里有 {cards} 张卡片（.libCard button 才有得量）")
        await scan("曲目库（有卡片）",PANELS[3][1],PANELS[3][2],pgl)
        # 播放列表默认收起（粗指针），空列表时整块 #plHd 又只剩一行提示——
        # 这两种状态下 .plRow 与折叠开关是 0 尺寸，scan 会静默跳过，等于没量。
        # 所以先加一首进列表、再把面板展开，按用户真会看到的样子量一遍
        await card_menu(pgl,"加入播放列表"); await pgl.wait_for_timeout(600)
        if await pgl.evaluate("getComputedStyle($('lib')).display")=="none":
            await pgl.evaluate("$('bLib').onclick()"); await pgl.wait_for_timeout(400)
        await pgl.evaluate("plCol=false;savePlCol();drawPL()"); await pgl.wait_for_timeout(400)
        plrows=await pgl.evaluate("document.querySelectorAll('#plList .plRow').length")
        print(ok(plrows>0), f"播放列表里有 {plrows} 行（行内控件才有得量）")
        await scan("播放列表（展开）",PANELS[12][1],PANELS[12][2],pgl)
        # 收起态只留标题行：折叠开关和「开始播放 / 清空」仍要够大
        await pgl.evaluate("plCol=true;savePlCol();drawPL()"); await pgl.wait_for_timeout(400)
        print(ok(await pgl.evaluate("getComputedStyle($('plList')).display")=="none"), "收起后列表不占高度")
        await scan("播放列表（收起）",PANELS[12][1],PANELS[12][2],pgl)
        await pgl.click("#libMore")
        await scan("曲目库（管理展开）",PANELS[3][1],PANELS[3][2],pgl)
        # ownCloud 面板：管理区的入口
        await pgl.click("#libDav"); await pgl.wait_for_timeout(800)
        dv=await pgl.evaluate("getComputedStyle($('davPop')).display")
        print(ok(dv=="flex"), f"ownCloud 面板打开: display={dv}")
        await pgl.evaluate("$('davCfg').onclick()"); await pgl.wait_for_timeout(300)
        await scan("ownCloud",PANELS[6][1],PANELS[6][2],pgl)
        # 选项目弹窗（ownCloud 点下载之后那个）。行本身是手指点的东西，跟按钮输入框一样要过 44。
        # 这里直接把弹窗开出来量，不真去下文件——下载得联网，也会污染这个页面的曲目库。
        # 箭头函数不带 return：askProj 要等用户点按钮才 resolve，return 出去 evaluate 就挂住了
        await pgl.evaluate("()=>{askProj(new File(['x'],'ZG_战歌[线][TTBB].pdf'),true)}")
        await pgl.wait_for_selector("#dlgProj",state="visible")
        await pgl.wait_for_timeout(250)
        prows=await pgl.evaluate("document.querySelectorAll('#dlgProj .pjRow').length")
        print(ok(prows>0), f"选项目弹窗列出了 {prows} 个项目行（有行才有得量）")
        await scan("选项目弹窗",PANELS[11][1],PANELS[11][2],pgl)
        await pgl.evaluate("$('dlgProjCancel').onclick()"); await pgl.wait_for_timeout(250)
        await pgl.close()

        # --- 6. 已经装成 PWA 时不再显示安装入口 ---
        # Chromium 的 CDP 能模拟 prefers-color-scheme，但模拟不了 display-mode，
        # 所以在页面脚本跑之前把 matchMedia 里跟 display-mode 有关的查询接管掉——
        # 这正是 iOS PWA 里系统会给出的答案，测的是 app 拿到这个答案之后的反应
        pgs=await b.new_page(viewport={"width":834,"height":1194},has_touch=True)
        pgs.on("pageerror",lambda e:errs.append(str(e)))
        # 注意这里是语句体，不是 ()=>{...}——add_init_script 是当脚本求值的，
        # 写成箭头函数表达式只会造个函数然后丢掉，什么也不做
        await pgs.add_init_script("""
          var raw = window.matchMedia.bind(window);
          window.matchMedia = function(q){
            return String(q).indexOf('display-mode')>=0
              ? {matches:true, media:String(q), onchange:null,
                 addEventListener:function(){}, removeEventListener:function(){},
                 addListener:function(){}, removeListener:function(){}}
              : raw(q);
          };
        """)
        await pgs.goto("http://127.0.0.1:8821/player.html?direct=1")
        # 手机/平板现在打开就收起工具栏（player.html 里 pointer:coarse 那段）。
        # 这个文件量工具栏/菜单/胶囊的触摸目标，按展开态量；不展开的话 #bar 是
        # display:none，量到的全是 0，而且 Playwright 的 click 会一路等到超时
        await pgs.evaluate("setBarHidden(false)")
        await pgs.set_input_files("#fPdf",PDF)
        await pgs.wait_for_function("()=>document.querySelector('.page[data-page=\"1\"]')?.dataset.done",timeout=40000)
        await pgs.wait_for_timeout(300)
        st=await pgs.evaluate("""()=>({sa:isStandalone(),
            vis:getComputedStyle($('bInstall')).display!=='none',
            now:getComputedStyle($('instNow')).display!=='none',
            build:$('buildTag').textContent})""")
        print(ok(st["sa"]), f"浏览器报告 standalone 时 isStandalone()={st['sa']}")
        # 入口不藏：判"装没装"不可靠（有些 App 内置浏览器的 WebView 会报 standalone），
        # 藏错了用户就彻底找不到入口。改成常显 + 卡片里写一句状态
        print(ok(st["vis"]), "已装成 App 时入口仍然可见（不再自动隐藏）")
        print(ok(st["now"]==st["sa"]), f"卡片里的「已装过」提示跟着状态走: 显示={st['now']}")
        print(ok("构建" in st["build"]), f"管理面板里有构建号可对版本: «{st['build']}»")
        # 点构建号 = 清缓存强制重载。手机上"更新不到新版本"时唯一的自救手段，
        # 所以它必须真的能点、真的绕过 HTTP 缓存（带一个没见过的 query）
        # 构建号现在是曲库「管理」面板里唯一的那一份（v97 把菜单里那块并过来了）：
        # 它讲的是「整页跑的是哪一版」，跟当前打开的是哪首曲子无关；
        # 手机上更新不到新版本时正要找它，而找的时候往往还没打开曲子
        await pgs.evaluate("$('lib').style.display='flex';setLibManage(true)"); await pgs.wait_for_timeout(300)
        print(ok(not await pgs.evaluate("!!document.getElementById('libBuild') && !!document.getElementById('libReload')")),
              "旧的「应用版本」那对（#libBuild + #libReload）已并入构建号本身")
        bw=await pgs.evaluate("""()=>{const e=$('buildTag'),r=e.getBoundingClientRect();
            return {w:Math.round(r.width),h:Math.round(r.height),t:e.textContent}}""")
        print(ok(bw["w"]>=44 and bw["h"]>=44), f"构建号本身的触摸目标 {bw['w']}×{bw['h']}")
        print(ok("构建" in bw["t"] and "点此刷新" in bw["t"]), f"构建号带「点此刷新」提示: «{bw['t']}»")
        await pgs.click("#buildTag")
        await pgs.wait_for_timeout(2500)
        libafter=pgs.url
        print(ok("_=" in libafter), f"点构建号能强制重载并绕过缓存: ...{libafter[-26:]}")
        print(ok(await pgs.evaluate("!!document.getElementById('buildTag')")),
              "重载后页面正常（构建号还在）")
        await pgs.close()

        # --- 7. 桌面回归：纯鼠标设备一个像素都不该动 ---
        pg2=await b.new_page(viewport={"width":1600,"height":900})
        pg2.on("pageerror",lambda e:errs.append(str(e)))
        await pg2.goto("http://127.0.0.1:8821/player.html?direct=1")
        await pg2.set_input_files("#fPdf",PDF)
        await pg2.wait_for_function("()=>document.querySelector('.page[data-page=\"1\"]')?.dataset.done",timeout=40000)
        await pg2.wait_for_timeout(300)
        mqd=await pg2.evaluate("""()=>({coarse:matchMedia('(pointer:coarse)').matches,
                                        any:matchMedia('(any-pointer:coarse)').matches})""")
        print(ok(not mqd["coarse"] and not mqd["any"]), f"桌面视口两个查询都不匹配: {mqd}")
        d=await pg2.evaluate("""()=>{
          const g=s=>{const e=document.querySelector(s);const r=e.getBoundingClientRect();
            return {w:Math.round(r.width),h:Math.round(r.height)}};
          const row=document.querySelector('#bar .row');
          return {bPerf:g('#bPerf'),bBar:g('#bBar'),bPlay:g('#bPlay'),
                  rowWrap:getComputedStyle(row).flexWrap,rowOx:getComputedStyle(row).overflowX,
                  chipWrap:getComputedStyle(document.querySelector('#chips')).flexWrap}}""")
        print(ok(d["bPlay"]["w"]==d["bPlay"]["h"]==40), f"桌面播放键仍是 40×40 正圆: {d['bPlay']['w']}×{d['bPlay']['h']}")
        print(ok(d["rowWrap"]=="wrap" and d["rowOx"]=="visible"),
              f"桌面工具栏仍然折行、不横滑: flex-wrap={d['rowWrap']} overflow-x={d['rowOx']}")
        print(ok(d["chipWrap"]=="wrap"), f"段落条在菜单里仍然折行铺开: flex-wrap={d['chipWrap']}")
        print(ok(d["bBar"]["h"]<44 and d["bPerf"]["h"]<44),
              f"桌面按钮保持紧凑密度: 收起键 {d['bBar']['h']}px / 编辑锁 {d['bPerf']['h']}px")
        # 桌面同样切出段落条，量一下 chip 没被触屏规则带大
        await pg2.evaluate("""()=>{M=[];E=[];
          for(let r=0;r<2;r++)for(let m=1;m<=4;m++){
            if(r===0)M.push({page:1,nx:.1+.11*m,ny:.3,m,h:.06});
            E.push({m,t:(r*4+m)*2,src:'tap'});}
          M.push({page:1,nx:.7,ny:.3,m:5,h:.06});syncNext();layout()}""")
        await pg2.wait_for_timeout(400)
        # v105：段落条搬进「曲目」菜单，量化之前得把那一组打开（关着时 rect 恒为 0）
        await pg2.evaluate("document.querySelector('#menubar .mb[data-menu=play]').click()")
        await pg2.wait_for_timeout(250)
        ch=await pg2.evaluate("""()=>{const c=document.querySelector('.chip');
            if(!c)return null;const r=c.getBoundingClientRect();
            return {h:Math.round(r.height),n:document.querySelectorAll('#chips .chip').length}}""")
        print(ok(ch and ch["h"]<44), f"桌面 chip 保持 28px 高: {ch['h'] if ch else '没有 chip'}px（{ch['n'] if ch else 0} 个）")
        await pg2.evaluate("closeMenuUI()")

        # --- 手机：菜单内容远高于可视高度，帮助/安装必须在第一屏 ---
        pgm=await b.new_page(viewport={"width":390,"height":844},has_touch=True,device_scale_factor=2)
        pgm.on("pageerror",lambda e:errs.append(str(e)))
        await pgm.goto("http://127.0.0.1:8821/player.html?direct=1")
        # 手机/平板现在打开就收起工具栏（player.html 里 pointer:coarse 那段）。
        # 这个文件量工具栏/菜单/胶囊的触摸目标，按展开态量；不展开的话 #bar 是
        # display:none，量到的全是 0，而且 Playwright 的 click 会一路等到超时
        await pgm.evaluate("setBarHidden(false)")
        # 触屏开机同时进演奏态，菜单里的编辑分区会整块收起。这条的前提是
        # 「菜单内容远高于可视高度，所以帮助/安装必须放第一屏」——不解锁的话菜单短了一大截，
        # 前提不成立，断言就成了空跑
        await pgm.evaluate("setPerf(false)")
        await pgm.set_input_files("#fPdf",PDF)
        await pgm.wait_for_function("()=>document.querySelector('.page[data-page=\"1\"]')?.dataset.done",timeout=40000)
        await pgm.wait_for_timeout(300)
        # v97：帮助/安装整块搬进曲库「管理」面板。原来判的是「菜单第一屏可见」，
        # 现在判的是「面板里都在、而且面板本身不用滚」——那才是搬家的理由
        await pgm.evaluate("showLib(true);setLibManage(true)"); await pgm.wait_for_timeout(400)
        rm=await pgm.evaluate("""()=>{const m=$('libManage'),mr=m.getBoundingClientRect();
          const chk=id=>{const r=$(id).getBoundingClientRect();
            return {inView:r.top>=mr.top-1&&r.bottom<=mr.bottom+1,top:Math.round(r.top),
                    inManage:!!$(id).closest('#libManage')}};
          return {inst:chk('bInstall'),help:chk('bHelp'),theme:chk('libTheme'),build:chk('buildTag'),
                  mb:Math.round(mr.bottom),scrollH:m.scrollHeight,clientH:m.clientHeight}}""")
        print(ok(all(rm[k]["inManage"] for k in ['inst','help','theme','build'])),
              "[手机] 帮助/安装/主题/构建号四项都在曲库管理面板里")
        print(ok(rm["scrollH"]<=rm["clientH"]+1),
              f"[手机] 管理面板一屏装得下（内容 {rm['scrollH']} / 可视 {rm['clientH']}），不用滚就能看到它们")
        await pgm.close()

        print("\npage errors:",errs or "(none)")
        await b.close()
asyncio.run(main())
