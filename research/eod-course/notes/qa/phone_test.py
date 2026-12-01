"""Chromium mobile-device emulation (touch, DPR, mobile UA) of the course; screenshots + overflow/tap-target checks."""
import pathlib
from playwright.sync_api import sync_playwright
URL = pathlib.Path("<<YB_HOME_FWD>>/whatsapp-mcp/research/eod-course/course/index.html").as_uri() + "?test=1"
OUT = pathlib.Path("<<YB_HOME_FWD>>/whatsapp-mcp/research/eod-course/notes/shots")
JS = """() => { const vw=document.documentElement.clientWidth, bad=[], small=[];
 document.querySelectorAll('body *').forEach(e=>{ if(!e.offsetParent && getComputedStyle(e).position!=='fixed') return; const r=e.getBoundingClientRect();
  if(r.width>0 && (r.right>vw+1||r.left<-1) && !e.closest('.sky,.bg,canvas,.cloud,.bird,.sun')) bad.push(e.tagName+'.'+e.className+' '+Math.round(r.left)+'..'+Math.round(r.right));
  if(e.matches('button,a,.g-opt') && r.width>0 && (r.height<40)) small.push(e.tagName+'.'+e.className+' h'+Math.round(r.height)); });
 return {vw, sw:document.documentElement.scrollWidth, bad:bad.slice(0,6), small:small.slice(0,8), fs:getComputedStyle(document.body).fontSize} }"""
with sync_playwright() as p:
    b = p.chromium.launch()
    for name in ("Pixel 7", "iPhone 13", "Galaxy S9+"):
        ctx = b.new_context(**p.devices[name]); pg = ctx.new_page(); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(URL); pg.wait_for_timeout(600)
        tag = name.replace(" ", "")
        pg.screenshot(path=str(OUT / f"ph_{tag}_learn.png")); r = {"learn": pg.evaluate(JS)}
        pg.tap("#ltabs button:nth-child(1)"); pg.tap("#chlist button:nth-child(3)"); pg.wait_for_timeout(300)
        pg.screenshot(path=str(OUT / f"ph_{tag}_chapter.png")); r["chapter"] = pg.evaluate(JS)
        pg.tap("#toExam"); pg.wait_for_timeout(300)
        pg.fill("#f_name", "בודק"); pg.tap(".stages button:nth-child(1)"); pg.wait_for_timeout(300)
        pg.screenshot(path=str(OUT / f"ph_{tag}_q.png")); r["q"] = pg.evaluate(JS)
        pg.locator(".g-opt").nth(1).tap(); pg.wait_for_timeout(300); pg.screenshot(path=str(OUT / f"ph_{tag}_fb.png")); r["fb"] = pg.evaluate(JS)
        print(name, "errors:", errs)
        for k, v in r.items(): print("  ", k, v)
        ctx.close()
    b.close()
