#!/usr/bin/env python3
"""Pocket Voice Relay: interruption-safe, scoped GitHub project briefing agent."""
import argparse, datetime, hashlib, hmac, json, os, re, secrets, sqlite3, sys, time, urllib.parse, urllib.request
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from concurrent.futures import ThreadPoolExecutor
from sentinel_digest import build_digest, DigestUnavailable

REPO=re.compile(r'^(?!\.{1,2}/)[A-Za-z0-9_.-]+/(?!\.{1,2}$)[A-Za-z0-9_.-]+$')
GATEWAYS={'https://api.sprites.dev/v1/gateway','http://sprite.internal/v1/gateway'}
MODES={'issues':('issues',),'pulls':('pulls',),'both':('issues','pulls')}
MAX_BYTES=2_000_000
class NotReady(Exception): pass
class Conflict(Exception): pass
def canon(v): return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=True)
def sha(v): return hashlib.sha256(canon(v).encode()).hexdigest()
def now(): return time.time()
def clean_url(base, gateway):
    # Discovery data is not authority to fetch arbitrary URLs.
    a,b=urllib.parse.urlsplit(base),urllib.parse.urlsplit(gateway)
    if (a.scheme,a.netloc)!=(b.scheme,b.netloc) or a.query or a.fragment or a.username or a.password: raise NotReady('invalid connector gateway')
    prefix=b.path.rstrip('/')+'/github'
    if a.path!=prefix and not re.fullmatch(re.escape(prefix)+r'/[A-Za-z0-9_-]+',a.path): raise NotReady('invalid GitHub connector base')
    return base.rstrip('/')
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): raise NotReady('connector redirect refused')
class GitHubConnector:
    def __init__(self,gateway='http://sprite.internal/v1/gateway',*,fixture=False):
        if gateway not in GATEWAYS:
            u=urllib.parse.urlsplit(gateway)
            if not fixture or u.scheme!='http' or u.hostname!='127.0.0.1' or not u.port or u.path!='/v1/gateway' or u.query or u.fragment: raise NotReady('unsupported gateway')
        self.gate=gateway; self.fixture=fixture
        self.opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    def get(self,url):
        try:
            r=self.opener.open(urllib.request.Request(url,headers={'Accept':'application/json','User-Agent':'PocketVoiceRelay/1'}),timeout=15)
            with r:
                if r.status!=200: raise NotReady('connector status '+str(r.status))
                data=r.read(MAX_BYTES+1)
                if len(data)>MAX_BYTES: raise NotReady('connector response exceeds limit')
                return json.loads(data)
        except (OSError,ValueError) as e: raise NotReady('connector read unavailable') from e
    def base(self):
        d=self.get(self.gate+'/list')
        connections=d.get('connections') if isinstance(d,dict) else None
        if not isinstance(connections,list): raise NotReady('connector discovery response invalid')
        candidates=[]
        for c in connections:
            if isinstance(c,dict) and isinstance(c.get('gateway_base_url'),str):
                try: candidates.append(clean_url(c['gateway_base_url'],self.gate))
                except NotReady: continue
        if len(set(candidates))!=1: raise NotReady('exactly one authorized GitHub connector is required')
        return candidates[0]
    def fetch(self,repo,kind,*,before_read=lambda:None):
        if not REPO.fullmatch(repo) or kind not in ('issues','pulls'): raise ValueError('invalid request')
        a,b=repo.split('/')
        before_read()
        url=self.base()+'/repos/'+urllib.parse.quote(a,safe='')+'/'+urllib.parse.quote(b,safe='')+'/'+kind+'?state=open&per_page=100'
        # Recheck ownership after discovery. A cancellation must not dispatch the next GET.
        before_read()
        value=self.get(url)
        if not isinstance(value,list): raise NotReady('invalid GitHub list')
        normalized=[]
        seen=set()
        for item in value:
            if not isinstance(item,dict): raise NotReady('invalid GitHub row')
            if kind=='issues' and 'pull_request' in item: continue
            n=item.get('number'); title=item.get('title'); updated=item.get('updated_at')
            if not isinstance(n,int) or isinstance(n,bool) or n<=0 or n in seen or not isinstance(title,str) or not isinstance(updated,str) or item.get('state')!='open': raise NotReady('invalid or duplicate GitHub row')
            try:
                dt=datetime.datetime.fromisoformat(updated.replace('Z','+00:00'))
                if dt.tzinfo is None or dt.timestamp()>now()+300: raise ValueError()
                age=max(0,int((now()-dt.timestamp())//86400))
            except (ValueError,OverflowError): raise NotReady('invalid GitHub update time')
            seen.add(n)
            normalized.append({'number':n,'title':title[:500],'updated_at':updated[:40],'days_since_update':age,'url':f'https://github.com/{a}/{b}/{"pull" if kind=="pulls" else "issues"}/{n}'})
        normalized.sort(key=lambda x:(-x['days_since_update'],x['number']))
        return {'kind':kind,'items':normalized,'window':'first 100 open rows; not an exhaustive count','observed_at':int(now()),'source':'local HTTP fixture' if self.fixture else 'Sprites GitHub connector'}
class Store:
    def __init__(self,path,allowed):
        self.path=str(path); self.allowed=frozenset(allowed)
        if not self.allowed or any(not REPO.fullmatch(x) for x in self.allowed): raise ValueError('configure exact repository allowlist')
        with self.connect() as db:
            db.executescript('''
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, repo TEXT NOT NULL, mode TEXT NOT NULL, epoch INTEGER NOT NULL, state TEXT NOT NULL, owner TEXT, lease REAL, created REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS step(job TEXT NOT NULL, epoch INTEGER NOT NULL, kind TEXT NOT NULL, data TEXT NOT NULL, PRIMARY KEY(job,epoch,kind));
            CREATE TABLE IF NOT EXISTS receipts(job TEXT NOT NULL, epoch INTEGER NOT NULL, payload TEXT NOT NULL, digest TEXT NOT NULL, PRIMARY KEY(job,epoch));
            CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT,job TEXT NOT NULL,epoch INTEGER NOT NULL,event TEXT NOT NULL,at REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS commands(ref TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, job TEXT NOT NULL);
            ''')
    def connect(self):
        db=sqlite3.connect(self.path,timeout=10,isolation_level=None); db.row_factory=sqlite3.Row; return db
    @contextmanager
    def tx(self):
        db=self.connect()
        try:
            db.execute('BEGIN IMMEDIATE'); yield db; db.commit()
        except BaseException: db.rollback(); raise
        finally: db.close()
    @staticmethod
    def event(db,id,epoch,event): db.execute('INSERT INTO events(job,epoch,event,at) VALUES(?,?,?,?)',(id,epoch,event,now()))
    def new(self,repo,mode):
        with self.tx() as db:return self._new(db,repo,mode)
    def _new(self,db,repo,mode):
        if repo not in self.allowed or mode not in MODES: raise ValueError('repository or mode not authorized')
        id=secrets.token_hex(12)
        db.execute('INSERT INTO jobs VALUES(?,?,?,1,"queued",NULL,NULL,?)',(id,repo,mode,now())); self.event(db,id,1,'queued')
        return id
    def control(self,id,command,mode=None):
        with self.tx() as db:self._control(db,id,command,mode)
    def _control(self,db,id,command,mode=None):
        job=db.execute('SELECT * FROM jobs WHERE id=?',(id,)).fetchone()
        if not job: raise ValueError('unknown mission')
        if job['state'] in ('complete','cancelled'): raise Conflict('mission terminal')
        if command=='resume':
            if job['state']!='paused': raise Conflict('not paused')
            epoch=job['epoch']; state='queued'; mode=job['mode']
        elif command in ('pause','cancel'):
            epoch=job['epoch']+1; mode=job['mode']; state={'pause':'paused','cancel':'cancelled'}[command]
        elif command=='switch' and mode in MODES:
            epoch=job['epoch']+1; state='queued'
        else: raise ValueError('unsupported command')
        # Copy only already committed, still-relevant reads for same repo and record them under new epoch.
        if command in ('pause','switch'):
            for kind in MODES[mode]:
                db.execute('INSERT OR IGNORE INTO step SELECT job,?,kind,data FROM step WHERE job=? AND epoch=? AND kind=?',(epoch,id,job['epoch'],kind))
        db.execute('UPDATE jobs SET mode=?,epoch=?,state=?,owner=NULL,lease=NULL WHERE id=?',(mode,epoch,state,id))
        self.event(db,id,epoch,command)
    def command(self,ref,job,phrase):
        if not isinstance(ref,str) or not re.fullmatch(r'[A-Za-z0-9_-]{16,80}',ref):raise ValueError('invalid command reference')
        op=parse(phrase,self.allowed); fingerprint=sha({'job':job,'op':op})
        with self.tx() as db:
            old=db.execute('SELECT fingerprint,job FROM commands WHERE ref=?',(ref,)).fetchone()
            if old:
                if old['fingerprint']!=fingerprint:raise Conflict('reference already used for a different instruction')
                return old['job']
            if op['command']=='new':id=self._new(db,op['repo'],op['mode'])
            else:
                if not isinstance(job,str) or not re.fullmatch('[a-f0-9]{24}',job):raise ValueError('select mission')
                id=job;self._control(db,id,op['command'],op.get('mode'))
            db.execute('INSERT INTO commands VALUES(?,?,?)',(ref,fingerprint,id))
            return id
    def jobs(self):
        with self.connect() as db:
            return [dict(j) for j in db.execute('SELECT id,repo,mode,epoch,state FROM jobs ORDER BY created DESC LIMIT 40')]
    def claim(self,id,lease=20):
        with self.tx() as db:
            j=db.execute('SELECT * FROM jobs WHERE id=?',(id,)).fetchone()
            if not j or j['state'] not in ('queued','running') or (j['state']=='running' and j['lease']>now()): return None
            worker=secrets.token_hex(16)
            db.execute('UPDATE jobs SET state="running",owner=?,lease=? WHERE id=?',(worker,now()+lease,id))
            self.event(db,id,j['epoch'],'claim')
            return dict(j)|{'owner':worker,'lease':now()+lease}
    def fence(self,db,j):
        row=db.execute('SELECT * FROM jobs WHERE id=?',(j['id'],)).fetchone()
        if not row or row['state']!='running' or row['epoch']!=j['epoch'] or row['owner']!=j['owner'] or row['lease']<=now(): raise Conflict('stale worker')
        return row
    def renew(self,j,lease=20):
        # Never revive an expired or superseded lease. Each bounded GET receives its own lease.
        with self.tx() as db:
            self.fence(db,j)
            db.execute('UPDATE jobs SET lease=? WHERE id=?',(now()+lease,j['id']))
    def saved(self,j,kind):
        with self.connect() as db:
            row=db.execute('SELECT data FROM step WHERE job=? AND epoch=? AND kind=?',(j['id'],j['epoch'],kind)).fetchone()
            return json.loads(row[0]) if row else None
    def save(self,j,kind,data):
        with self.tx() as db:
            self.fence(db,j)
            db.execute('INSERT INTO step VALUES(?,?,?,?) ON CONFLICT(job,epoch,kind) DO NOTHING',(j['id'],j['epoch'],kind,canon(data)))
            db.execute('UPDATE jobs SET lease=? WHERE id=?',(now()+20,j['id']))
            self.event(db,j['id'],j['epoch'],'checkpoint '+kind)
    def finish(self,j):
        with self.tx() as db:
            row=self.fence(db,j)
            parts=[]
            for kind in MODES[row['mode']]:
                s=db.execute('SELECT data FROM step WHERE job=? AND epoch=? AND kind=?',(j['id'],j['epoch'],kind)).fetchone()
                if not s: raise Conflict('incomplete checkpoint')
                parts.append(json.loads(s[0]))
            payload={'mission':j['id'],'epoch':j['epoch'],'repo':j['repo'],'mode':row['mode'],'evidence':parts}
            digest=sha(payload)
            db.execute('INSERT INTO receipts VALUES(?,?,?,?)',(j['id'],j['epoch'],canon(payload),digest))
            db.execute('UPDATE jobs SET state="complete",owner=NULL,lease=NULL WHERE id=?',(j['id'],))
            self.event(db,j['id'],j['epoch'],'complete')
            return payload,digest
    def fail(self,j):
        with self.tx() as db:
            self.fence(db,j)
            db.execute('UPDATE jobs SET state="paused",owner=NULL,lease=NULL WHERE id=?',(j['id'],))
            self.event(db,j['id'],j['epoch'],'connector unavailable; resume when ready')
    def status(self,id):
        with self.connect() as db:
            j=db.execute('SELECT id,repo,mode,epoch,state FROM jobs WHERE id=?',(id,)).fetchone()
            if not j: raise ValueError('unknown mission')
            receipt=db.execute('SELECT payload,digest FROM receipts WHERE job=? AND epoch=?',(id,j['epoch'])).fetchone()
            events=[dict(x) for x in db.execute('SELECT seq,epoch,event,at FROM events WHERE job=? ORDER BY seq DESC LIMIT 40',(id,))]
            return dict(j)|{'events':events[::-1],'receipt':None if not receipt else {'payload':json.loads(receipt[0]),'sha256':receipt[1]}}
def run_job(store,connector,id,*,lease=20,crash_after=None):
    j=store.claim(id,lease)
    if not j:return False
    try:
        for kind in MODES[j['mode']]:
            if store.saved(j,kind) is None:
                item=connector.fetch(j['repo'],kind,before_read=lambda:store.renew(j,lease))
                store.save(j,kind,item)
            if crash_after==kind: os._exit(73)
        store.finish(j)
        return True
    except Conflict:return False
    except NotReady:
        try: store.fail(j)
        except Conflict:pass
        return False
def parse(phrase,allowed):
    # No LLM, no remote text can command the agent. Exact voice vocabulary and explicit read-only scope.
    p=' '.join(str(phrase).strip().lower().split())
    if p in ('pause','resume','cancel'):return {'command':p}
    switches={'issues only':'issues','pull requests only':'pulls','both':'both','switch to issues':'issues','switch to pull requests':'pulls','switch to both':'both'}
    if p in switches:return {'command':'switch','mode':switches[p]}
    for repo in allowed:
        variants={repo.lower(),repo.lower().replace('/',' slash ')}
        for v in variants:
            for mode,suffix in (('both',''),('issues',' issues only'),('pulls',' pull requests only')):
                if p=='review '+v+suffix:return {'command':'new','repo':repo,'mode':mode}
    raise ValueError('Say review owner slash repo, pause, resume, issues only, pull requests only, both, or cancel')
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def respond(self,status,data,ctype='application/json'):
        payload=canon(data).encode() if ctype=='application/json' else data
        self.send_response(status)
        self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(payload)))
        self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Referrer-Policy','no-referrer'); self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers();self.wfile.write(payload)
    def authorized(self):
        match=hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+self.server.token)
        if not match:self.respond(401,{'error':'owner capability required'})
        return match
    def do_GET(self):
        if self.path=='/':
            self.respond(200,Path(__file__).with_name('index.html').read_bytes(),'text/html; charset=utf-8');return
        if not self.authorized():return
        if self.path=='/api/repos':self.respond(200,{'repositories':sorted(self.server.store.allowed),'missions':self.server.store.jobs()});return
        digest_path=re.fullmatch('/api/jobs/([a-f0-9]{24})/digest',self.path)
        if digest_path:
            try:
                status=self.server.store.status(digest_path[1])
                self.respond(200,build_digest(status,self.server.store.allowed))
            except DigestUnavailable:
                self.respond(409,{'error':'completed authorized receipt required'})
            except ValueError:
                self.respond(404,{'error':'unknown mission'})
            return
        m=re.fullmatch('/api/jobs/([a-f0-9]{24})',self.path)
        if m:
            try:self.respond(200,self.server.store.status(m[1]))
            except ValueError:self.respond(404,{'error':'unknown mission'})
            return
        self.respond(404,{'error':'unknown route'})
    def do_POST(self):
        if not self.authorized():return
        if self.path!='/api/command':self.respond(404,{'error':'unknown route'});return
        try:
            n=int(self.headers.get('Content-Length','-1'))
            if not 0<n<=8192: raise ValueError('invalid body')
            data=json.loads(self.rfile.read(n))
            id=self.server.store.command(data.get('ref'),data.get('job'),data.get('phrase',''))
            self.respond(200,self.server.store.status(id))
        except (ValueError,Conflict,AttributeError) as e:self.respond(400,{'error':str(e)})
