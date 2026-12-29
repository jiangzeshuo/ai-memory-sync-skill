"""Read-only, loopback-only metadata dashboard; never serves contents or files."""
import argparse
import html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from sync_core import root_path,safe_path,host_id
from query_snapshots import NAME

def dashboard(hub):
    snapshots=safe_path(hub,Path('snapshots'))
    hosts=[]
    if snapshots.is_dir():
        for p in sorted(snapshots.iterdir()):
            try:
                d=safe_path(snapshots,Path(host_id(p.name)))
                files=sorted([x.name for x in d.iterdir() if NAME.fullmatch(x.name) and not x.is_symlink()]) if d.is_dir() else []
                if files: hosts.append((p.name,len(files),files[-1].split('-')[0]))
            except (ValueError,OSError): continue
    rows=''.join(f'<tr><td>{html.escape(h)}</td><td>{n}</td><td>{html.escape(t)}</td></tr>' for h,n,t in hosts)
    return ('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>AI Memory Sync</title>'
            '<style>body{font:16px system-ui;max-width:820px;margin:60px auto;padding:24px;color:#172e42;background:#f6f8fc}'
            'table{border-collapse:collapse;width:100%;background:white}td,th{padding:12px;border-bottom:1px solid #ddd;text-align:left}'
            'h1{color:#183b64}</style><h1>AI Memory Sync · 只读控制台</h1>'
            '<p>仅显示本地暂存仓快照元数据，不显示笔记正文，不执行修改。</p>'
            '<table><tr><th>主机</th><th>快照数</th><th>最近快照 UTC</th></tr>'+rows+
            '</table><p>用命令行执行预览、冲突审核与查询。无快照不代表没有对话。</p></html>').encode()

def serve(hub,port):
    allowed={'127.0.0.1:'+str(port),'localhost:'+str(port)}
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def do_GET(self):
            if self.headers.get('Host') not in allowed or self.headers.get('Origin') or self.headers.get('Sec-Fetch-Site')=='cross-site':
                self.send_error(403); return
            if self.path!='/': self.send_error(404); return
            data=dashboard(hub)
            self.send_response(200)
            self.send_header('Content-Type','text/html; charset=utf-8')
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
            self.send_header('Content-Length',str(len(data)))
            self.end_headers(); self.wfile.write(data)
        def do_POST(self): self.send_error(405)
    with ThreadingHTTPServer(('127.0.0.1',port),Handler) as server:
        print('Read-only dashboard: http://127.0.0.1:'+str(port),flush=True)
        server.serve_forever()
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--hub',required=True); p.add_argument('--port',type=int,default=8765)
    a=p.parse_args(); serve(root_path(a.hub),a.port)
