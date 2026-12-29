"""Explicit, additive staging tools. Never discover real client profiles."""
import argparse
from contextlib import closing
import hashlib
import json
import os
import re
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

MAX_BYTES = 8 * 1024 * 1024
MAX_ROWS = 10000
HOST = re.compile(r'[a-z0-9][a-z0-9_-]{0,62}\Z')
SECRET = re.compile(
    r'(?i)(?:(?:密码|密钥|令牌)\s*[:：=]|\b(?:api[_-]?key|access[_-]?token|secret|password|passwd|authorization|credential)\s*["\']?\s*[:=]|'
    r'-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(?:sk-|ghp_|github_pat_|xox[baprs]-|AKIA)[A-Za-z0-9_-]{8,}|'
    r'\bBearer\s+[A-Za-z0-9._-]{8,}|https?://[^\s/@]+:[^\s/@]+@)'
)
BLOCKED = {'password','passwords','密码','credentials','secrets','private','auth','tokens'}
COLS = ('id','title','body','modified_utc')

def host_id(value):
    if not HOST.fullmatch(value):
        raise ValueError('host must be a unique lowercase ASCII label')
    return value

def no_link(p):
    # Check Windows reparse points as well as Unix symbolic links.
    if p.is_symlink() or (p.exists() and getattr(p.lstat(),'st_file_attributes',0)&1024):
        raise ValueError('symlink/reparse path not allowed')

def root_path(p):
    p=Path(p).absolute()
    for part in reversed((p,*p.parents)): no_link(part)
    if not p.is_dir():
        raise ValueError('root must be an existing directory')
    return p.resolve()

def relative_md(raw):
    if '\\' in raw or ':' in raw or raw.startswith('/') or any(c in raw for c in '\x00\r\n'):
        raise ValueError('use safe POSIX-relative Markdown paths')
    parts=raw.split('/')
    if any(not p or p in ('.','..') or p.startswith('.') or p.lower() in BLOCKED or p.endswith((' ','.')) or re.search(r'[<>:"|?*]',p) or p.split('.')[0].upper() in {'CON','PRN','AUX','NUL',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))} for p in parts):
        raise ValueError('path excluded')
    if not raw.endswith('.md'):
        raise ValueError('only explicitly selected Markdown files')
    return Path(*parts)

def safe_path(root, rel):
    p=root
    for item in Path(rel).parts:
        if item in ('..','.','') or Path(item).is_absolute():
            raise ValueError('unsafe relative path')
        if p.is_dir() and any(entry.name.casefold()==item.casefold() and entry.name!=item for entry in p.iterdir()):
            raise ValueError('case collision')
        p=p/item
        no_link(p)
    if root not in p.resolve().parents:
        raise ValueError('path escapes root')
    return p

def reviewed(text):
    if SECRET.search(text):
        raise ValueError('potential secret detected; review source locally')
    return text

def checked_bytes(p):
    if p.stat().st_size > MAX_BYTES:
        raise ValueError('file exceeds limit')
    data=p.read_bytes()
    reviewed(data.decode('utf-8'))
    return data

def digest(data): return hashlib.sha256(data).hexdigest()

def atomic_new(p,data):
    """Exclusive publication: never overwrite. Hardlink required; fail closed otherwise."""
    p.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=p.parent,prefix='.pending-',delete=False) as f:
        tmp=Path(f.name)
        f.write(data); f.flush(); os.fsync(f.fileno())
    try:
        try:
            os.link(tmp,p)
            return True
        except FileExistsError:
            if p.is_file() and not p.is_symlink() and p.read_bytes()==data:
                return False
            raise ValueError('destination changed; retry after review')
    finally:
        tmp.unlink()

def sync(args):
    hub=root_path(args.hub); local=root_path(args.local); host=host_id(args.host)
    if hub==local or hub in local.parents or local in hub.parents:
        raise ValueError('hub and local staging root must be separate')
    result={'planned':0,'copied':0,'conflicts':0,'missing':0,'dry_run':not args.apply}
    actions=[]
    names=set()
    for raw in args.file:
        rel=relative_md(raw)
        if raw.casefold() in names: raise ValueError('case-folded duplicate path')
        names.add(raw.casefold())
        a=safe_path(local,rel); b=safe_path(hub,Path('markdown')/rel)
        ad=checked_bytes(a) if a.exists() else None
        bd=checked_bytes(b) if b.exists() else None
        if ad is None and bd is None:
            result['missing']+=1
        elif ad is None:
            actions.append((a,bd,False))
        elif bd is None:
            actions.append((b,ad,False))
        elif ad!=bd:
            # Never publish conflict as canonical memory.
            c=safe_path(hub,Path('conflicts')/host/rel.parent/(rel.stem+'-'+digest(ad)+'.md'))
            actions.append((c,ad,True))
            result['conflicts']+=1
    for target,data,conflict in actions:
        if target.exists():
            if target.read_bytes()!=data: raise ValueError('destination conflict')
            continue
        result['planned']+=1
        if args.apply and atomic_new(target,data):
            result['copied']+=int(not conflict)
    return result

def portable_entry(value):
    # Intentionally narrow: only the known loopback EverOS MCP entry.
    if not isinstance(value,dict) or set(value)-{'command','args','env'}:
        return False
    if value.get('command')!='uvx' or value.get('args') != ['everos-mcp']:
        return False
    env=value.get('env',{})
    if not isinstance(env,dict): return False
    allowed={'EVEROS_BASE_URL':'http://127.0.0.1:8000','NO_PROXY':'localhost,127.0.0.1','no_proxy':'localhost,127.0.0.1'}
    return all(k in allowed and v==allowed[k] for k,v in env.items())