def service(args):
    if args.fixture: raise ValueError('fixture gateway unavailable in service entrypoint')
    if args.host!='127.0.0.1' or len(args.repo)!=1: raise ValueError('owner service requires loopback and one exact repository')
    os.umask(0o077); s=Store(args.db,args.repo); c=GitHubConnector(args.gateway)
    config=Path(args.token_file)
    if not config.exists():
        fd=os.open(config,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        with os.fdopen(fd,'w') as f:f.write(secrets.token_urlsafe(32))
    if config.stat().st_mode & 0o077:raise ValueError('owner token file is not private')
    o=ThreadingHTTPServer((args.host,args.port),Handler);o.store=s;o.token=config.read_text().strip()
    if len(o.token)<32:raise ValueError('owner capability too short')
    def dispatch():
        # Distinct worker epochs may overlap only in idempotent provider GETs; SQLite fence owns commit.
        with ThreadPoolExecutor(max_workers=4) as pool:
            flights={}
            while True:
                flights={key:f for key,f in flights.items() if not f.done()}
                with s.connect() as d: ids=[(x[0],x[1]) for x in d.execute('SELECT id,epoch FROM jobs WHERE state="queued" OR (state="running" AND lease<=?) LIMIT 20',(now(),))]
                for key in ids:
                    if len(flights)>=4:break
                    if key not in flights: flights[key]=pool.submit(run_job,s,c,key[0])
                time.sleep(.5)
    Thread(target=dispatch,daemon=True).start()
    print('Pocket Voice Relay running; owner capability stays in its local private file',flush=True)
    o.serve_forever()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--db',required=True);p.add_argument('--repo',action='append',required=True);p.add_argument('--gateway',default='http://sprite.internal/v1/gateway');p.add_argument('--host',default='127.0.0.1');p.add_argument('--port',type=int,default=8080);p.add_argument('--token-file',default='owner.cap');p.add_argument('--fixture',action='store_true');service(p.parse_args())
