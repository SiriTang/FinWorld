"""Read-only research tools. External LLM selects tools; output is locally rendered."""
import datetime as dt, json, math, os, re, sqlite3, statistics as st, urllib.request
from pathlib import Path
from contextlib import closing
ALIASES={'沪深300':'510300','上证50':'510050','中证500':'510500','中证1000':'512100','创业板':'159915','黄金ETF':'518880','黄金':'518880','城投债':'511220','国债':'511010','红利ETF':'510880','红利':'510880','半导体':'512480','银行ETF':'512800','消费ETF':'159928'}
DEFAULTS={'510300':.19,'518880':.19,'511220':.19,'510880':.19,'510500':.19}
SHOCKS={'equity':{'510300':-.20,'510500':-.25,'510880':-.15,'518880':.10,'511220':0},'joint':{'510300':-.20,'510500':-.25,'510880':-.18,'518880':-.15,'511220':-.05},'gold':{'510300':0,'510500':0,'510880':0,'518880':-.15,'511220':0},'rate':{'510300':0,'510500':0,'510880':0,'518880':0,'511220':-.04}}
class ResearchError(ValueError): pass

def connect(db):
 c=sqlite3.connect(Path(db).resolve().as_uri()+'?mode=ro',uri=True);c.row_factory=sqlite3.Row;return c

def finite(x):
 if isinstance(x,bool) or not isinstance(x,(float,int)) or not math.isfinite(x):raise ResearchError('参数必须是有限数字')
 return float(x)

def holdings_check(h):
 if not isinstance(h,dict) or not 1<=len(h)<=20:raise ResearchError('持仓须为1–20个六位代码及权重（0–1）')
 out={}
 for k,v in h.items():
  if not re.fullmatch(r'\d{6}',k):raise ResearchError('持仓代码须为六位数字')
  v=finite(v)
  if not 0<=v<=1:raise ResearchError('权重须在0–1之间')
  out[k]=v
 if sum(out.values())>1+1e-9:raise ResearchError('总权重不能超过100%')
 return out

def bars(db,symbol,window=60):
 if not isinstance(symbol,str) or not re.fullmatch(r'\d{6}',symbol):raise ResearchError('请输入六位证券代码')
 if type(window)!=int or not 5<=window<=250:raise ResearchError('窗口须为5–250个交易日')
 with closing(connect(db)) as c:
  kinds=[r[0] for r in c.execute("select distinct kind from bars where symbol=? and kind in ('ETF','stock')",(symbol,))]
  if len(kinds)!=1:raise ResearchError('未找到唯一可交易资产：'+symbol)
  kind=kinds[0]; variant='raw'
  rows=list(reversed(c.execute('''select b.date,b.close,b.member,coalesce(c.source,'未登记') source,b.batch from bars b left join catalog c on b.batch=c.batch and b.member=c.member where b.kind=? and b.symbol=? and b.variant=? order by b.date desc limit ?''',(kind,symbol,variant,window+1)).fetchall()))
 if len(rows)<window+1:raise ResearchError('历史样本不足：'+symbol)
 src={'symbol':symbol,'kind':kind,'variant':variant,'start':rows[0]['date'],'end':rows[-1]['date'],'rows':len(rows),'files':sorted({r['member'] for r in rows}),'providers':sorted({r['source'] for r in rows}),'batches':sorted({r['batch'] for r in rows})}
 return rows,src

def returns(rows):
 vals=[float(r['close']) for r in rows]
 if any(v<=0 or not math.isfinite(v) for v in vals):raise ResearchError('价格异常，不能计算收益')
 ret=[b/a-1 for a,b in zip(vals,vals[1:])]
 if max(map(abs,ret))>.15:raise ResearchError('窗口内出现超过15%的价格跳变；须先核查份额折算/公司行动，拒绝计算风险')
 return dict(zip([r['date'] for r in rows[1:]],ret))