def load_entries(p):
    p=Path(p); no_link(p)
    if p.stat().st_size>MAX_BYTES: raise ValueError('config too large')
    data=json.loads(p.read_text(encoding='utf-8'))
    if not isinstance(data,dict) or not isinstance(data.get('mcpServers'),dict):
        raise ValueError('expected mcpServers object')
    return data['mcpServers']

def merge_config(args):
    left=load_entries(args.left); right=load_entries(args.right)
    result={}; skipped=set(); conflicts=[]
    for incoming in (left,right):
        for name,value in incoming.items():
            if not HOST.fullmatch(name) or not portable_entry(value):
                skipped.add(name if HOST.fullmatch(name) else '<invalid-name>')
                continue
            value={**value,'env':{'EVEROS_BASE_URL':'http://127.0.0.1:8000',**value.get('env',{})}}
            if name in result and result[name]!=value: conflicts.append(name)
            else: result[name]=value
    if args.apply:
        out=Path(args.output).absolute()
        parent=root_path(out.parent); out=safe_path(parent,Path(out.name))
        if out in {Path(args.left).resolve(),Path(args.right).resolve()}: raise ValueError('output must be separate')
        atomic_new(out,(json.dumps({'mcpServers':result},indent=2,ensure_ascii=False)+'\n').encode('utf-8'))
    return {'accepted':sorted(result),'skipped':sorted(skipped),'conflicts':sorted(set(conflicts)), 'dry_run':not args.apply}

def normalize_date(value):
    if not isinstance(value,str): raise ValueError('invalid date')
    dt=datetime.fromisoformat(value.replace('Z','+00:00'))
    if dt.tzinfo is None: raise ValueError('date needs timezone')
    return dt.astimezone(timezone.utc).isoformat(timespec='microseconds').replace('+00:00','Z')

def ro_db(path):
    path=Path(path).absolute()
    for p in reversed((path,*path.parents)): no_link(p)
    if not path.is_file(): raise ValueError('database missing')
    con=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=3)
    con.execute('PRAGMA query_only=ON')
    con.execute('PRAGMA trusted_schema=OFF')
    return con

def snapshot(args):
    hub=root_path(args.hub); host=host_id(args.host)
    source=Path(args.source)
    with tempfile.TemporaryDirectory() as work:
        # SQLite backup handles WAL coherently; no copying sidecar files.
        tmp=Path(work)/'backup.sqlite'
        with closing(ro_db(source)) as src, closing(sqlite3.connect(tmp)) as dst:
            src.backup(dst,pages=128)
        rows=[]
        total_bytes=0
        with closing(ro_db(tmp)) as con:
            typ=con.execute("SELECT type FROM sqlite_master WHERE name='conversations'").fetchone()
            if typ!=('table',): raise ValueError('normalized conversations table required')
            for row in con.execute('SELECT id,title,body,modified_utc FROM conversations ORDER BY id LIMIT ?', (MAX_ROWS+1,)):
                if len(rows)>=MAX_ROWS: raise ValueError('too many rows')
                if any(not isinstance(v,str) or len(v.encode('utf-8'))>MAX_BYTES for v in row): raise ValueError('invalid row')
                total_bytes+=sum(len(v.encode('utf-8')) for v in row)
                if total_bytes>32*MAX_BYTES: raise ValueError('snapshot too large')
                for v in row: reviewed(v)
                rows.append((*row[:3],normalize_date(row[3])))
        content=json.dumps(rows,ensure_ascii=False,separators=(',',':')).encode('utf-8')
        tag=digest(content)
        dest=safe_path(hub,Path('snapshots')/host)
        identical=list(dest.glob('*-'+tag+'.sqlite')) if dest.exists() else []
        if identical:
            for p in identical:
                no_link(p)
                with closing(ro_db(p)) as existing:
                    old=existing.execute('SELECT id,title,body,modified_utc FROM conversations ORDER BY id').fetchall()
                if old!=rows: raise ValueError('existing snapshot content does not match')
            return {'rows':len(rows),'created':False,'dry_run':not args.apply}
        if args.apply:
            result=Path(work)/'snapshot.sqlite'
            with closing(sqlite3.connect(result)) as out:
                out.execute('CREATE TABLE conversations(id TEXT PRIMARY KEY,title TEXT,body TEXT,modified_utc TEXT)')
                out.executemany('INSERT INTO conversations VALUES(?,?,?,?)',rows)
                out.commit()
            stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
            atomic_new(safe_path(hub,Path('snapshots')/host/(stamp+'-'+tag+'.sqlite')),result.read_bytes())
        return {'rows':len(rows),'created':args.apply,'dry_run':not args.apply}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='command',required=True)
    s=sub.add_parser('sync'); s.add_argument('--hub',required=True); s.add_argument('--local',required=True); s.add_argument('--host',required=True); s.add_argument('--file',action='append',required=True); s.add_argument('--apply',action='store_true'); s.set_defaults(fn=sync)
    s=sub.add_parser('merge-config'); s.add_argument('--left',required=True); s.add_argument('--right',required=True); s.add_argument('--output',required=True); s.add_argument('--apply',action='store_true'); s.set_defaults(fn=merge_config)
    s=sub.add_parser('snapshot'); s.add_argument('--hub',required=True); s.add_argument('--host',required=True); s.add_argument('--source',required=True); s.add_argument('--apply',action='store_true'); s.set_defaults(fn=snapshot)
    a=p.parse_args()
    try: print(json.dumps(a.fn(a),ensure_ascii=False))
    except (ValueError,OSError,sqlite3.Error) as e:
        # Never echo source contents or credential values.
        print('Operation refused: '+type(e).__name__,file=sys.stderr); return 1
    return 0
if __name__=='__main__': sys.exit(main())
