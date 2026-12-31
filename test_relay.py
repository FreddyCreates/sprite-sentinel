import json, multiprocessing as mp, sqlite3, tempfile, threading, time, unittest, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from pocket_voice import Store, GitHubConnector, run_job, parse, NotReady, Conflict, clean_url, sha, Handler

REPO='winter/relay'
class Fixture(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        self.server.calls.append((self.path,self.headers.get('Authorization')))
        if self.path=='/v1/gateway/list':
            if hasattr(self.server,'discovery_entered'):self.server.discovery_entered.set()
            time.sleep(getattr(self.server,'discovery_delay',0))
            body={'connections':[{'gateway_base_url':self.server.gate+'/github/test'}]}
        elif '/issues?' in self.path:
            time.sleep(getattr(self.server,'issues_delay',0))
            if hasattr(self.server,'issues_entered'):self.server.issues_entered.set()
            body=[{'number':4,'title':'Check retry lease','updated_at':'2026-12-29T00:00:00Z','state':'open'},{'number':8,'title':'PR excluded','updated_at':'2026-12-29T00:00:00Z','state':'open','pull_request':{}}]
        elif '/pulls?' in self.path:
            self.server.entered.set()
            if self.server.block_pulls:self.server.release.wait(6)
            body=[{'number':8,'title':'Improve checkpoint','updated_at':'2026-12-29T00:00:00Z','state':'open'}]
        else:
            self.send_error(404);return
        if self.server.bad: body={'unexpected':'payload'}
        content=json.dumps(body).encode();self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(content)));self.end_headers();self.wfile.write(content)
