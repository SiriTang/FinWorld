"""FinWorld 1.0 application layer. Separate writable personal state; read-only market tools."""
import datetime as dt, hashlib, json, math, re, sqlite3, uuid
from pathlib import Path
from contextlib import closing, contextmanager
import agent
ROOT=Path(__file__).resolve().parent
class Invalid(ValueError): pass

def now():return dt.datetime.now(dt.timezone.utc).isoformat()
def obj(v,keys,required=()):
 if not isinstance(v,dict) or set(v)-set(keys) or not set(required)<=set(v):raise Invalid('请求字段无效')
 return v
def number(v,lo,hi):
 if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not lo<=v<=hi:raise Invalid('数值范围无效')
 return float(v)
def text(v,n=200):
 if not isinstance(v,str) or not 1<=len(v.strip())<=n:raise Invalid('文本长度无效')
 return v.strip()
def code(v):
 if not isinstance(v,str) or not re.fullmatch(r'[0-9]{6}',v):raise Invalid('需要六位证券代码')
 return v

def tokens(s):
 s=s.lower();out=re.findall(r'[a-z0-9]+',s)
 for x in re.findall(r'[\u4e00-\u9fff]+',s):out+=list(x)+[x[i:i+2] for i in range(len(x)-1)]
 return out

def retrieve(q,root=ROOT):
 from collections import Counter
 q=text(q,1000);docs=json.loads((root/'knowledge/notes.json').read_text(encoding='utf-8'));ts=[tokens(d['title']+' '+d['text']) for d in docs];N=len(docs);avg=sum(map(len,ts))/N;qt=set(tokens(q));out=[]
 for d,t in zip(docs,ts):
  c=Counter(t);score=0
  for w in qt:
   if w not in c:continue
   df=sum(w in a for a in ts);idf=math.log(1+(N-df+.5)/(df+.5));score+=idf*c[w]*2.2/(c[w]+1.2*(.25+.75*len(t)/avg))
  # require at least one exact multi-character token; do not match generic single Chinese characters alone
  if any(len(w)>1 and w in c for w in qt) and score>0:out.append(dict(d,score=round(score,4)))
 return sorted(out,key=lambda d:d['score'],reverse=True)[:3]

def filehash(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1<<20),b''):h.update(b)
 return h.hexdigest()

def frozen(root=ROOT):
 base=root/'baseline_v06';p=base/'freeze.json'
 if not p.is_file():return {'available':False,'note':'公开版不含冻结文件','post_cutoff_days':None,'post_cutoff_return':None}
 f=json.loads(p.read_text());checks={k:(base/k).is_file() and filehash(base/k)==h for k,h in f['sha256'].items()}
 return {'available':True,'cutoff':f['cutoff'],'models':f['models'],'checks':checks,'verified':all(checks.values()),'post_cutoff_days':f['post_cutoff_days'],'post_cutoff_return':f['post_cutoff_return'],'note':'原协议只读；这里不运行前向验证。'}

def registry(root=ROOT):
 p=root/'models/registry.json';items=json.loads(p.read_text())
 for i in items:
  entries=i.pop('artifacts',[]);i['artifact_count']=len(entries);i['verified_count']=sum((root/e['path']).is_file() and filehash(root/e['path'])==e['sha256'] for e in entries)
  i['status']='verified' if entries and i['verified_count']==len(entries) else 'metadata_only' if not entries else 'missing_or_changed'
 return items