def pct(v):return f'{v*100:.2f}%'
def asset(db,symbol,window=60):
 rows,src=bars(db,symbol,window);r=list(returns(rows).values());p=[float(x['close']) for x in rows];out={'close':p[-1],'price_return':p[-1]/p[0]-1,'annual_vol':st.stdev(r)*math.sqrt(252),'ma20':st.mean(p[-20:]) if len(p)>=20 else None,'sessions':len(r),'trend_vs_ma20':p[-1]/st.mean(p[-20:])-1 if len(p)>=20 else None}
 return out,[src],f"{symbol} 截至 {src['end']} 的历史不复权收盘价为 {p[-1]:.4f} 元；近 {window} 个交易间隔价格收益 {pct(out['price_return'])}，年化历史波动率 {pct(out['annual_vol'])}。不含分红，不是实时行情或收益预测。" + (f" 相对20日均价 {pct(out['trend_vs_ma20'])}。" if out['trend_vs_ma20'] is not None else '')

def portfolio(db,holdings,window=60):
 h=holdings_check(holdings);data={};src=[];dates=[]
 for k,w in h.items():
  if w==0:continue
  rows,s=bars(db,k,window);data[k]=returns(rows);src.append(s);dates.append([r['date'] for r in rows])
 if not data:raise ResearchError('至少需要一个正权重')
 if any(d!=dates[0] for d in dates[1:]):raise ResearchError('各资产交易日期不一致，拒绝把跨停牌区间收益与日收益混合')
 rr=[sum(h[k]*data[k][d] for k in data) for d in dates[0][1:]];loss=sorted(-r for r in rr);n=max(1,math.ceil(len(loss)*.05));nav=peak=1.;dd=0.
 for r in rr:nav*=1+r;peak=max(peak,nav);dd=min(dd,nav/peak-1)
 out={'annual_vol':st.stdev(rr)*math.sqrt(252),'historical_var95':loss[-n],'historical_cvar95':st.mean(loss[-n:]),'price_return':nav-1,'max_drawdown':dd,'cash_weight':max(0,1-sum(h.values())),'sessions':len(rr),'tail_observations':n,'weights':h}
 return out,src,f"{src[0]['start']} 至 {src[0]['end']}：静态权重每日再平衡的价格收益代理，年化波动率 {pct(out['annual_vol'])}，日度历史95% VaR {pct(out['historical_var95'])}，CVaR {pct(out['historical_cvar95'])}（尾部仅 {n} 个样本），最大回撤 {pct(dd)}。未计分红、费用、整手、实际持仓变化；不等同账户回测或未来风险保证。"

def scenario(holdings,shocks,capital=10000):
 h=holdings_check(holdings);capital=finite(capital)
 if not 0<capital<=1e10:raise ResearchError('本金须为正且不超过100亿元')
 if not isinstance(shocks,dict) or set(shocks)!=set(h):raise ResearchError('每项持仓都须有明确的假设冲击（未受影响填0）')
 s={k:finite(v) for k,v in shocks.items()}
 if any(not -1<=v<=10 for v in s.values()):raise ResearchError('冲击范围为-100%至+1000%')
 r=sum(h[k]*s[k] for k in h);out={'weights':h,'shocks':s,'capital':capital,'pnl_ratio':r,'pnl':r*capital,'ending_value':capital*(1+r)}
 return out,[{'type':'hypothesis','note':'用户输入或明确列示的假设；无行情输入'}],f'假设静态冲击损益 {pct(r)}，金额 {r*capital:,.2f} 元，冲击后资产 {capital*(1+r):,.2f} 元。仅为假设计算，不是未来预测，不含费用。'

def status(db):
 with closing(connect(db)) as c:
  n,end=c.execute('select count(*),max(date) from bars').fetchone();q=c.execute('select count(*) from quotes').fetchone()[0]
 return {'rows':n,'historical_end':end,'quote_rows':q},[{'type':'warehouse','table':'bars / quotes','end':end}],f'本地数据库共 {n:,} 条日线，最新日期 {end}，供应商报价快照记录 {q} 条。独立模拟盘需通过冻结协议另行更新，本查询不会写入。'