def child(db,gate,id,crash=None,lease=20):
    run_job(Store(db,[REPO]),GitHubConnector(gate,fixture=True),id,crash_after=crash,lease=lease)
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.db=str(Path(self.tmp.name)/'relay.sqlite');self.s=Store(self.db,[REPO])
        self.http=ThreadingHTTPServer(('127.0.0.1',0),Fixture); self.http.gate=f'http://127.0.0.1:{self.http.server_port}/v1/gateway';self.http.calls=[];self.http.block_pulls=False;self.http.entered=threading.Event();self.http.release=threading.Event();self.http.bad=False
        threading.Thread(target=self.http.serve_forever,daemon=True).start()
    def tearDown(self):
        self.http.release.set();self.http.shutdown();self.http.server_close();self.tmp.cleanup()
    def process(self,id,crash=None,lease=20):
        p=mp.get_context('spawn').Process(target=child,args=(self.db,self.http.gate,id,crash,lease));p.start();return p
    def test_voice_grammar(self):
        self.assertEqual(parse('review winter slash relay issues only',[REPO]),{'command':'new','repo':REPO,'mode':'issues'})
        self.assertEqual(parse('pull requests only',[REPO]),{'command':'switch','mode':'pulls'})
        for bad in ['review other/repo','curl http://example.com','review winter/relay and delete issues','review ../../bad']:
            with self.assertRaises(ValueError):parse(bad,[REPO])
    def test_connector_origin_fence(self):
        for malicious in ['https://evil.example/v1/gateway/github','http://127.0.0.1:9/v1/gateway/github','https://api.sprites.dev/v1/gateway/github/../../secret','https://api.sprites.dev/v1/gateway/github?x=1','https://api.sprites.dev/v1/gateway/github-malicious']:
            with self.assertRaises(NotReady): clean_url(malicious,'https://api.sprites.dev/v1/gateway')
    def test_actual_process_exit_and_resume(self):
        id=self.s.new(REPO,'both')
        p=self.process(id,'issues');p.join(10);self.assertEqual(p.exitcode,73)
        # Time advance is explicit test fixture only. The real worker waits for its lease.
        with sqlite3.connect(self.db) as db: db.execute('UPDATE jobs SET lease=? WHERE id=?',(time.time()-1,id))
        b=self.process(id);b.join(10);self.assertEqual(b.exitcode,0)
        d=self.s.status(id);self.assertEqual(d['state'],'complete');self.assertEqual(sha(d['receipt']['payload']),d['receipt']['sha256'])
        self.assertEqual([e['kind'] for e in d['receipt']['payload']['evidence']],['issues','pulls'])
        self.assertEqual(sum('/issues?' in u for u,a in self.http.calls),1);self.assertTrue(all(a is None for u,a in self.http.calls))
        # Terminal mission does not repeat; exact receipt survives restart.
        b=self.process(id);b.join(10);self.assertEqual(b.exitcode,0);self.assertEqual(Store(self.db,[REPO]).status(id)['receipt'],d['receipt'])
        self.assertEqual(len(d['receipt']['payload']['evidence'][0]['items']),1)
    def test_interrupt_inflight_and_fence(self):
        id=self.s.new(REPO,'both'); self.http.block_pulls=True
        p=self.process(id);self.assertTrue(self.http.entered.wait(10))
        self.s.control(id,'switch','issues')
        other=self.process(id);other.join(10);self.assertEqual(other.exitcode,0)
        self.http.release.set();p.join(10);self.assertEqual(p.exitcode,0)
        d=self.s.status(id);self.assertEqual((d['state'],d['epoch'],d['mode']),('complete',2,'issues'))
        self.assertEqual([x['kind'] for x in d['receipt']['payload']['evidence']],['issues'])
        self.assertEqual(sum('/issues?' in u for u,a in self.http.calls),1)
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM receipts').fetchone()[0],1)
            self.assertEqual(db.execute('SELECT count(*) FROM step WHERE kind="pulls"').fetchone()[0],0)
    def test_unavailable_pause(self):
        self.http.bad=True;id=self.s.new(REPO,'both');self.assertFalse(run_job(self.s,GitHubConnector(self.http.gate,fixture=True),id));self.assertEqual(self.s.status(id)['state'],'paused')
        self.http.bad=False;self.s.control(id,'resume');self.assertTrue(run_job(self.s,GitHubConnector(self.http.gate,fixture=True),id))
    def test_pause_cancel_and_same_owner(self):
        id=self.s.new(REPO,'both');self.s.control(id,'pause');self.assertIsNone(self.s.claim(id));self.s.control(id,'resume');j=self.s.claim(id)
        self.s.control(id,'cancel')
        with self.assertRaises(Conflict):self.s.finish(j)
        self.assertIsNone(self.s.status(id)['receipt'])
    def test_parallel_lease_exclusive(self):
        id=self.s.new(REPO,'both');results=[];barrier=threading.Barrier(8)
        def attempt():barrier.wait();results.append(self.s.claim(id))
        threads=[threading.Thread(target=attempt) for _ in range(8)]
        for t in threads:t.start()
        for t in threads:t.join()
        self.assertEqual(sum(bool(r) for r in results),1)
    def test_command_reference_replay_atomic(self):
        ref='003e89d544a1a98da4d3a113'
        id=self.s.command(ref,None,'review winter/relay')
        self.assertEqual(self.s.command(ref,None,'review winter/relay'),id)
        with self.assertRaises(Conflict):self.s.command(ref,None,'review winter/relay issues only')
        ref='102e89d544a1a98da4d3a113'
        self.s.command(ref,id,'pause');self.s.command(ref,id,'pause')
        self.assertEqual(self.s.status(id)['epoch'],2);self.assertEqual(len(self.s.jobs()),1)
    def test_real_http_owner_and_replayed_command(self):
        http=ThreadingHTTPServer(('127.0.0.1',0),Handler);http.store=self.s;http.token='a'*40
        threading.Thread(target=http.serve_forever,daemon=True).start();base='http://127.0.0.1:'+str(http.server_port)
        def call(path,data=None,auth=True):
            headers={'Authorization':'Bearer '+http.token} if auth else {}
            if data is not None:headers['Content-Type']='application/json'
            with urllib.request.urlopen(urllib.request.Request(base+path,data=json.dumps(data).encode() if data is not None else None,headers=headers),timeout=3) as r:return json.load(r)
        try:
            with self.assertRaises(urllib.error.HTTPError) as e:call('/api/repos',auth=False)
            self.assertEqual(e.exception.code,401)
            d={'ref':'12decdd0c8b400f3e4b3f555','phrase':'Review winter slash relay','job':None}
            one=call('/api/command',d);two=call('/api/command',d)
            self.assertEqual(one['id'],two['id']);self.assertEqual(len(call('/api/repos')['missions']),1)
            self.assertEqual(call('/api/jobs/'+one['id'])['epoch'],1)
            with self.assertRaises(urllib.error.HTTPError) as e:call('/api/jobs/'+one['id'],auth=False)
            self.assertEqual(e.exception.code,401)
        finally:http.shutdown();http.server_close()
    def test_slow_discovery_then_read_natural_lease(self):
        self.http.discovery_delay=11; self.http.issues_delay=11; self.http.issues_entered=threading.Event()
        id=self.s.new(REPO,'issues'); start=time.monotonic(); result=[]
        t=threading.Thread(target=lambda:result.append(run_job(self.s,GitHubConnector(self.http.gate,fixture=True),id)))
        t.start()
        # A competing worker checks after the original 20s lease would have expired.
        time.sleep(20.4); self.assertIsNone(self.s.claim(id))
        t.join(8); elapsed=time.monotonic()-start; self.assertFalse(t.is_alive()); self.assertEqual(result,[True])
        self.assertGreater(elapsed,21); self.assertLess(elapsed,29)
        d=self.s.status(id);self.assertEqual(d['state'],'complete')
        self.assertEqual(sha(d['receipt']['payload']),d['receipt']['sha256'])
        self.assertEqual(sum(e['event']=='claim' for e in d['events']),1)
        self.assertEqual(len(self.http.calls),2)
        print(f'natural slow connector: {elapsed:.3f}s / 2 GETs / 1 receipt',flush=True)
    def test_cancel_during_discovery_no_repository_read(self):
        self.http.discovery_delay=1;self.http.discovery_entered=threading.Event()
        id=self.s.new(REPO,'issues');result=[]
        t=threading.Thread(target=lambda:result.append(run_job(self.s,GitHubConnector(self.http.gate,fixture=True),id)))
        t.start();self.assertTrue(self.http.discovery_entered.wait(3))
        self.s.control(id,'cancel');t.join(4);self.assertFalse(t.is_alive())
        self.assertEqual(result,[False]);d=self.s.status(id);self.assertEqual(d['state'],'cancelled')
        self.assertIsNone(d['receipt']);self.assertEqual(len(self.http.calls),1)
        self.assertEqual(self.http.calls[0][0],'/v1/gateway/list')
    def test_renew_rejects_superseded_worker(self):
        id=self.s.new(REPO,'issues');j=self.s.claim(id);self.s.control(id,'pause')
        with self.assertRaises(Conflict):self.s.renew(j)
        self.s.control(id,'resume');fresh=self.s.claim(id)
        with self.assertRaises(Conflict):self.s.renew(j)
        self.s.renew(fresh)
    def test_duplicate_result_denied(self):
        id=self.s.new(REPO,'issues');self.assertTrue(run_job(self.s,GitHubConnector(self.http.gate,fixture=True),id));self.assertFalse(run_job(self.s,GitHubConnector(self.http.gate,fixture=True),id))
        with self.assertRaises(Conflict):self.s.control(id,'resume')
if __name__=='__main__':unittest.main(verbosity=2)