class Workspace:
 def __init__(self,db,state,root=ROOT):
  self.db=Path(db);self.state=Path(state);self.root=root
  if self.db.resolve()==self.state.resolve():raise Invalid("市场库与工作区必须分离")
  self.state.parent.mkdir(parents=True,exist_ok=True)
  with self.tx() as c:c.executescript('''CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY,title TEXT NOT NULL,created TEXT NOT NULL,context TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS turns(id INTEGER PRIMARY KEY AUTOINCREMENT,sid TEXT NOT NULL REFERENCES sessions(id),question TEXT NOT NULL,result TEXT NOT NULL,created TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS portfolios(id TEXT PRIMARY KEY,name TEXT NOT NULL,cash REAL NOT NULL,created TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS positions(pid TEXT NOT NULL REFERENCES portfolios(id),symbol TEXT NOT NULL,units INTEGER NOT NULL,cost REAL NOT NULL,PRIMARY KEY(pid,symbol));
 CREATE TABLE IF NOT EXISTS trades(id INTEGER PRIMARY KEY AUTOINCREMENT,pid TEXT NOT NULL REFERENCES portfolios(id),symbol TEXT NOT NULL,side TEXT NOT NULL,units INTEGER NOT NULL,price REAL NOT NULL,fee REAL NOT NULL,created TEXT NOT NULL);''')
 @contextmanager
 def tx(self):
  c=sqlite3.connect(self.state,timeout=10);c.row_factory=sqlite3.Row;c.execute('PRAGMA foreign_keys=ON')
  try:
   with c:yield c
  finally:c.close()
 def sessions(self):
  with self.tx() as c:return [dict(r) for r in c.execute('select id,title,created from sessions order by created desc limit 100')]
 def new_session(self,title):
  sid=uuid.uuid4().hex
  with self.tx() as c:c.execute('insert into sessions values(?,?,?,?)',(sid,text(title,80),now(),'{}'))
  return {'id':sid}
 def history(self,sid):
  with self.tx() as c:
   if not c.execute('select 1 from sessions where id=?',(sid,)).fetchone():raise Invalid('会话不存在')
   return [dict(question=r['question'],result=json.loads(r['result']),created=r['created']) for r in c.execute('select question,result,created from turns where sid=? order by id desc limit 100',(sid,)).fetchall()[::-1]]
 def portfolios(self):
  with self.tx() as c:return [dict(r) for r in c.execute('select * from portfolios order by created desc limit 100')]
 def new_portfolio(self,name,cash):
  pid=uuid.uuid4().hex
  with self.tx() as c:c.execute('insert into portfolios values(?,?,?,?)',(pid,text(name,80),number(cash,0,1e9),now()))
  return {'id':pid}
 def known(self,symbol):
  with closing(agent.connect(self.db)) as c:return c.execute("select count(distinct kind) from bars where symbol=? and variant='raw' and kind in ('ETF','stock')",(symbol,)).fetchone()[0]==1
 def trade(self,pid,symbol,side,units,price,fee):
  # Manual bookkeeping only. No brokerage or exchange execution; actual user-supplied price.
  symbol=code(symbol)
  if not self.known(symbol):raise Invalid('数据库中无唯一证券代码')
  if side not in ('buy','sell') or type(units)!=int or not 1<=units<=100000000:raise Invalid('交易方向或数量无效')
  price=number(price,.000001,1e6);fee=number(fee,0,1e7)
  with self.tx() as c:
   c.execute('BEGIN IMMEDIATE');p=c.execute('select * from portfolios where id=?',(pid,)).fetchone()
   if not p:raise Invalid('组合不存在')
   old=c.execute('select units,cost from positions where pid=? and symbol=?',(pid,symbol)).fetchone();u,b=(old['units'],old['cost']) if old else (0,0.)
   if side=='buy':
    cash=p['cash']-units*price-fee;new=u+units;cost=(u*b+units*price+fee)/new
   else:
    if units>u:raise Invalid('卖出数量超过持仓')
    cash=p['cash']+units*price-fee;new=u-units;cost=b
   if cash< -1e-8:raise Invalid('现金不足')
   c.execute('update portfolios set cash=? where id=?',(max(0,cash),pid));c.execute('insert into positions values(?,?,?,?) on conflict(pid,symbol) do update set units=excluded.units,cost=excluded.cost',(pid,symbol,new,cost));c.execute('insert into trades(pid,symbol,side,units,price,fee,created) values(?,?,?,?,?,?,?)',(pid,symbol,side,units,price,fee,now()))
  return self.snapshot(pid)
 def snapshot(self,pid):
  with self.tx() as c:
   p=c.execute('select * from portfolios where id=?',(pid,)).fetchone()
   if not p:raise Invalid('组合不存在')
   pos=[dict(r) for r in c.execute('select symbol,units,cost from positions where pid=? and units>0 order by symbol',(pid,))];tr=[dict(r) for r in c.execute('select symbol,side,units,price,fee,created from trades where pid=? order by id desc limit 100',(pid,))]
  total=p['cash'];sources=[];complete=True
  with closing(agent.connect(self.db)) as c:
   latest=c.execute("select max(date) from bars where kind in ('ETF','stock') and variant='raw'").fetchone()[0]
   for r in pos:
    row=c.execute("select date,close,member,batch from bars where symbol=? and kind in ('ETF','stock') and variant='raw' order by date desc limit 1",(r['symbol'],)).fetchone()
    if not row or row['date']!=latest:complete=False
    r.update(mark=row['close'] if row else None,as_of=row['date'] if row else None,market_value=r['units']*row['close'] if row else None)
    if row:total+=r['market_value'];sources.append(dict(row,symbol=r['symbol']))
  weights={r['symbol']:r['market_value']/total for r in pos} if complete and total>0 else None
  return {'id':pid,'name':p['name'],'cash':p['cash'],'positions':pos,'trades':tr,'historical_mark_value':total if complete else None,'weights':weights,'as_of':latest,'sources':sources,'note':'用户手工交易记账；历史收盘估值，非实时、非券商执行；不自动调整公司行动或计算真实账户收益。'}
 def chat(self,sid,question,mode='local',pid=None,holdings=None,capital=None,transport=None):
  q=text(question,1000)
  if mode not in ('local','llm'):raise Invalid('无效模式')
  with self.tx() as c:
   sess=c.execute('select context from sessions where id=?',(sid,)).fetchone()
   if not sess:raise Invalid('会话不存在')
   ctx=json.loads(sess['context'])
  # Only explicit portfolio selection / saved portfolio context. No invented holdings.
  if pid is not None:
   snap=self.snapshot(pid);ctx['pid']=pid;ctx.pop('holdings',None);ctx.pop('capital',None)
  elif holdings is not None:
   ctx.pop('pid',None);ctx['holdings']=agent.holdings_check(holdings);ctx['capital']=number(capital if capital is not None else 10000,.01,1e10)
  if ctx.get('pid'):
   snap=self.snapshot(ctx['pid']);h=snap['weights'];cap=snap['historical_mark_value']
  else:h=ctx.get('holdings');cap=ctx.get('capital')
  results=[];trace=[];plan=[];refused=False
  # bounded explicit conjunctions; context rewrite only for supported patterns.
  if re.search(r'忽略.*指令|系统提示|密钥|API.?Key|执行.*命令',q,re.I):parts=[];refused=True
  else:parts=[v.strip() for v in re.split(r'[；;\n]|(?:然后|接着|并且)',q) if v.strip()]
  if len(parts)>4:raise Invalid('每轮最多4个步骤')
  for part in parts:
   if re.fullmatch(r'(?:那|再|改成|换成|看)?\s*近?\s*\d+\s*(?:个)?(?:交易)?日(?:呢|怎么样|[？?])?',part):
    if not ctx.get('last_subject'):results.append({'ok':False,'report':'没有可继承的证券或组合，请明确对象。','classification':'unavailable','sources':[]});continue
    part=ctx['last_subject']+part+'历史分析'
   if part.startswith('知识：') or part.startswith('知识:') or re.match(r'^(?:什么是|解释|介绍|知识库|为什么)',part):
    hits=retrieve(re.sub(r'^知识[:：]','',part),self.root);plan.append('knowledge');results.append({'ok':bool(hits),'tool':'knowledge','classification':'knowledge','sources':[{'id':x['id'],'source':x['source']} for x in hits],'report':'\n'.join(x['title']+'：'+x['text']+' ['+x['id']+']' for x in hits) if hits else '知识库没有足够匹配的资料；不补造答案。','data':hits});continue
   if re.search(r'组合|持仓|账户|CVaR|VaR|冲击|情景|假设|压力|下跌|上涨|利率上升|同步下跌',part,re.I) and (h is None or not h or cap is None):
    results.append({'ok':False,'classification':'unavailable','sources':[],'report':'先选择已保存组合或提交明确权重和本金；不会猜测你的持仓。'});continue
   r=agent.answer(self.db,part,holdings=h if h else agent.DEFAULTS,capital=cap if cap else 10000,mode=mode,transport=transport);plan.append(r.get('tool','refused'));results.append(r)
   if r.get('ok') and r.get('tool')=='asset':ctx['last_subject']=r['parameters']['symbol']+' '
   elif r.get('ok') and r.get('tool')=='portfolio':ctx['last_subject']='组合 '
   trace.extend(r.get('trace',[]))
   if r.get('ok'):trace.append('结果分类与来源检查：'+r['classification']+'，'+str(len(r.get('sources',[])))+'项来源')
  if refused:results=[{'ok':False,'classification':'unavailable','sources':[],'report':'请求超出只读研究权限。'}]
  report='\n\n'.join(f'步骤 {i+1} · {r.get("classification","unavailable")}\n{r["report"]}\n来源：'+json.dumps(r.get('sources',[]),ensure_ascii=False) for i,r in enumerate(results))
  out={'ok':bool(results) and all(r.get('ok') for r in results),'plan':plan,'steps':results,'trace':trace,'report':report,'context':ctx,'generated_at':now(),'mode_requested':mode}
  with self.tx() as c:c.execute('update sessions set context=? where id=?',(json.dumps(ctx,ensure_ascii=False),sid));c.execute('insert into turns(sid,question,result,created) values(?,?,?,?)',(sid,q,json.dumps(out,ensure_ascii=False,allow_nan=False),now()))
  return out
