"""FinWorld local-only HTTP service. Do not expose directly to the public internet."""
import argparse,json,os,sqlite3
from pathlib import Path
from http.server import ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qs
from server_v09 import make_handler as legacy
from platform10 import Workspace,Invalid,obj,registry,frozen,retrieve,ROOT
from daily11 import latest,report

def make_handler(db,state=None,root=ROOT):
 w=Workspace(db,state or root/'workspace.sqlite',root);parent=legacy(db)
 class Handler(parent):
  def allowed(self):
   host=self.headers.get('Host','');origin=self.headers.get('Origin','');port=self.server.server_port
   if host not in (f'127.0.0.1:{port}',f'localhost:{port}') or (origin and origin!='http://'+host):self.json({'error':'local origin required'},403);return False
   return True
  def send(self,code,body,kind):
   self.send_response(code);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY');self.send_header('Referrer-Policy','no-referrer');self.end_headers();self.wfile.write(body)
  def do_GET(self):
   if not self.allowed():return
   u=urlsplit(self.path);q=parse_qs(u.query);arg=lambda k:q.get(k,[''])[0]
   try:
    if u.path in ('/','/terminal','/workspace'):return self.send(200,(root/'web/home.html').read_bytes(),'text/html; charset=utf-8')
    if u.path=='/data':return self.send(200,(root/'web/data.html').read_bytes(),'text/html; charset=utf-8')
    if u.path=='/world':return self.send(200,(root/'web/world.html').read_bytes(),'text/html; charset=utf-8')
    if u.path=='/api/v1/world':
     p=root/'research_runs'/'v13'/'results.json'
     return self.json({'available':p.is_file(),'result':json.loads(p.read_text(encoding='utf-8')) if p.is_file() else None,'note':'回顾性价格代理研究；假设情景不是未来实测'})
    if u.path=='/intelligence':return self.send(200,(root/'web/intelligence.html').read_bytes(),'text/html; charset=utf-8')
    if u.path=='/api/v1/intelligence':
     p=root/'research_runs'/'v12'/'results.json'
     return self.json({'available':p.is_file(),'result':json.loads(p.read_text(encoding='utf-8')) if p.is_file() else None,'note':'已保存的回顾性研究评测，非实时或独立前向结果'})
    if u.path=='/daily':return self.send(200,(root/'web/daily.html').read_bytes(),'text/html; charset=utf-8')
    if u.path=='/api/v1/daily':
     r=latest(root/'daily_runs')
     return self.json({'available':r is not None,'result':r,'note':'本地已保存日报；非实时。未运行时请先执行 run_daily.bat。'})
    if u.path=='/api/v1/daily/report':
     r=latest(root/'daily_runs')
     if not r:return self.json({'error':'No saved daily report'},404)
     return self.send(200,report(r).encode('utf-8'),'text/markdown; charset=utf-8')
    if u.path=='/api/v1/sessions':return self.json(w.sessions())
    if u.path=='/api/v1/history':return self.json(w.history(arg('id')))
    if u.path=='/api/v1/portfolios':return self.json(w.portfolios())
    if u.path=='/api/v1/portfolio':return self.json(w.snapshot(arg('id')))
    if u.path=='/api/v1/models':return self.json(registry(root))
    if u.path=='/api/v1/frozen':return self.json(frozen(root))
    if u.path=='/api/v1/knowledge':return self.json(retrieve(arg('q'),root))
    return super().do_GET()
   except (ValueError,TypeError,sqlite3.Error,OSError):return self.json({'error':'查询失败或参数无效'},400)
  def do_POST(self):
   if not self.allowed():return
   if self.path=='/api/agent':return super().do_POST()
   if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.json({'error':'JSON required'},415)
   try:
    n=int(self.headers.get('Content-Length','0'))
    if not 0<n<=32768:raise Invalid('请求长度无效')
    v=json.loads(self.rfile.read(n));p=self.path
    if p=='/api/v1/session':return self.json(w.new_session(**obj(v,['title'],['title'])))
    if p=='/api/v1/chat':return self.json(w.chat(**obj(v,['sid','question','mode','pid','holdings','capital'],['sid','question'])))
    if p=='/api/v1/portfolio':return self.json(w.new_portfolio(**obj(v,['name','cash'],['name','cash'])))
    if p=='/api/v1/trade':return self.json(w.trade(**obj(v,['pid','symbol','side','units','price','fee'],['pid','symbol','side','units','price','fee'])))
    return self.json({'error':'not found'},404)
   except (ValueError,TypeError,sqlite3.Error,OverflowError) as e:return self.json({'error':str(e) if isinstance(e,Invalid) else '参数或数据校验失败'},400)
 return Handler
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--db',default=os.environ.get('FINWORLD_DB',str(ROOT/'warehouse.sqlite')));p.add_argument('--state',default=os.environ.get('FINWORLD_STATE',str(ROOT/'workspace.sqlite')));p.add_argument('--port',type=int,default=8765);p.add_argument('--open',action='store_true');a=p.parse_args()
 if not Path(a.db).is_file():p.error('Missing warehouse.sqlite: supply private V0.8/V0.9 database')
 if Path(a.db).resolve()==Path(a.state).resolve():p.error('Workspace must be a separate file')
 server=ThreadingHTTPServer(('127.0.0.1',a.port),make_handler(a.db,Path(a.state)));url=f'http://127.0.0.1:{a.port}/world';print('FinWorld 1.3: '+url,flush=True)
 if a.open:
  import webbrowser;webbrowser.open(url)
 server.serve_forever()
