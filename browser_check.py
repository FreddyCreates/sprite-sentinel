"""Actual browser, real HTTP API, isolated fixture source. Does not contact GitHub or speech provider."""
import json, os, tempfile, threading, time
from pathlib import Path
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright
from pocket_voice import Handler, Store, GitHubConnector, run_job
from test_relay import Fixture, REPO
def check():
  with tempfile.TemporaryDirectory() as d:
    s=Store(Path(d)/'db.sqlite',[REPO])
    gh=ThreadingHTTPServer(('127.0.0.1',0),Fixture);gh.gate=f'http://127.0.0.1:{gh.server_port}/v1/gateway';gh.calls=[];gh.block_pulls=True;gh.entered=threading.Event();gh.release=threading.Event();gh.bad=False
    threading.Thread(target=gh.serve_forever,daemon=True).start()
    api=ThreadingHTTPServer(('127.0.0.1',0),Handler);api.store=s;api.token='x'*40
    threading.Thread(target=api.serve_forever,daemon=True).start()
    base=f'http://127.0.0.1:{api.server_port}'
    with sync_playwright() as p:
      browser=p.chromium.launch(executable_path=os.environ['CHROMIUM_PATH'],args=['--no-sandbox'])
      for width in (390,1280):
        page=browser.new_page(viewport={'width':width,'height':900});errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(base);page.locator('#cap').fill(api.token);page.locator('#connect').click();page.get_by_text('Owner verified').wait_for()
        page.locator('#phrase').fill('review winter slash relay');page.locator('#send').click();page.get_by_text('Instruction recorded').wait_for()
        job=s.jobs()[0]['id'];gh.entered.clear();gh.release.clear(); old=threading.Thread(target=run_job,args=(s,GitHubConnector(gh.gate,fixture=True),job));old.start();assert gh.entered.wait(5)
        page.locator('#phrase').fill('issues only');page.locator('#send').click();page.get_by_text('Instruction recorded').wait_for()
        assert s.status(job)['epoch']==2
        new=threading.Thread(target=run_job,args=(s,GitHubConnector(gh.gate,fixture=True),job));new.start();new.join(5);gh.release.set();old.join(5)
        page.get_by_text('COMPLETE · issues').wait_for(timeout=5000)
        page.get_by_text('#4 Check retry lease').wait_for()
        assert page.get_by_text('#8 Improve checkpoint').count()==0
        page.locator('#digestOpen').click()
        page.locator('#digestText').wait_for()
        digest=page.locator('#digestText').input_value()
        assert 'local HTTP fixture' in digest and '#4 Check retry lease' in digest and 'Improve checkpoint' not in digest
        assert job not in digest
        page.reload();page.locator('#cap').fill(api.token);page.locator('#connect').click()
        page.get_by_text('COMPLETE · issues').wait_for(timeout=5000)
        page.locator('#digestOpen').click();page.locator('#digestText').wait_for()
        assert page.locator('#digestText').input_value()==digest
        assert page.evaluate('document.documentElement.scrollWidth<=window.innerWidth')
        assert not errors,errors
        page.close();print(json.dumps({'viewport':width,'actual_http':True,'interrupted_epoch':2,'receipt':s.status(job)['receipt']['sha256'],'reload_recovered':True,'errors':errors,'overflow':False}))
      browser.close()
    assert all(auth is None for _,auth in gh.calls)
    api.shutdown();gh.shutdown()
if __name__=='__main__':check()
