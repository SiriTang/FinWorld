# FinWorld Terminal V1.0 — local research workspace

This is an AI-assisted research product prototype, not an autonomous trading system, investment recommendation or production-ready service. Market results are historical. No new strategy return or external LLM response was produced in this release.

## Windows / 本地运行
1. 解压私人 ZIP 至普通目录（勿直接在压缩包运行）。Python 3.13 已安装时双击 `run_v1.bat`，它会安装 pandas 依赖并启动浏览器。也可执行 `python -m pip install -r requirements.txt` 和 `python server.py --open`。
2. 打开 http://127.0.0.1:8765/ 。保持窗口运行。若旧 V0.9 占用端口先关闭旧服务，或 `python server.py --port 8766 --open`。
3. AI投研 Agent 可直接问“沪深300近60日价格；解释JEPA”，再问“那20日呢”。支持最多4个显式步骤，以分号/换行/然后分隔；如需组合分析先创建组合、手工录入交易并选择该组合。持仓与会话保存在 `workspace.sqlite`，它与 `warehouse.sqlite` 分离。退出后可重开；备份工作区需先关闭进程。私人包没有预置个人持仓或聊天。
4. 知识库内置8条摘要/方法笔记（I-JEPA、V-JEPA 2、Function Calling、产品及金融风险方法）。`knowledge/notes.json` 可离线维护；条目需包含 id/title/source/text。采用中文字符/双字及英文词 BM25，不用向量数据库，不联网抓论文全文，不执行文档指令；匹配结果可能含相关但不精确的资料。答案以引用摘录为主，不做无依据生成。
5. 数据中心与研究终端沿用 V0.8/V0.7；原 V0.9 单轮工具仍可打开 `/agent`。增量采集、报价接口沿用上一版，未在本轮联网验证。真实历史数据截至2026-12-15，报价快照0；最新不等于实时。

## Optional LLM / 外部模型（默认关闭）
在 PowerShell 中设置会话变量，不要把密钥提交 GitHub：
```
$secret = Read-Host 'API Key' -AsSecureString
$env:FINWORLD_API_KEY = [System.Net.NetworkCredential]::new('', $secret).Password
$env:FINWORLD_MODEL = Read-Host 'Chat Completions tool-capable model ID'
$env:FINWORLD_BASE_URL = 'https://api.openai.com/v1'
py -3.13 server.py --open
```
界面选择 LLM 并确认发送。依据 https://developers.openai.com/api/docs/guides/function-calling 的工具调用约定；兼容厂商需自行验证。每个显式步骤允许 LLM 选择工具，且必须与本地白名单解析完全一致；失败回退。工具计算、来源、报告由程序生成。不是自由规划、多工具自主循环或生成式RAG；不会把知识库全文、模型文件或数据库传给模型。外部发送内容为用户问题（含继承的证券代码）、持仓代码、本金；请勿输入敏感信息。真实 API 费用另计，本轮只有模拟响应测试，没有付费调用。

## Architecture
```
Browser / local terminal
  -> HTTP loopback API (Host / Origin / body checks)
    -> Workspace: sessions, context, manual positions/trades (workspace.sqlite)
    -> bounded planner: parse explicit steps -> optional LLM validation -> execute -> verify sources -> report
      -> read-only market DB (warehouse.sqlite)
      -> risk & hypothetical scenario tools (agent.py)
      -> BM25 knowledge notes (knowledge/notes.json)
    -> model registry / SHA256 checks (models/registry.json)
    -> V0.6 frozen protocol (read-only; update via separate CLI)
```
Model registry includes 21 ETF-JEPA checkpoints, 28 V0.4b ridge artifacts, 2 V0.6 allocation artifacts (parameter + source). V0.7 conditional risk/RL entry is metadata only. No automatic online inference/retraining or model promotion. Private model paths are verified but not loaded by the registry.

## API contracts
All API requests local only, JSON for POST. `GET /api/status`, `/api/symbols`, `/api/bars`, `/api/quotes`, `/api/series` preserved. New:
| Method | Path | Parameters |
|---|---|---|
| GET | /api/v1/sessions | none |
| POST | /api/v1/session | title |
| GET | /api/v1/history | id |
| POST | /api/v1/chat | sid, question; optional mode, pid or holdings+capital |
| GET | /api/v1/portfolios | none |
| POST | /api/v1/portfolio | name, cash |
| GET | /api/v1/portfolio | id |
| POST | /api/v1/trade | pid, symbol, side (buy/sell), units, price, fee |
| GET | /api/v1/knowledge | q |
| GET | /api/v1/models | none |
| GET | /api/v1/frozen | none |

Manual ledger checks known security, finite price, positive integer units, cash, and overselling. Trade prices are user inputs, not market execution; no historical trade date, fees auto-calculation, split/dividend accounting, T+1, FIFO tax lots, or realized P&L. Historical mark is available only if all positions have the latest raw daily date, not realtime account value. Risk metrics remain a fixed-weight price-return proxy, not actual account performance. No automatic risk alerts or broker orders. No authentication/multi-tenancy/encryption; use trusted single-user localhost only. Session histories persist locally, not cloud.

## Container deployment (configuration, NOT tested)
Docker is not installed in the authoring environment. Dockerfile targets Python 3.13 and keeps the service loopback-bound. For Linux Docker host network (not ordinary bridge port mapping):
```
docker build -t finworld:1.0 .
mkdir -p state
docker run --rm --network host -v "$PWD/warehouse.sqlite:/data/warehouse.sqlite:ro" -v "$PWD/state:/state" -v "$PWD/baseline_v06:/app/baseline_v06:ro" -v "$PWD/models/alpha_v04b:/app/models/alpha_v04b:ro" finworld:1.0
```
Docker Desktop host networking is configuration-dependent and unverified; use Windows native startup first. Do not publish service to the Internet. Quote/update collectors run outside the read-only container. For frozen replay install original V0.6 research dependencies separately (torch, scipy, scikit-learn, etc.), then use original command `python verify_freeze.py --v6 baseline_v06 --update NEW_ETF.zip --out NEW_DIR`. No forward return is computed by this release. Previous 9 hashes verified unchanged; cutoff 2026-12-16; original 9 accounts, independent days 0.

## Acceptance (actual)
`python -m unittest discover -s tests -v` — 61 tests passed on the private V0.9 snapshot (25 new + 36 inherited). Inherited tests include fixed snapshot assertions and must be adapted after data updates. `tests_v10.log` contains results. `tests/browser_acceptance.py` exercises seven screens via a browser-to-actual-local-HTTP bridge because sandbox Chromium blocks direct loopback; native browser-to-server, Windows startup, Docker and live LLM remain unverified. Test ledger uses clearly synthetic user-entered transaction prices, never represents market results. No new historical backtest performed. No raw data in public package. Public demo is static: interactive hypothetical calculation and knowledge retrieval; no live API or stored private portfolio. 

## Security and distribution
Never publish private ZIP, warehouse, workspace state, weights, credentials or raw transactions. Check data-provider terms before publicly distributing aggregate research outputs. Public source uses the same application logic but needs a locally supplied private warehouse to run. Public model registry exposes metadata only. No license decision is assumed; code reuse terms can be selected by the owner. See portfolio case study and release notes.
