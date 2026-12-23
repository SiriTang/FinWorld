# FinWorld V1.1 Mist — daily ETF data & research operations

V1.1 builds on V1.0, preserves the original V0.6 freeze, and adds a local, auditable daily workflow. No automated brokerage trading.

## Windows 快速开始

1. 解压私人运行包到新目录，**不要覆盖旧仓库或旧 workspace.sqlite**。旧版有个人持仓和聊天时，关闭旧服务后备份并复制其 workspace.sqlite；不要复制到公开仓库。
2. Python 3.13 已安装时，首次双击 `setup_v11.bat`，安装 pandas 与 AKShare。安装失败可先运行 `py -3.13 daily11.py` 生成离线报告（仅 pandas 已安装时）。本版仍支持原 V1.0 的可选 LLM，详见 README_V10.md。
3. 双击 `run_daily.bat`，拉取从 2026-12-16 到昨日的累计原始 ETF 日线、供应商交易日历和分红记录；保存带 SHA-256 的来源 ZIP。会从新浪 ETF 日线回退至东方财富；失败不填充、不猜测行情。实际耗时取决于源站。也可以手工传入本版采集 ZIP：`py -3.13 daily11.py --archive "path.zip"`。数据更新失败退出码 1，但保留日报。
4. 双击 `run_v11.bat`，打开 http://127.0.0.1:8765/daily 。刷新按钮只读取最近已完成日报，不调用外网。下载按钮导出 Markdown。
5. 要每天 08:30 自动采集，手动运行 `install_daily_task.bat` 并检查 Windows Task Scheduler 中的 FinWorld V1.1 Daily ETF Research。按电脑本地时间；需用户登录且任务可以执行，休眠/关机/断网期间不保证执行。删除该任务即可停止。脚本不会自动启用调度，也不会自动触发模拟盘。定时任务未在 Windows 实机验证。

每次运行生成 `daily_runs/<run_id>/result.json`、`report.md`，成功采集时保留原始 ZIP。报告仅指该次运行，旧结果不被覆盖。`latest.json` 只在报告完整保存后更新。崩溃可能留下 `.daily.lock`；先确认进程已经停止再手动删锁。请备份 warehouse.sqlite、workspace.sqlite 和 daily_runs。不要将私人报告或输入 ZIP 上传公开仓库。

## Data-quality gates
- 固定 22 只原冻结 ETF，累计范围从历史样本结束翌日起，排除当前/未来日；按 AKShare 新浪交易日历检查每个标的每个区间交易日。
- 清单、来源 API 名、数据成员 SHA-256、日期范围、重复日期、OHLC 正值及高低关系、成交量/额负数；任何缺失/冲突拒绝整批新增。已有记录只核对 OHLC，不改写历史；大于15%的开盘跳跃停止并要求人工审核。SHA 校验只证明文件完整性，不能认证供应商或人工证据。
- 只更新 ETF 不复权日线；股票、期货、指数、债券、后复权仍为历史快照。不会补造缺口。供应商日历非交易所独立认证；源站接口变更或日历不完整将阻塞。周末/节假日有可能触发按自然日的保守陈旧告警。成交量/额口径可能因供应商不同，不作为收益计算依据。
- 风险阈值：原始收盘变动绝对值 5%，20 间隔年化原始价格波动率 30%，持仓权重 40%，行情距今 3 个自然日。只是研究告警默认值，并非经优化的交易信号；原始价格可能因分红折算跳变。组合只能在同日历史价格完整时估值。债券指数 value series 不计入 OHLC 数。
- 完整更新需要实际 API 成功。当前开发环境未安装 AKShare，通过真实历史仓库运行采集失败路径；22 项新增软件测试使用临时明确标注的测试夹具，不是行情、实际收益或 API 验证。

## V0.6 independent paper audit (manual, optional)
冻结文件、参数和原始代码不变。只在数据覆盖 >2026-12-16 且全部22只 ETF 公司行动有证据后允许原引擎。新公告、分红、份额折算、异常跳价、缺数据等均拒绝；没有数据则不可用，不是零收益。 
- 若有有效累计 ZIP，`py -3.13 daily11.py --archive "path.zip" --review-template "review.json"` 创建待审模板。
- 核查每只 ETF 官方基金公告/交易所公司行动，填写具体可追溯 HTTPS 证据链接、审核人及日期、状态。仅在确认全区间没有新增公司行动时填写 no_new_actions；否则保持 pending，**不得绕过审核**。人工证据是用户声明，不是系统独立查证。源站分红资料失败不意味着没有公司行动。
- 需要原研究依赖时运行 `setup_paper.bat`（含 PyTorch，较大；实际依赖环境与模型兼容性未验证）。
- `py -3.13 daily11.py --archive "path.zip" --review "review.json" --paper`。必须显式运行；完整重放到新目录、检查所有9账户/日期/净值、保留日志和原始冻结哈希。成功才显示独立模拟净值（不是券商真实成交）。新公司行动需要另立研究版本，不能修改冻结协议。当前无新增真实行动审核及可回放数据，因此没有实际前向结果；原引擎的新增行情执行尚未实测。
- 若历史输入格式、依赖或模型不兼容，继续阻塞并检查日志，不产生模拟收益。

## HTTP (localhost only)
`GET /daily`；`GET /api/v1/daily`；`GET /api/v1/daily/report`。只读，沿用 Host / Origin 校验。无自动对外发送报告。报告使用确定性程序生成，不需要 API key，不冒充 LLM。V1.0 其它 API 保留。Docker 文件只保留 V1.0 服务配置；日任务不包含在容器调度中，Docker 未验收。公开版不包含数据库、冻结文件、私人持仓或模型权重，网页为静态发布快照。

## Testing
`python -m unittest discover -s tests -p "test_*.py" -v`。
历史快照的原 V1.0 回归断言针对原始数据库，若日后导入真实新增行情，保留原始快照单独做回归。