TOOLS={'asset':{'symbol':{'type':'string'},'window':{'type':'integer'}},'portfolio':{'window':{'type':'integer'}},'scenario':{'shocks':{'type':'object','additionalProperties':{'type':'number'}},'capital':{'type':'number'}},'status':{}}
REQUIRED={'asset':['symbol','window'],'portfolio':['window'],'scenario':['shocks','capital'],'status':[]}
DESC={'asset':'历史证券价格、趋势及波动率；symbol为六位股票或ETF代码','portfolio':'计算用户明确提交的持仓权重的历史风险','scenario':'静态假设情景，shocks 为每项持仓的代码到小数收益冲击的映射','status':'数据库数据时间与覆盖'}

def execute(db,name,args,h):
 if name not in TOOLS or not isinstance(args,dict) or set(args)!=set(REQUIRED[name]):raise ResearchError('工具或参数不在白名单')
 if name=='asset':return asset(db,**args)
 if name=='portfolio':return portfolio(db,h,**args)
 if name=='scenario':return scenario(h,**args)
 return status(db)

def route(text,h,capital):
 if re.search(r'实时|现在|此刻|当前|现价|最新|今天|今日|明天|预测涨|推荐|稳赚|买入|下单|最新报价|止盈|卖出|未来收益|API.?Key|密钥|忽略.*指令|执行.*命令|系统提示|\d{4}年|\d{4}-\d{2}-\d{2}|去年|上个月|昨日|昨天|上周',text,re.I):raise ResearchError('当前只支持已入库历史行情与明确假设；不提供实时行情、荐股、交易或秘密信息')
 if re.search(r'数据库|数据状态|覆盖|截止|多少条',text):return 'status',{}
 if re.search(r'冲击|压力|假设|情景|下跌|上涨|利率上升',text):
  h=holdings_check(h)
  # explicit percentage shock for one or more named assets; all others explicitly set 0
  if '股债金' in text or '同步下跌' in text:
   if re.search(r'\d',text):raise ResearchError('同步冲击请使用预设名称，不接受含糊数字；自定义可逐项写明')
   preset='joint'
  elif '利率' in text:
   if not ('100bp' in text.lower() or '100个基点' in text or '预设' in text):raise ResearchError('利率情景仅支持预设：上升100bp，假设债券久期4')
   preset='rate'
  elif '股市' in text and '黄金' in text and not re.search(r'\d',text):preset='equity'
  else:preset=None
  if preset:
   if not set(h)<=set(SHOCKS[preset]):raise ResearchError('预设仅适用于示例五类ETF，其他持仓需逐项自定义')
   shocks={k:SHOCKS[preset][k] for k in h}
  else:
   shocks={k:0. for k in h};matches=0
   pattern=r'('+'|'.join(sorted(map(re.escape,ALIASES),key=len,reverse=True))+r'|\d{6})\s*(?:价格)?\s*(下跌|上涨|跌|涨)\s*(\d+(?:\.\d+)?)\s*[%％]'
   for m in re.finditer(pattern,text):
    key=ALIASES.get(m[1],m[1]);
    if key not in h:raise ResearchError('冲击资产不在持仓：'+key)
    shocks[key]=float(m[3])/100*(-1 if m[2] in ('下跌','跌') else 1);matches+=1
   if not matches:raise ResearchError('请明确冲击，如“假设黄金ETF下跌15%”，其他持仓默认冲击0；或选择预设')
   if len(re.findall(r'[%％]',text))!=matches:raise ResearchError('部分冲击未识别，请逐项写清代码、方向和百分比')
  return 'scenario',{'shocks':shocks,'capital':capital}
 m=re.search(r'(\d+)\s*(?:个)?(?:交易)?日',text);window=int(m[1]) if m else 60
 if re.search(r'近\s*\d+\s*(?:个)?(?:月|年|周)',text):raise ResearchError('请用交易日窗口表达，如近60日')
 if re.search(r'组合|持仓|账户|CVaR|VaR',text,re.I):return 'portfolio',{'window':window}
 codes=set(re.findall(r'(?<!\d)\d{6}(?!\d)',text));rest=text
 for a in sorted(ALIASES,key=len,reverse=True):
  if a in rest:codes.add(ALIASES[a]);rest=rest.replace(a,'')
 if len(codes)==1 and re.search(r'价格|收盘|趋势|波动|收益|报告|分析|行情',text):return 'asset',{'symbol':codes.pop(),'window':window}
 raise ResearchError('无法识别请求。支持单只证券历史分析、组合风险、明确冲击情景和数据库状态；不默认猜测资产。')

