"""Real-Chromium UI test of course/index.html: overflow at 4 window sizes, full exam flow, encrypted result decrypted with the system key."""
import json, pathlib, sys
sys.path.insert(0, "<<YB_HOME_FWD>>/ppe-tracker")
import eod_intake
from playwright.sync_api import sync_playwright
URL = pathlib.Path("<<YB_HOME_FWD>>/whatsapp-mcp/research/eod-course/course/index.html").as_uri() + "?test=1"
OUT = pathlib.Path("<<YB_HOME_FWD>>/whatsapp-mcp/research/eod-course/notes/shots"); OUT.mkdir(exist_ok=True)
OVER = """() => { const vw=document.documentElement.clientWidth, bad=[];
  document.querySelectorAll('body *').forEach(e=>{ if(!e.offsetParent && getComputedStyle(e).position!=='fixed') return; const r=e.getBoundingClientRect();
   if(r.width>0 && (r.right>vw+1 || r.left<-1) && !e.closest('.sky,.bg,canvas,.cloud,.bird,.sun')) bad.push(e.tagName+'.'+e.className+' '+Math.round(r.left)+'..'+Math.round(r.right)); });
  return {vw, sw:document.documentElement.scrollWidth, bad:bad.slice(0,6)} }"""
sent = []
with sync_playwright() as p:
    b = p.chromium.launch()
    for w, h in ((390, 844), (768, 1024), (1280, 800), (1920, 1080)):
        pg = b.new_page(viewport={"width": w, "height": h}); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: m.type == "error" and errs.append(m.text))
        pg.route("https://ntfy.sh/**", lambda r: (sent.append(r.request.post_data_buffer), r.fulfill(status=200, body="{}")))
        pg.goto(URL); pg.wait_for_timeout(500)
        pg.screenshot(path=str(OUT / f"v2_{w}_learn.png"))
        rep = {"learn": pg.evaluate(OVER)}
        # a chapter with images
        pg.click("#ltabs button:nth-child(3)"); pg.click("#chlist button:nth-child(3)"); pg.wait_for_timeout(300)
        rep["learn_ch"] = pg.evaluate(OVER); pg.screenshot(path=str(OUT / f"v2_{w}_chapter.png"), full_page=False)
        pg.click("#toExam"); pg.wait_for_timeout(300)
        pg.click(".stages button:nth-child(1)"); pg.wait_for_timeout(200)           # no name -> must refuse
        assert pg.locator("#f_name").evaluate("e=>e.style.borderColor") != "", "name required"
        pg.fill("#f_name", "בודק מערכת"); pg.fill("#f_role", "בדיקה")
        pg.click(".stages button:nth-child(1)"); pg.wait_for_timeout(200)
        pg.screenshot(path=str(OUT / f"v2_{w}_q.png")); rep["q"] = pg.evaluate(OVER)
        n = 0
        while pg.locator(".g-opt").count():
            qtext = pg.locator(".g-q").inner_text()
            pg.locator(".g-opt").nth(n % 4).click(); n += 1
            if n == 2: pg.screenshot(path=str(OUT / f"v2_{w}_fb.png")); rep["fb"] = pg.evaluate(OVER)
            pg.click("#nxt"); pg.wait_for_timeout(60)
        pg.wait_for_selector("#sendst"); pg.wait_for_timeout(1500)
        rep["send"] = pg.locator("#sendst").inner_text(); pg.screenshot(path=str(OUT / f"v2_{w}_result.png")); rep["result"] = pg.evaluate(OVER)
        pg.click("#resBtn"); pg.wait_for_timeout(300); rep["results"] = pg.evaluate(OVER); pg.screenshot(path=str(OUT / f"v2_{w}_results.png"))
        with pg.expect_download() as d:
            pg.click("#saveBtn2")
        dl = d.value; rep["download"] = dl.suggested_filename; dl.save_as(str(OUT / f"dl_{w}.html"))
        print(w, "ERRORS:", errs); 
        for k, v in rep.items(): print("  ", k, v)
        pg.close()
    b.close()
print("captured sends:", len(sent))
p = eod_intake.decrypt(sent[0]); print(eod_intake.message(p)); print("answers in payload:", len(p["stage"]["answers"]), "| person:", p["person"]["name"], "| test:", p["test"])
