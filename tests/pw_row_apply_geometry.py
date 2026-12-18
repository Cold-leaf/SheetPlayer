"""v134：标小节时向上拉长一条竖线，再「应用到整行」，同行其余竖线也要上端对齐。
合成两页 PDF，直接运行真实面板与拖拽/撤销/持久化；不依赖本机曲库。
"""
import asyncio, functools, http.server, pathlib, threading
from playwright.async_api import async_playwright

ROOT = pathlib.Path(__file__).resolve().parents[1]
WIDTH, HEIGHT = 612, 792
ROW1 = (7, 8, 9)
ROW2 = (10, 11)

def two_page_pdf():
    """最小两页 PDF，只作可渲染空白页；界面坐标由谱面标注提供。"""
    stream = b"0.96 g 0 0 612 792 re f"
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 >>"]
    objs += [b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << >> /Contents 5 0 R >>",
             b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << >> /Contents 6 0 R >>"]
    objs += [f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream"] * 2
    data, offsets = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"), []
    for i, obj in enumerate(objs, 1):
        offsets.append(len(data)); data += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(data); data += f"xref\n0 {len(objs)+1}\n0000000000 65535 f \n".encode()
    for off in offsets: data += f"{off:010d} 00000 n \n".encode()
    data += f"trailer\n<< /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(data)

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass

async def main():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch()
            ctx = await browser.new_context(viewport={"width": 1500, "height": 1000})
            page = await ctx.new_page()
            errors = []; page.on("pageerror", lambda e: errors.append(str(e)))
            await page.goto(f"http://127.0.0.1:{srv.server_port}/player.html?direct=1")
            await page.set_input_files("#fPdf", {"name": "row-apply-geometry.pdf", "mimeType": "application/pdf", "buffer": two_page_pdf()})
            await page.wait_for_function("()=>boxes[1] && boxes[2] && pdf && pdf.numPages===2")
            await page.evaluate("""() => {
              $("chkSnapX").checked=false; $("chkAlignY").checked=false;
              METER=[{sig:[4,4],ranges:[]}]; TEMPO=[{m:1,bpm:null}]; BEATS={}; E=[]; FORM=[]; repeats=0;
              // 两行各一组：组内底端相同但顶端/高度不同；下行与上行留出间隔。另一页独立。
              M=[
                {page:1,nx:.12,ny:.18,m:7,h:.42}, {page:1,nx:.35,ny:.21,m:8,h:.39}, {page:1,nx:.58,ny:.21,m:9,h:.39},
                {page:1,nx:.12,ny:.72,m:10,h:.10}, {page:1,nx:.46,ny:.72,m:11,h:.10},
                {page:2,nx:.12,ny:.18,m:12,h:.30} ];
              $("mode").value="mark"; syncNext(); layout();
            }""")
            ph = await page.evaluate("boxes[1].clientHeight")
            async def model(): return await page.evaluate("M.map(x=>({m:x.m,page:x.page,nx:x.nx,ny:x.ny,h:x.h}))")
            async def style(m): return await page.evaluate("(m)=>[mkEl.get(mkByM.get(m)).style.top,mkEl.get(mkByM.get(m)).style.height]", m)
            original = await model()
            hist0 = await page.evaluate("hist.length")
            # 真实拖拽第 7 条的顶边向上；底端固定，高度随之增加。
            r7 = await page.locator('.mk[data-m="7"]').bounding_box()
            x7 = r7["x"] + r7["width"] / 2
            bottom7 = (r7["y"] + r7["height"])
            await page.mouse.move(x7, r7["y"] + 3); await page.mouse.down()
            await page.mouse.move(x7, r7["y"] - 55, steps=8); await page.mouse.up()
            await page.wait_for_timeout(180)
            dragged = await model(); a = dragged[0]
            assert a["ny"] < original[0]["ny"] - 55/ph + .002 and a["ny"] + a["h"] > .599 and abs(a["ny"] + a["h"] - .6) < .003, (a,ph)
            assert dragged[1:] == original[1:], "只拖小节 7 的顶边，不改其他竖线"
            assert abs(float((await style(7))[0][:-1])/100 - a["ny"]) < 1e-5, "DOM 顶边随拖拽同步（百分数保留五位小数）"
            el = await page.locator('.mk[data-m="7"]').bounding_box()
            assert abs((el["y"] + el["height"]) - bottom7) < 1.1, "实际拖拽钉住底端"
            await page.mouse.click(el["x"] + el["width"]/2, el["y"] + el["height"]/2)
            await page.wait_for_function("()=>$('panel').style.display==='block' && $('pH')")
            assert await page.locator("#pHAll").get_attribute("title") == "顶端和高度都沿用当前竖线"
            await page.click("#pHAll")
            await page.wait_for_timeout(220)
            applied = await model(); a = applied[0]
            assert all(x["ny"] == a["ny"] and x["h"] == a["h"] for x in applied[:3]), (applied, dragged)
            assert all(abs(x["ny"] + x["h"] - (a["ny"] + a["h"])) < 1e-10 for x in applied[:3]), (applied, a)
            assert abs(a["ny"] + a["h"] - .6) < .004, (a,ph)
            styles = [await style(m) for m in ROW1]
            assert len(set(tuple(s) for s in styles)) == 1, styles
            assert applied[3:] == original[3:], "下一行及其他页的顶端和高度沿用原值"
            assert "整行 3 条" in await page.locator("#msg").inner_text()
            print("OK    upward drag of bar 7, then row apply: bars 7/8/9 share the raised top and fixed bottom; other rows/pages unchanged", flush=True)
            # 第一次撤销撤回整行应用，不退回拖拽；继续撤销回到拖拽前。
            await page.evaluate("undo()"); await page.wait_for_timeout(100)
            undone = await model()
            assert undone[1:3] == original[1:3] and undone[0]["ny"] == a["ny"] and applied[0]["h"] == a["h"], (undone, a, original)
            while await page.evaluate("hist.length") > hist0:
                await page.evaluate("undo()"); await page.wait_for_timeout(50)
            assert await model() == original, "连续撤销恢复拖拽前所有数据"
            print("OK    undo reverts the row application separately from the drag, and can restore original geometry", flush=True)
            # 通过面板直接改高度（比拖动前新的底端更长），再应用到整行：7/8/9 顶端与底端仍一起变。
            r7 = await page.locator('.mk[data-m="7"]').bounding_box()
            await page.mouse.move(r7["x"] + r7["width"]/2, r7["y"] + 3); await page.mouse.down()
            await page.mouse.move(r7["x"] + r7["width"]/2, r7["y"] - 55, steps=6); await page.mouse.up(); await page.wait_for_timeout(140)
            el = await page.locator('.mk[data-m="7"]').bounding_box()
            await page.mouse.click(el["x"] + el["width"]/2, el["y"] + el["height"]/2)
            await page.wait_for_function("()=>$('panel').style.display==='block' && $('pH')")
            target = round(ph * .56)
            await page.locator("#pH").fill(str(target)); await page.locator("#pHAll").click(); await page.wait_for_timeout(200)
            changed = await model(); a2 = changed[0]
            assert a2["ny"] == a["ny"] and abs(a2["h"] - target/ph) < 1e-9, (a2,a,target,ph)
            assert abs(a2["ny"] + a2["h"] - (a["ny"] + target/ph)) < 1e-9 and a2["h"] > a["h"], (a2,a,target,ph)
            assert all(x["ny"] == a2["ny"] and x["h"] == a2["h"] for x in changed[:3]), changed[:3]
            assert changed[3:] == original[3:], changed[3:]
            dom = await page.evaluate("M.filter(x=>x.page===1).map(x=>{const r=mkEl.get(x).getBoundingClientRect();return [x.m,r.top,r.bottom]})")
            assert max(g[1] for g in dom[:3])-min(g[1] for g in dom[:3]) < .1 and max(g[2] for g in dom[:3])-min(g[2] for g in dom[:3]) < .1, dom
            print("OK    editing the height field and applying also extends the entire row downwards with top aligned", flush=True)
            # 等到自动保存落盘，再重新导入同一份谱面检查恢复的是整行新几何。
            await page.evaluate("flushSave()")
            await page.reload()
            await page.wait_for_function("()=>!!LS")
            await page.set_input_files("#fPdf", {"name": "row-apply-geometry.pdf", "mimeType": "application/pdf", "buffer": two_page_pdf()})
            await page.wait_for_function("()=>boxes[1] && boxes[2] && M.length===6")
            restored = await model()
            for old, new in zip(restored, changed):
                assert old["m"] == new["m"] and abs(old["ny"]-new["ny"]) < 1e-12 and abs(old["h"]-new["h"]) < 1e-12, (old,new)
            assert not errors, errors
            print("OK    saved and reopened: both the raised top and extended bottom persist for every bar in the row", flush=True)
            await browser.close()
    finally:
        srv.shutdown()

asyncio.run(main())