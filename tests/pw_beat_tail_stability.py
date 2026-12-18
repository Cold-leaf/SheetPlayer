"""v133：多页谱开拍点时，行末测量跨画布缓存复用，播放/缩放不会反复重建整层拍线。
用合成六页线谱与 WAV：不依赖本机曲库，只有前三个识别画布驻留，六个页轮流访问。
"""
import asyncio, base64, functools, http.server, io, pathlib, threading, wave
from playwright.async_api import async_playwright

ROOT = pathlib.Path(__file__).resolve().parents[1]
PAGES, ROWS, WIDTH, HEIGHT = 6, 3, 612, 792
STAFF_TOPS = [86, 322, 558]
BARS = [48, 205, 356, 550]
ROW_NY = [.109, .407, .705]
ROW_H = .044
END_NX, RIGHT_BAR = .5817, 550 / WIDTH
# 第 3 页第二行的行末小节 m16（30–32 秒）结束于 32 秒，下一小节 m17 在第 3 页第三行。

def build_score():
    """每页三条五线谱，每条一组边界线；右终止线必须由固定精度识别画布量出。"""
    ops = ["1 1 1 rg", f"0 0 {WIDTH} {HEIGHT} re f", "0 G 0 g"]
    for top in STAFF_TOPS:
        for j in range(5):
            y = HEIGHT - top - j * 9
            ops.append(f"1.45 w {BARS[0]} {y} m {BARS[-1]} {y} l S")
        for x in BARS:
            ops.append(f"2.2 w {x} {HEIGHT-top-36} m {x} {HEIGHT-top} l S")
    stream = "\n".join(ops).encode("ascii")
    n = PAGES
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>",
               f"<< /Type /Pages /Kids [{' '.join(f'{3+i} 0 R' for i in range(n))}] /Count {n} >>".encode()]
    for i in range(n):
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {WIDTH} {HEIGHT}] /Resources << >> /Contents {3+n+i} 0 R >>".encode())
    for i in range(n):
        objects.append(f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream")
    data, offsets = bytearray(b"%PDF-1.4\n"), []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(data)); data += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    start = len(data); data += f"xref\n0 {len(objects)+1}\n0000000000 65535 f \n".encode()
    for off in offsets: data += f"{off:010d} 00000 n \n".encode()
    return bytes(data) + f"trailer\n<< /Size {len(objects)+1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode()

def silent_wav():
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000); w.writeframes(b"\0\0" * 8000 * 46)
    return b.getvalue()

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args): pass

