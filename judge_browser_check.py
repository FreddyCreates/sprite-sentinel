"""Actual browser replay verification; only loopback HTTP."""
import os, threading
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
from judge_demo import create_server

def check():
    with create_server(0, enabled=True) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        base=f"http://127.0.0.1:{server.server_port}"
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.environ["CHROMIUM_PATH"],args=["--no-sandbox"])
            for width in (390,1280):
                page=browser.new_page(viewport={"width":width,"height":900})
                calls=[];errors=[]
                page.on("request",lambda r:calls.append((r.method,r.url)))
                page.on("pageerror",lambda e:errors.append(str(e)))
                page.goto(base)
                page.get_by_text("Local fixture only.",exact=True).wait_for()
                page.locator("#next").wait_for()
                for _ in range(5): page.locator("#next").click()
                assert page.locator("#epoch").inner_text()=="2"
                assert page.locator("#status").inner_text()=="complete"
                assert page.locator("#next").is_disabled()
                page.locator("#reset").click()
                assert page.locator("#status").inner_text()=="queued"
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                assert all(method=="GET" and urlsplit(url).netloc==urlsplit(base).netloc and urlsplit(url).path in ("/","/api/demo","/favicon.ico") for method,url in calls)
                assert not errors,errors
                page.close()
                print(f"PASS {width}px six-step replay, reset, no external requests or mutations")
            browser.close()
        server.shutdown();thread.join()
if __name__=="__main__":check()
