import hashlib
import json
import sqlite3
import subprocess
import sys
import tempfile
import time, urllib.request, urllib.error, socket
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'

class Runtime(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.hub = self.root / 'hub'
        self.a = self.root / 'host-a'
        self.b = self.root / 'host-b'
        for p in (self.hub, self.a, self.b):
            p.mkdir()

    def run_cli(self, *args, script='sync_core.py', ok=True):
        proc = subprocess.run([sys.executable, '-X', 'utf8', str(SCRIPTS/script), *map(str,args)], capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(proc.returncode == 0, ok, proc.stderr + proc.stdout)
        return json.loads(proc.stdout) if ok else proc

    def put(self, root, name, data):
        p = root/name
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(data,encoding='utf-8')
        return p

    def exchange(self, local, host, *files, apply=True):
        args=['sync','--hub',self.hub,'--local',local,'--host',host]
        for f in files: args+=['--file',f]
        return self.run_cli(*args,*(['--apply'] if apply else []))

    def test_two_hosts_additive_and_idempotent(self):
        self.put(self.a,'shared/a.md','alpha')
        self.put(self.b,'shared/b.md','beta')
        files=['shared/a.md','shared/b.md']
        self.exchange(self.a,'alpha',*files)
        self.exchange(self.b,'beta',*files)
        self.exchange(self.a,'alpha',*files)
        self.assertEqual((self.a/'shared/b.md').read_text(),'beta')
        self.assertEqual((self.b/'shared/a.md').read_text(),'alpha')
        self.assertEqual(self.exchange(self.a,'alpha',*files)['copied'],0)

    def test_conflict_no_overwrite(self):
        self.put(self.a,'shared/a.md','alpha')
        self.put(self.b,'shared/a.md','beta')
        self.exchange(self.a,'alpha','shared/a.md')
        self.assertEqual(self.exchange(self.b,'beta','shared/a.md')['conflicts'],1)
        self.assertEqual((self.b/'shared/a.md').read_text(),'beta')
        self.assertEqual((self.hub/'markdown/shared/a.md').read_text(),'alpha')
        copies=list((self.hub/'conflicts/beta').rglob('*.md'))
        self.assertEqual(len(copies),1)
        self.assertEqual(copies[0].read_text(),'beta')
        self.exchange(self.b,'beta','shared/a.md')
        self.assertEqual(len(list((self.hub/'conflicts/beta').rglob('*.md'))),1)

    def test_dry_run(self):
        self.put(self.a,'a.md','text')
        self.assertEqual(self.exchange(self.a,'alpha','a.md',apply=False)['planned'],1)
        self.assertFalse((self.hub/'markdown').exists())

    def test_sensitive_and_traversal_refused(self):
        self.put(self.a,'.index/a.md','index')
        self.put(self.a,'a.md','api_key = "EXAMPLE-NOT-A-REAL-KEY"')
        for name in ['../a.md','.index/a.md','a.md','secret.toml','password/a.md','C:/a.md']:
            self.run_cli('sync','--hub',self.hub,'--local',self.a,'--host','alpha','--file',name,'--apply',ok=False)
        self.assertFalse((self.hub/'markdown').exists())

    def test_symlink_refused(self):
        outside=self.put(self.root,'outside.md','not authorized')
        try: (self.a/'link.md').symlink_to(outside)
        except OSError as exc: self.skipTest('symlink unavailable: '+str(exc))
        self.run_cli('sync','--hub',self.hub,'--local',self.a,'--host','alpha','--file','link.md','--apply',ok=False)

    def test_config_additive_conflict(self):
        left=self.put(self.a,'config.json',json.dumps({'mcpServers':{'one':{'command':'uvx','args':['everos-mcp']}}}))
        right=self.put(self.b,'config.json',json.dumps({'mcpServers':{'two':{'command':'uvx','args':['everos-mcp']},'one':{'command':'uvx','args':['everos-mcp'],'env':{'NO_PROXY':'localhost,127.0.0.1'}}}}))
        target=self.root/'review.json'
        r=self.run_cli('merge-config','--left',left,'--right',right,'--output',target,'--apply')
        self.assertEqual(r['conflicts'],['one'])
        data=json.loads(target.read_text())
        self.assertEqual(data['mcpServers']['one']['args'],['everos-mcp'])
        self.assertIn('two',data['mcpServers'])
        self.assertEqual(data['mcpServers']['two']['env']['EVEROS_BASE_URL'],'http://127.0.0.1:8000')
        self.assertEqual(json.loads(left.read_text())['mcpServers'].keys(),{'one'})

    def test_config_secret_and_abspath(self):
        left=self.put(self.a,'config.json','{"mcpServers":{}}')
        right=self.put(self.b,'config.json',json.dumps({'mcpServers':{'bad':{'command':'C:/private/program.exe','env':{'API_KEY':'fake'}},'ok':{'command':'uvx','args':['everos-mcp']}}}))
        target=self.root/'review.json'
        r=self.run_cli('merge-config','--left',left,'--right',right,'--output',target,'--apply')
        self.assertEqual(r['skipped'],['bad'])
        self.assertNotIn('fake',target.read_text())

    def test_case_collision(self):
        self.put(self.a,'Report.md','one')
        self.run_cli('sync','--hub',self.hub,'--local',self.a,'--host','alpha','--file','report.md','--apply',ok=False)

    def test_run_job_explicit_preview_and_apply(self):
        self.put(self.a,'note.md','approved')
        job=self.put(self.root,'job.json',json.dumps({'hub':str(self.hub),'local':str(self.a),'host':'alpha','files':['note.md']}))
        self.run_cli('--job',job,script='run_job.py')
        self.assertFalse((self.hub/'markdown').exists())
        self.run_cli('--job',job,'--apply',script='run_job.py')
        self.assertEqual((self.hub/'markdown/note.md').read_text(),'approved')

    def test_dashboard_loopback_and_no_mutation(self):
        try:
            with socket.socket() as sock:
                sock.bind(('127.0.0.1',0))
                port=sock.getsockname()[1]
        except OSError as exc:
            self.skipTest('Loopback unavailable: '+str(exc))
        base='http://127.0.0.1:'+str(port)
        proc=subprocess.Popen([sys.executable,'-X','utf8',str(SCRIPTS/'control_panel_server.py'),'--hub',str(self.hub),'--port',str(port)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
            for _ in range(30):
                try:
                    with opener.open(base,timeout=.5) as r:
                        self.assertIn('只读控制台',r.read().decode())
                    break
                except urllib.error.URLError: time.sleep(.1)
            else: self.fail('Dashboard did not start')
            for req,code in [(urllib.request.Request(base,method='POST',data=b''),405),(urllib.request.Request(base,headers={'Host':'evil.example'}),403),(urllib.request.Request(base+'/file'),404)]:
                with self.assertRaises(urllib.error.HTTPError) as err: opener.open(req,timeout=1)
                self.assertEqual(err.exception.code,code)
            self.assertEqual(list(self.hub.iterdir()),[])
        finally:
            proc.terminate()
            proc.wait(timeout=5)

    def db(self, root, title):
        p=root/'export.sqlite'
        with sqlite3.connect(p) as c:
            c.execute('CREATE TABLE conversations(id TEXT PRIMARY KEY,title TEXT,body TEXT,modified_utc TEXT)')
            c.execute('INSERT INTO conversations VALUES(?,?,?,?)',('1',title,'example text','2026-12-29T00:00:00Z'))
        return p

    def test_snapshot_hosts_and_read_only(self):
        a=self.db(self.a,'alpha')
        b=self.db(self.b,'beta')
        before=hashlib.sha256(a.read_bytes()).hexdigest()
        for p,host in [(a,'alpha'),(b,'beta')]:
            self.run_cli('snapshot','--hub',self.hub,'--host',host,'--source',p,'--apply')
        r=self.run_cli('--hub',self.hub,'--host','alpha','--days','9999',script='query_snapshots.py')
        self.assertEqual([x['title'] for x in r['rows']],['alpha'])
        self.assertEqual(before,hashlib.sha256(a.read_bytes()).hexdigest())
        self.assertEqual(len(list((self.hub/'snapshots/alpha').glob('*.sqlite'))),1)
        self.run_cli('snapshot','--hub',self.hub,'--host','../bad','--source',a,'--apply',ok=False)

    def test_wal_snapshot_and_repeated_content(self):
        source=self.db(self.a,'wal-demo')
        c=sqlite3.connect(source)
        try:
            c.execute('PRAGMA journal_mode=WAL')
            c.execute("UPDATE conversations SET title='committed from WAL'")
            c.commit()
            first=self.run_cli('snapshot','--hub',self.hub,'--host','alpha','--source',source,'--apply')
            second=self.run_cli('snapshot','--hub',self.hub,'--host','alpha','--source',source,'--apply')
            self.assertTrue(first['created'])
            self.assertFalse(second['created'])
            rows=self.run_cli('--hub',self.hub,'--host','alpha','--days','9999',script='query_snapshots.py')['rows']
            self.assertEqual(rows[0]['title'],'committed from WAL')
        finally: c.close()

    def test_snapshot_excludes_extra_tables_and_rejects_secrets(self):
        source=self.db(self.a,'allowed')
        with sqlite3.connect(source) as c:
            c.execute('CREATE TABLE secrets(value TEXT)')
            c.execute("INSERT INTO secrets VALUES('not-exported')")
        self.run_cli('snapshot','--hub',self.hub,'--host','alpha','--source',source,'--apply')
        out=next((self.hub/'snapshots/alpha').glob('*.sqlite'))
        with sqlite3.connect(out) as c:
            self.assertEqual(c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(),[('conversations',)])
        with sqlite3.connect(source) as c:
            c.execute("UPDATE conversations SET body='password = example'")
        self.run_cli('snapshot','--hub',self.hub,'--host','alpha','--source',source,'--apply',ok=False)
        self.assertEqual(len(list((self.hub/'snapshots/alpha').glob('*.sqlite'))),1)

if __name__=='__main__':
    unittest.main()