async def main():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
            page = await browser.new_page(viewport={"width": 390, "height": 844})
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            await page.goto(f"http://127.0.0.1:{server.server_port}/player.html")
            await page.wait_for_function("()=>!!idb")
            await page.set_input_files("#fPdf", {"name": "beat-tail-fixture.pdf", "mimeType": "application/pdf", "buffer": build_score()})
            await page.click("#dlgProjNew")
            await page.wait_for_function("()=>boxes[1] && pdf!==null")
            await page.evaluate("""() => {
              window.__obs = {layout: 0, beats: 0, scans: 0};
              const wrap = (name, key) => { const fn = window[name] || eval(name);
                const w = function() { if (key === "scans" && arguments[0] && rowEdgeCache.has(arguments[0].page+"@"+arguments[0].ny+"@"+hOf(arguments[0]))) return fn.apply(this, arguments); __obs[key]++; return fn.apply(this, arguments); };
                eval(name + "=w"); };
              wrap("layout", "layout"); wrap("renderBeats", "beats");
              const rec = recognitionCanvas;
              recognitionCanvas = async function(p) { if (!recognitionPages.has(p)) __obs.scans++; return await rec.apply(this, arguments); };
              M = [];
              for (let p = 1; p <= 6; p++) for (let j = 0; j < 3; j++) for (let k = 0; k < 2; k++) {
                const m = (p-1)*6 + j*2 + k + 1;
                M.push({m, page: p, nx: k === 0 ? .335 : .5817, ny: [.109, .407, .705][j], h: .044});
              }
              E = M.map(x => ({m: x.m, t: (x.m-1)*2, src: "tap"}));
              METER = [{sig: [4, 4], ranges: []}]; TEMPO = [{m: 1, bpm: null}]; BEATS = {}; hist = [];
              $("mode").value = "play"; $("chkBeats").checked = true;
              layout(); syncMode(); refresh(); setPerf(true);
            }""")
            await page.wait_for_function("()=>document.querySelectorAll('.beatMark').length===108 && rowEdgePending.size===0 && rowEdgeCache.size===18 && [...rowEdgeCache.values()].every(x=>x!=null)", timeout=20000)
            await page.wait_for_timeout(700)
            await page.evaluate("""(b64) => { aud.src = "data:audio/wav;base64," + b64; aud.load(); }""", base64.b64encode(silent_wav()).decode())
            await page.wait_for_function("()=>aud.readyState>=2")
            snap = """() => ({obs: JSON.parse(JSON.stringify(__obs)),
              edges: Object.fromEntries([...rowEdgeCache].filter(([,v])=>v!=null)),
              keys: [...rowEdgeCache.keys()], canvases: [...recognitionPages.keys()],
              marks: document.querySelectorAll(".beatMark").length,
              tail: [...document.querySelectorAll('.beatMark[data-m="16"]')].map(el => [el.style.left,el.style.top,el.style.height]),
              band: [bandEl?.style.left,bandEl?.style.width,bandEl?.style.top,sweepEl?.style.left],
              saved: JSON.stringify({M: pureM(), E, BEATS}) })"""
            base = await page.evaluate(snap)
            assert len(base["edges"]) == 18 and len(base["canvases"]) == 3, base
            assert base["marks"] == 108 and len(base["tail"]) == 3 and base["tail"][0][1] == "40.7%", base
            assert all(abs(v - RIGHT_BAR) < .003 for v in base["edges"].values()), base["edges"]
            expected_width = (base["edges"]["3@0.407@0.044"] - END_NX) * 100
            # 音频刚加载时尚未开播，进度带只做下次播放首帧的尺寸校准。
            # 实测终止线在帧里核对，不用旧占位宽度当通过条件。
            print("OK    6 pages × 3 rows: all 18 row-end positions measured, canvas LRU holds only 3 pages", flush=True)
            await page.evaluate("""() => { aud.currentTime = 30.4; aud.play(); window.__frames = [];
              window.__watched = [...document.querySelectorAll('.beatMark[data-m="16"]')];
              window.__strokes = __watched.map(el => el.querySelector("b"));
              const start = performance.now();
              function sample(now) {
                if (!sweepEl || !bandEl) return;
                const cs = getComputedStyle(__watched[2].querySelector("b"));
                __frames.push({t: aud.currentTime, dt: now-start,
                  same: __watched.every((el,i) => el.isConnected && el.parentElement?.dataset.page === "3" && el.querySelector("b") === __strokes[i]),
                  left: __watched.map(el => el.style.left), top: __watched.map(el => el.style.top), height: __watched.map(el => el.style.height),
                  width: __watched[2].getBoundingClientRect().width, color: cs.borderLeftColor,
                  active: __watched.map(el => el.classList.contains("active")), marks: document.querySelectorAll(".beatMark").length,
                  sweepX: sweepEl.getBoundingClientRect().left, sweepY: sweepEl.getBoundingClientRect().top,
                  page: sweepEl.parentElement.dataset.page, bandLeft: bandEl.style.left, bandWidth: bandEl.style.width, bandTop: bandEl.style.top});
                if (aud.currentTime < 35) requestAnimationFrame(sample);
              }
              requestAnimationFrame(sample);
            }""")
            await page.wait_for_function("()=>__frames.length>20 && aud.currentTime>=35", timeout=10000)
            await page.evaluate("aud.pause()")
            played = await page.evaluate(snap)
            frames = await page.evaluate("window.__frames")
            assert played["obs"] == base["obs"], (base["obs"], played["obs"])
            assert played["edges"] == base["edges"] and played["canvases"] == base["canvases"], played
            assert len(frames) > 20 and all(f["same"] and f["marks"] == 108 for f in frames), frames[:4]
            geom = set((tuple(f["left"]), tuple(f["top"]), tuple(f["height"]), f["width"]) for f in frames)
            assert len(geom) == 1 and list(list(geom)[0][0]) == [t[0] for t in base["tail"]], (geom, base["tail"])
            assert any(any(f["active"]) for f in frames) and any(not any(f["active"]) for f in frames), "拍线仍逐拍变亮、过拍复位"
            assert len(set(f["color"] for f in frames)) > 1, "激活色彩仍随拍切换"
            assert frames[0]["t"] < 30.8 and frames[-1]["t"] >= 35 and all(30.3<f["t"]<35.5 for f in frames), (frames[0],frames[-1])
            current = [f for f in frames if 30.4 <= f["t"] < 31.95]
            assert len(current) > 20 and all(f["page"] == "3" and f["bandLeft"] == "58.17%" for f in current), current[:3]
            assert max(f["sweepX"] for f in current)-min(f["sweepX"] for f in current) > 10, "扫描线继续随拍点移动"
            assert len(set(f["bandTop"] for f in current)) == 1, "行末高亮位置不随扫描线逐帧移动"
            assert len(set(f["bandWidth"] for f in current)) == 1, "实测行末与带宽在跨小节时保持不变"
            assert all(f["bandTop"] == "40.7%" for f in current), current[:3]
            assert len(set(f["bandWidth"] for f in current)) == 1 and abs(float(current[0]["bandWidth"].rstrip("%"))-expected_width) < .001, (expected_width, current[:3])
            assert all(f["bandWidth"] == played["band"][1] for f in current), "进度带宽就是实测行末，不退成行距估算"
            print("OK    playback crosses the row end into the next row: %d frames, fixed DOM/positions, sweep and beat emphasis keep moving" % len(frames), flush=True)
            # 隐藏拍点不删数据，也不影响由实测边界和拍点位置驱动的扫描线。
            async def at_hidden_time():
                await page.evaluate("""() => { aud.pause(); aud.currentTime=30.7; lastT=30.7; dirty=false;
                  const i=occIndex(30.7); updateProg(30.7,i,OCC[i]); }""")
                await page.wait_for_timeout(80)
                return await page.evaluate(snap)
            shown = await at_hidden_time()
            await page.evaluate("""() => { const c=$("chkBeats"); c.checked=false; c.dispatchEvent(new Event("change",{bubbles:true})); }""")
            await page.wait_for_timeout(80)
            hidden = await at_hidden_time()
            assert hidden["marks"] == 0 and hidden["tail"] == [] and hidden["obs"]["layout"] == base["obs"]["layout"] and hidden["obs"]["scans"] == base["obs"]["scans"], hidden
            assert hidden["edges"] == base["edges"] and hidden["canvases"] == base["canvases"], hidden
            assert hidden["band"][:3] == shown["band"][:3] and shown["band"][:3] == ["58.17%", "31.8888%", "40.7%"], (shown["band"], hidden["band"])
            assert hidden["band"] != base["band"], "旧占位带宽被实际测量替代"
            assert abs(float(shown["band"][3].rstrip("%")) - 33.5) > .01, "检查的时点确实在行末小节内部"
            assert hidden["saved"] == base["saved"], "隐藏不改谱面、时间点或拍点编辑数据"
            await page.evaluate("""() => { const c=$("chkBeats"); c.checked=true; c.dispatchEvent(new Event("change",{bubbles:true})); lastT=-1; dirty=true; }""")
            await page.wait_for_timeout(120)
            shown_again = await page.evaluate(snap)
            assert shown_again["marks"] == 108 and shown_again["tail"] == base["tail"] and shown_again["obs"]["scans"] == base["obs"]["scans"], shown_again
            assert shown_again["edges"] == base["edges"] and shown_again["saved"] == base["saved"], shown_again
            print("OK    beats off hides all guides without remeasure/redraw loop or data change; same measured sweep; on restores identical tail positions", flush=True)
            # 旋转/改变宽度可能重排版与重适配，但固定精度测量与拍线位置不变，也不能再起重建循环。
            await page.set_viewport_size({"width": 430, "height": 900})
            await page.wait_for_timeout(1000)
            resized = await page.evaluate(snap)
            await page.wait_for_timeout(800)
            settled = await page.evaluate(snap)
            assert settled["obs"] == resized["obs"] and settled["marks"] == 108 and settled["tail"] == base["tail"], (resized, settled)
            assert settled["edges"] == base["edges"] and settled["canvases"] == base["canvases"], "resize does not remeasure row ends or repopulate canvas cache"
            assert not errors, errors
            print("OK    resize recomputes display fit only; row-end guides stay fixed and no render loop starts", flush=True)
            await browser.close()
    finally:
        server.shutdown()

asyncio.run(main())