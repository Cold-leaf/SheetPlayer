import asyncio, glob, http.server, socketserver, threading, functools, wave, struct, math
from playwright.async_api import async_playwright
ROOT="/home/xiaoyuanzhu/my-life-db/data/assets"
PDF=ROOT+"/线谱合集/SK_斯卡布罗集市[线][TTBB+NA+WO].pdf"
AUD=glob.glob(ROOT+"/ICT_working/08-Assets/*.mp3")[0]   # 3.7MB / 67s，起音 125 个
WAV="/tmp/tone_b.wav"                                    # 第二个音频变体：3 秒正弦波
with wave.open(WAV,'w') as w:
    w.setnchannels(1);w.setsampwidth(2);w.setframerate(22050)
    w.writeframes(b''.join(struct.pack('<h',int(12000*math.sin(2*math.pi*440*i/22050))) for i in range(22050*3)))
H=functools.partial(http.server.SimpleHTTPRequestHandler,directory=ROOT+"/SheetPlayer")
socketserver.TCPServer.allow_reuse_address=True
srv=socketserver.TCPServer(("127.0.0.1",8771),H); threading.Thread(target=srv.serve_forever,daemon=True).start()
def ok(c): return "OK   " if c else "FAIL "

async def main():
    errs=[]
    async with async_playwright() as p:
        b=await p.chromium.launch(); pg=await b.new_page(viewport={"width":1500,"height":1000})
        pg.on("pageerror",lambda e:errs.append(str(e)))
        await pg.goto("http://127.0.0.1:8771/player.html")
        await pg.wait_for_function("()=>idb!==null&&$('lib').style.display==='flex'",timeout=10000)
        await pg.set_input_files("#fPdf",PDF)
        await pg.wait_for_function("()=>document.querySelector('.page[data-page=\"1\"]')?.dataset.done",timeout=30000)
        await pg.select_option("#mode","mark")
        bb=await (await pg.query_selector('.page[data-page="1"]')).bounding_box()
        for fx in (0.3,0.45,0.6):
            await pg.mouse.click(bb["x"]+bb["width"]*fx,bb["y"]+bb["height"]*0.4)

        # 音频 1 → 完整分析（选完文件会弹「挂到哪个模式」的应用内输入框，直接确定挂当前模式）
        await pg.set_input_files("#fAud",AUD)
        await pg.wait_for_function("()=>$('dlgMode').style.display==='flex'",timeout=5000)
        await pg.click("#dlgModeOk")
        await pg.wait_for_function("()=>SPEC!==null||$('specMsg').textContent.includes('失败')",timeout=90000)
        await pg.wait_for_function("()=>track.audios.length===1",timeout=10000)
        print(ok(await pg.evaluate("track.audios[0].name")==AUD.split('/')[-1]), "音频变体挂进曲目（记录文件名）")
        h1=await pg.evaluate("track.lastAudio")

        # 音频 2 → 变体数 2，标注不动
        await pg.set_input_files("#fAud",WAV)
        await pg.wait_for_function("()=>$('dlgMode').style.display==='flex'",timeout=5000)
        await pg.click("#dlgModeOk")
        await pg.wait_for_function("()=>SPEC!==null&&SPEC.dur<4",timeout=90000)
        await pg.wait_for_function("()=>track.audios.length===2",timeout=10000)
        print(ok(await pg.evaluate("M.length")==3), "切音频变体：小节标注全部保留")
        # 两档音频 + 末尾两个导入入口（本机 / ownCloud，见 pw_import_src）
        print(ok(await pg.evaluate("[...$('audSel').options].length")==4 and
                 "＋ 添加音频" in (await pg.evaluate("[...$('audSel').options].at(-2).text")) and
                 "ownCloud" in (await pg.evaluate("[...$('audSel').options].at(-1).text"))),
              "音频变体下拉齐全（两档音频 + 本机/ownCloud 两个入口）")

        # 切回音频 1：会话内缓存命中，不重新分析
        await pg.select_option("#audSel",h1)
        await pg.wait_for_function("()=>SPEC!==null&&SPEC.dur>60",timeout=10000)
        m=await pg.evaluate("$('specMsg').textContent")
        print(ok("缓存" in m and "分析中" not in m), "切回音频 1 命中缓存: "+m)
        print(ok(await pg.evaluate("M.length")==3), "再次切换标注依然保留")

        # 刷新后打开曲目：lastAudio 自动带上，频谱从 IndexedDB 缓存恢复
        await pg.reload()
        await pg.wait_for_function("()=>idb!==null&&$('lib').style.display==='flex'",timeout=10000)
        await pg.wait_for_timeout(400)
        await pg.click(".libCard button.open")
        await pg.wait_for_function("()=>document.querySelectorAll('.mk').length===3",timeout=30000)
        await pg.wait_for_function("()=>SPEC!==null",timeout=15000)
        print(ok(await pg.evaluate("SPEC&&SPEC.dur>60")), "打开曲目自动带上上次的音频变体")
        print(ok((await pg.evaluate("$('specMsg').textContent")).find("缓存")>=0), "频谱跨会话从 IndexedDB 恢复，无重算",
              "msg: "+await pg.evaluate("$('specMsg').textContent"))

        # 频谱分析失败也不许冒充「文件打不开」（v96）。两套解码器是分开的：<audio> 走系统/
        # 平台解码器，decodeAudioData 走 WebAudio 自己那套——能正常播放却解不出频谱是常态
        # （安卓 Chrome 的 m4a/AAC、macOS 的 ALAC 实测都如此）。旧代码在 analyzeAudio 的
        # catch 里无脑弹「打不开（编码 AAC…建议转成标准 MP3）」，用户一边听着歌一边被告知
        # 打不开；现在 catch 只写频谱状态，「真的放不了」交给 aud 的 error 监听。
        # 造一段真能播的 wav 挂上去（时长 2s 能解出元数据），再让 decodeAudioData 必定失败
        an=await pg.evaluate("""async()=>{
          const sr=8000,n=sr*2,buf=new ArrayBuffer(44+n*2),v=new DataView(buf);
          const put=(o,s)=>{for(let i=0;i<s.length;i++)v.setUint8(o+i,s.charCodeAt(i))};
          put(0,'RIFF');v.setUint32(4,36+n*2,true);put(8,'WAVE');put(12,'fmt ');
          v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,1,true);
          v.setUint32(24,sr,true);v.setUint32(28,sr*2,true);v.setUint16(32,2,true);
          v.setUint16(34,16,true);put(36,'data');v.setUint32(40,n*2,true);
          for(let i=0;i<n;i++)v.setInt16(44+i*2,Math.round(9000*Math.sin(2*Math.PI*440*i/sr)),true);
          const f=new File([buf],'能播但解不出频谱.wav',{type:'audio/wav'});
          aud.src=URL.createObjectURL(f);loadedAudioHash='wavprobe';
          await new Promise(r=>{aud.addEventListener('loadedmetadata',r,{once:true});setTimeout(r,3000)});
          const log=[];const real=msg;msg=function(s,e){if(e)log.push(String(s));return real.apply(this,arguments)};
          const realDec=AudioContext.prototype.decodeAudioData;
          AudioContext.prototype.decodeAudioData=function(){return Promise.reject(new Error('Unable to decode audio data'))};
          await analyzeAudio(f,'wavprobe');
          AudioContext.prototype.decodeAudioData=realDec;msg=real;
          return {log,spec:$('specMsg').textContent,title:$('specMsg').title,dur:aud.duration}})""")
        print(ok(an["dur"]>0 and not an["log"] and "频谱不可用" in an["spec"]),
              f"能播但解不出频谱：只写频谱状态、不弹「打不开」红字: {an}")
        print(ok("不影响播放" in an["spec"] and "Unable to decode" in (an["title"] or "")),
              f"状态里说清「不影响播放」，完整异常挂在 title: 「{an['spec']}」/「{an['title']}」")
        # 换音频、清播放器都不许冒「这个音频文件打不开」的红字（v95 修的误报）。
        # 旧代码用 aud.src='' 清源：空串按文档 URL 解析，浏览器真去加载一次、失败、
        # 抛 MediaError 4 —— 每换一次音频就弹一条，而文件本身完好（m4a 就这样报的）
        red=await pg.evaluate("""()=>{const log=[];
          const real=msg;msg=function(s,e){if(e)log.push(String(s));return real.apply(this,arguments)};
          clearAudSrc();
          return new Promise(r=>setTimeout(()=>r({log,attr:aud.getAttribute('src'),src:aud.src}),700))}""")
        print(ok(not red["log"] and red["attr"] is None and red["src"]==""),
              f"清空播放器不冒红字、aud.src 真的是空串: {red}")

        print("\npage errors:",errs or "(none)")
        await b.close()
asyncio.run(main())