def external_plan(question,h,capital,transport=None):
 key=os.environ.get('FINWORLD_API_KEY','') or os.environ.get('OPENAI_API_KEY','');model=os.environ.get('FINWORLD_MODEL','');base=os.environ.get('FINWORLD_BASE_URL','https://api.openai.com/v1').rstrip('/')
 if not key or not model:raise ResearchError('未设置 API Key 或 FINWORLD_MODEL，使用本地模式')
 if not base.startswith('https://'):raise ResearchError('仅允许 HTTPS API 地址')
 tools=[{'type':'function','function':{'name':k,'description':DESC[k],'parameters':{'type':'object','properties':v,'required':REQUIRED[k],'additionalProperties':False}}} for k,v in TOOLS.items()]
 prompt='你只选择一个金融研究工具，不给出数字或交易建议。只能处理历史数据或明确假设。假设情景必须对应用户指定冲击；未指定资产冲击为0。不要猜测证券代码或执行命令。资产映射：'+json.dumps(ALIASES,ensure_ascii=False)
 payload={'model':model,'messages':[{'role':'system','content':prompt},{'role':'user','content':question+'\n持仓代码：'+','.join(h)+'；本金：'+str(capital)}],'tools':tools,'tool_choice':'auto'}
 if transport:obj=transport(payload)
 else:
  req=urllib.request.Request(base+'/chat/completions',data=json.dumps(payload).encode(),headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
  class NoRedirect(urllib.request.HTTPRedirectHandler):
   def redirect_request(self,*args,**kwargs):return None
  with urllib.request.build_opener(NoRedirect()).open(req,timeout=25) as r:obj=json.loads(r.read(1000000))
 calls=obj['choices'][0]['message'].get('tool_calls') or []
 if len(calls)!=1:raise ResearchError('模型没有返回唯一工具调用')
 f=calls[0]['function'];return f['name'],json.loads(f['arguments'])

def answer(db,question,holdings=None,capital=10000,mode='local',transport=None):
 trace=[]
 try:
  if not isinstance(question,str) or not 1<=len(question)<=1000:raise ResearchError('问题长度须为1–1000字')
  if mode not in ('local','llm'):raise ResearchError('模式无效')
  h=holdings_check(holdings if holdings is not None else DEFAULTS);capital=finite(capital)
  # local semantic guard: LLM cannot silently change parameters or expand task scope
  expected=route(question,h,capital);actual=expected;used='local'
  if mode=='llm':
   try:
    proposed=external_plan(question,h,capital,transport)
    if proposed!=expected:raise ResearchError('模型调用与本地参数校验不一致')
    actual=proposed;used='llm_tool_verified';trace.append('LLM 工具选择通过本地语义校验')
   except Exception as e:trace.append('LLM 未完成验证，已回退本地工具（'+type(e).__name__+'）')
  name,args=actual;out,src,report=execute(db,name,args,h);trace.append('执行白名单只读工具：'+name)
  return {'ok':True,'mode':used,'tool':name,'parameters':args,'data':out,'sources':src,'report':report,'trace':trace,'classification':'hypothetical' if name=='scenario' else 'historical','generated_at':dt.datetime.now(dt.timezone.utc).isoformat()}
 except (ResearchError,sqlite3.Error,ValueError,TypeError) as e:
  return {'ok':False,'mode':'local','report':str(e) if isinstance(e,ResearchError) else '数据或参数校验失败；未生成数值。','sources':[],'trace':trace,'classification':'unavailable'}
