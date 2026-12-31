import json
import threading
import unittest
import urllib.request
from urllib.error import HTTPError
from judge_demo import create_server, FIXTURE

class JudgeDemoTests(unittest.TestCase):
    def setUp(self):
        self.server = create_server(0, enabled=True)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = "http://127.0.0.1:" + str(self.server.server_port)
    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
    def request(self,path,method="GET",status=200):
        req=urllib.request.Request(self.base+path,method=method)
        try:
            response=urllib.request.urlopen(req,timeout=2)
        except HTTPError as e:
            response=e
        with response:
            self.assertEqual(response.status,status)
            self.assertEqual(response.headers["Cache-Control"],"no-store")
            self.assertEqual(response.headers["X-Content-Type-Options"],"nosniff")
            return response.read()
    def test_default_disabled(self):
        with self.assertRaises(ValueError):create_server(0)
        self.assertEqual(self.server.server_address[0],"127.0.0.1")
    def test_exact_fixture_no_owner_data(self):
        actual=json.loads(self.request("/api/demo"))
        self.assertEqual(actual,FIXTURE)
        self.assertFalse(actual["connectorCertified"])
        self.assertFalse(actual["receiptCertified"])
        self.assertEqual(set(actual),{"schema","mode","connectorCertified","receiptCertified","steps"})
        for step in actual["steps"]:
            self.assertEqual(set(step),{"label","epoch","state"})
        self.assertIn(b"Local fixture only",self.request("/"))
    def test_owner_api_absent_and_no_mutations(self):
        for path in ("/api/repos","/api/command","/api/jobs/"+24*"a","/api/demo?repo=example"):
            self.request(path,status=404)
        for method in ("POST","PUT","PATCH","DELETE","OPTIONS","TRACE","CONNECT"):
            self.request("/api/demo",method,status=405)
        self.assertEqual(self.request("/",method="HEAD"),b"")
        self.assertEqual(json.loads(self.request("/api/demo")),FIXTURE)
