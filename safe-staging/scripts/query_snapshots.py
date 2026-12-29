"""Query the most recent explicitly exported snapshot for one host."""
import argparse,json,sys,sqlite3,re
from contextlib import closing
from datetime import datetime,timezone,timedelta
from pathlib import Path
from sync_core import root_path,safe_path,host_id,ro_db
NAME=re.compile(r'\d{8}T\d{12}Z-[0-9a-f]{64}\.sqlite\Z')
def query(hub,host,days,limit,term=''):
    if not 0<=days<=10000 or not 1<=limit<=500: raise ValueError('invalid range')
    d=safe_path(root_path(hub),Path('snapshots')/host_id(host))
    files=sorted((p for p in d.glob('*.sqlite') if NAME.fullmatch(p.name)),reverse=True)
    if not files: return {'host':host,'snapshot':None,'rows':[]}
    p=safe_path(d,Path(files[0].name))
    cutoff=(datetime.now(timezone.utc)-timedelta(days=days)).isoformat(timespec='microseconds').replace('+00:00','Z')
    with closing(ro_db(p)) as c:
        rows=c.execute('SELECT id,title,body,modified_utc FROM conversations WHERE modified_utc>=? AND (instr(lower(title),lower(?))>0 OR instr(lower(body),lower(?))>0) ORDER BY modified_utc DESC,id LIMIT ?', (cutoff,term,term,limit)).fetchall()
    return {'host':host,'snapshot':p.name,'rows':[dict(zip(('id','title','body','modified_utc'),r)) for r in rows]}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--hub',required=True); p.add_argument('--host',required=True); p.add_argument('--days',type=int,default=3); p.add_argument('--limit',type=int,default=50); p.add_argument('--term',default='')
    a=p.parse_args()
    try: print(json.dumps(query(a.hub,a.host,a.days,a.limit,a.term),ensure_ascii=False))
    except (ValueError,OSError,sqlite3.Error): print('Query refused',file=sys.stderr); return 1
    return 0
if __name__=='__main__': sys.exit(main())
