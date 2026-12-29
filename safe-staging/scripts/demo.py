"""Offline demo: two simulated hosts, no real user files, no network."""
import json,sqlite3,subprocess,sys,tempfile
from pathlib import Path
from datetime import datetime,timezone
HERE=Path(__file__).parent
def call(script,*args):
    return json.loads(subprocess.check_output([sys.executable,'-X','utf8',str(HERE/script),*map(str,args)],encoding='utf-8'))
def main():
    with tempfile.TemporaryDirectory(prefix='ai-memory-demo-') as d:
        root=Path(d); hub=root/'hub'; a=root/'alpha'; b=root/'beta'
        for p in (hub,a,b): p.mkdir()
        (a/'memory.md').write_text('Example shared memory',encoding='utf-8')
        (b/'memory.md').write_text('Divergent example, keep both',encoding='utf-8')
        first=call('sync_core.py','sync','--hub',hub,'--local',a,'--host','alpha','--file','memory.md','--apply')
        second=call('sync_core.py','sync','--hub',hub,'--local',b,'--host','beta','--file','memory.md','--apply')
        for p,h in [(a,'alpha'),(b,'beta')]:
            db=p/'export.sqlite'
            c=sqlite3.connect(db)
            try:
                c.execute('CREATE TABLE conversations(id TEXT PRIMARY KEY,title TEXT,body TEXT,modified_utc TEXT)')
                c.execute('INSERT INTO conversations VALUES(?,?,?,?)',('1',h,'synthetic conversation',datetime.now(timezone.utc).isoformat()))
                c.commit()
            finally: c.close()
            call('sync_core.py','snapshot','--hub',hub,'--host',h,'--source',db,'--apply')
        qa=call('query_snapshots.py','--hub',hub,'--host','alpha')
        qb=call('query_snapshots.py','--hub',hub,'--host','beta')
        assert first['copied']==1 and second['conflicts']==1
        assert (a/'memory.md').read_text()=='Example shared memory'
        assert (b/'memory.md').read_text()=='Divergent example, keep both'
        assert [x['title'] for x in qa['rows']]==['alpha']
        assert [x['title'] for x in qb['rows']]==['beta']
        print(json.dumps({'demo':'PASS','hosts':2,'canonical_copies':first['copied'],'conflicts':second['conflicts'],'isolated_snapshots':[qa['host'],qb['host']],'no_real_data':True},indent=2))
if __name__=='__main__': main()
