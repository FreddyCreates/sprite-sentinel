import copy,json,threading,tempfile,unittest,urllib.request
from types import SimpleNamespace
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer
from pathlib import Path
from pocket_voice import Store,Handler,GitHubConnector,run_job,sha,service,REPO as REPO_PATTERN
from sentinel_digest import build_digest,DigestUnavailable
from test_relay import Fixture,REPO

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=Store(Path(self.tmp.name)/"ledger.sqlite",[REPO])
        self.fixture=ThreadingHTTPServer(("127.0.0.1",0),Fixture)
        self.fixture.gate=f"http://127.0.0.1:{self.fixture.server_port}/v1/gateway"
        self.fixture.calls=[];self.fixture.entered=threading.Event();self.fixture.block_pulls=False;self.fixture.bad=False
        threading.Thread(target=self.fixture.serve_forever,daemon=True).start()
        self.api=ThreadingHTTPServer(("127.0.0.1",0),Handler);self.api.store=self.store;self.api.token="x"*40
        threading.Thread(target=self.api.serve_forever,daemon=True).start()
    def tearDown(self):
        self.api.shutdown();self.api.server_close();self.fixture.shutdown();self.fixture.server_close();self.tmp.cleanup()
    def call(self,id,auth=True,expected=200):
        req=urllib.request.Request(f"http://127.0.0.1:{self.api.server_port}/api/jobs/{id}/digest",headers={"Authorization":"Bearer "+self.api.token} if auth else {})
        try:r=urllib.request.urlopen(req,timeout=3)
        except HTTPError as e:r=e
        with r:self.assertEqual(r.status,expected);return json.load(r)
    def complete(self):
        ident=self.store.new(REPO,"both");self.assertTrue(run_job(self.store,GitHubConnector(self.fixture.gate,fixture=True),ident))
        return ident
    def test_owner_entrypoint_rejects_nonlocal_or_multiple_repo(self):
        self.assertFalse(REPO_PATTERN.fullmatch("./name"))
        self.assertFalse(REPO_PATTERN.fullmatch("owner/.."))
        for host,repos in (("0.0.0.0",[REPO]),("127.0.0.1",[REPO,"other/project"])):
            with self.assertRaisesRegex(ValueError,"requires loopback"):
                service(SimpleNamespace(fixture=False,host=host,repo=repos))
    def test_authenticated_exact_completed_digest_readonly(self):
        ident=self.complete();before=list(self.fixture.calls)
        self.call(ident,False,401);d=self.call(ident)
        self.assertEqual(d["sha256"],self.store.status(ident)["receipt"]["sha256"])
        self.assertIn("local HTTP fixture",d["text"]);self.assertIn("#4 Check retry lease",d["text"]);self.assertIn("#8 Improve checkpoint",d["text"])
        self.assertNotIn("PR excluded",d["text"]);self.assertNotIn(ident,d["text"]);self.assertFalse(d["platformAttestation"])
        self.assertEqual(self.call(ident),d);self.assertEqual(self.fixture.calls,before)
    def test_unfinished_and_removed_scope_denied(self):
        ident=self.store.new(REPO,"issues");self.call(ident,expected=409)
        with self.assertRaises(DigestUnavailable):build_digest(self.store.status(self.complete()),{"other/repo"})
    def test_corrupt_or_wrong_scope_held(self):
        ident=self.complete();s=self.store.status(ident)
        a=copy.deepcopy(s);a["receipt"]["payload"]["repo"]="other/repo"
        with self.assertRaises(DigestUnavailable):build_digest(a,{REPO})
        a["receipt"]["sha256"]=sha(a["receipt"]["payload"])
        with self.assertRaises(DigestUnavailable):build_digest(a,{REPO})
        b=copy.deepcopy(s);b["receipt"]["payload"]["evidence"][0]["items"][0]["title"]="Title\nsecond\u202e"
        b["receipt"]["sha256"]=sha(b["receipt"]["payload"])
        self.assertIn("Title second",build_digest(b,{REPO})["text"])
