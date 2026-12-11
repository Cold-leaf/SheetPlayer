import asyncio,functools,http.server,threading
from pathlib import Path
from playwright.async_api import async_playwright
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*a):pass
srv=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=str(Path(__file__).resolve().parents[1])))
threading.Thread(target=srv.serve_forever,daemon=True).start()
async def main():
 async with async_playwright() as p:
  b=await p.chromium.launch();pg=await b.new_page(viewport={'width':390,'height':844});errors=[];pg.on('pageerror',lambda e:errors.append(str(e)))
  await pg.goto(f'http://127.0.0.1:{srv.server_port}/player.html');await pg.wait_for_function('idb!==null')
  await pg.evaluate('''()=>{showLib(false);document.body.classList.remove('hidebar');pdfName='雪花的快乐.pdf';MODES={'标准':defaultModeData(),['音乐会超长名字'.repeat(25)]:defaultModeData()};syncModeSel();syncAudSel();}''')
  # v98：模式选择搬进菜单「演奏」分区了，点它之前先把菜单打开（菜单里点开弹层不会关菜单）
  await pg.evaluate("$('menu').style.display='block'")
  await pg.click('#pickMode');await pg.locator('#choiceItems button').nth(1).click()
  assert await pg.evaluate("activeMode.startsWith('音乐会')")
  await pg.click('#pickMode');assert await pg.locator('#choiceItems button[aria-pressed=true]').count()==1
  assert await pg.evaluate("$('choiceDialog').firstElementChild.scrollWidth<innerWidth")
  await pg.keyboard.press('Escape');assert not await pg.locator('#choiceDialog').is_visible()
  await pg.click('#pickAudio')
  async with pg.expect_file_chooser(): await pg.get_by_role('button',name='＋ 添加音频…',exact=True).click()
  # v100：工具栏的曲名按钮改成开播放列表了，全库清单挪到菜单「播放」分区的「全部曲目 ▾」
  await pg.evaluate("$('menu').style.display='block'")
  await pg.click('#plAll');await pg.get_by_role('button',name='＋ 从 ownCloud 导入谱子…',exact=True).wait_for(state='visible')
  await pg.click('#choiceClose')
  # v97：窄屏放不下时 syncPlaySlot() 会把音频这些搬进菜单的「播放」分区；
  # v98 起模式按钮常驻菜单「演奏」分区（不再参与搬家）。判据因此要看「在哪儿就按哪儿量」：
  # 留在行里的必须 ≤160 宽、≥44 高；在菜单里的，先开菜单再量同一条——不能拿 display:none 下的 0×0 当尺寸
  for w in [320,390,700,1440]:
   await pg.set_viewport_size({'width':w,'height':900}); await pg.wait_for_timeout(250)
   await pg.evaluate("$('menu').style.display='block'"); await pg.wait_for_timeout(200)
   bad=await pg.evaluate("""()=>['pickTrack','pickAudio','pickMode'].map(id=>{
       const e=$(id),r=e.getBoundingClientRect();
       return {id,w:Math.round(r.width),h:Math.round(r.height),inMenu:!!e.closest('#menu')}})
       .filter(o=>!(o.w<=160&&o.h>=44))""")
   assert not bad, (w,bad)
   await pg.evaluate("$('menu').style.display='none'")
  await pg.screenshot(path='/tmp/sheetplayer-choices.png')
  assert not errors,errors
  print('PASS mode selection/checkmark, long names, Escape, file chooser, import entries, four viewport widths')
  await b.close()
try:asyncio.run(main())
finally:srv.shutdown()
