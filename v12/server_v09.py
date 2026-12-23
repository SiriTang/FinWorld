"""Read-only loopback data API; not a public internet or execution service."""
import argparse,json,sqlite3,datetime as dt
from pathlib import Path
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from urllib.parse import urlsplit,parse_qs
from store import status,CN
from agent import answer
ROOT=Path(__file__).resolve().parent

def make_handler(db):
 class Handler(BaseHTTPRequestHandler):
  def send(self,code,body,kind):
   self.send_response(code);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(body)
  def json(self,data,code=200):self.send(code,json.dumps(data,ensure_ascii=False,allow_nan=False).encode(),'application/json; charset=utf-8')
  def do_POST(self):
   if self.path!='/api/agent':return self.json({'error':'not found'},404)
   host=self.headers.get('Host','');origin=self.headers.get('Origin','')
   if host not in (f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}') or (origin and origin!='http://'+host):return self.json({'error':'local origin required'},403)
   if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.json({'error':'JSON required'},415)
   try:
    n=int(self.headers.get('Content-Length','0'))
    if not 0<n<=16384:return self.json({'error':'invalid length'},400)
    obj=json.loads(self.rfile.read(n))
    if not isinstance(obj,dict) or set(obj)-{'question','holdings','capital','mode'}:return self.json({'error':'invalid request'},400)
    return self.json(answer(db,**obj))
   except (ValueError,TypeError):return self.json({'error':'invalid request'},400)
  def do_GET(self):
   u=urlsplit(self.path);q=parse_qs(u.query);arg=lambda k,d='':q.get(k,[d])[0]
   if u.path in ('/','/terminal','/research','/agent'):
    file=ROOT/'web'/('research.html' if u.path=='/research' else 'agent.html' if u.path=='/agent' else 'index.html');return self.send(200,file.read_bytes(),'text/html; charset=utf-8')
   if u.path=='/api/status':return self.json(status(db))
   c=sqlite3.connect(f'file:{Path(db).resolve().as_posix()}?mode=ro',uri=True);c.row_factory=sqlite3.Row
   try:
    if u.path=='/api/symbols':
     rows=c.execute('SELECT kind,symbol,variant,COUNT(*) AS rows,MAX(date) AS end FROM bars GROUP BY kind,symbol,variant ORDER BY kind,symbol,variant');return self.json([dict(r) for r in rows])
    if u.path=='/api/bars':
     try:limit=min(3000,max(1,int(arg('limit','250'))))
     except ValueError:return self.json({'error':'invalid limit'},400)
     rows=c.execute('SELECT date,open,high,low,close,volume,amount FROM bars WHERE kind=? AND symbol=? AND variant=? ORDER BY date DESC LIMIT ?',(arg('kind','ETF'),arg('symbol','510300'),arg('variant','raw'),limit));return self.json({'type':'historical_daily','adjustment':arg('variant','raw'),'rows':list(reversed([dict(r) for r in rows]))})
    if u.path=='/api/quotes':
     rows=[dict(r) for r in c.execute('SELECT * FROM quotes WHERE captured_at=(SELECT MAX(captured_at) FROM quotes) ORDER BY symbol')];return self.json({'type':'provider_snapshot','streaming':False,'rows':rows,'note':'Provider time may be missing or delayed; not an exchange-certified feed.'})
    if u.path=='/api/series':return self.json([dict(r) for r in c.execute('SELECT date,value FROM series WHERE kind=? AND symbol=? ORDER BY date',(arg('kind','bond_index'),arg('symbol','chinabond_wealth')))])
    return self.json({'error':'not found'},404)
   finally:c.close()
 return Handler
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--db',default=str(ROOT/'warehouse.sqlite'));p.add_argument('--port',type=int,default=8765);p.add_argument('--open',action='store_true');a=p.parse_args();assert Path(a.db).is_file(),'Import data or extract private database first';server=ThreadingHTTPServer(('127.0.0.1',a.port),make_handler(a.db));url=f'http://127.0.0.1:{a.port}';print('FinWorld local terminal: '+url,flush=True)
 if a.open:
  import webbrowser
  webbrowser.open(url+'/agent')
 server.serve_forever()
