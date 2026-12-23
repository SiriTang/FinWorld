# FinWorld V1.2 Research Intelligence
本版从研究功能走向实证和反证。保留 V1.0 Agent/组合/知识库、V1.1 每日更新以及原 V0.6 冻结模拟盘。

1. 解压私人版到新目录，不覆盖旧版个人 workspace.sqlite。首次运行 setup_v12.bat 安装 Python 3.13 依赖；已有环境可运行 `python -m pip install -r requirements_research.txt -r requirements.txt`。
2. run_v12.bat 打开本地 http://127.0.0.1:8765/intelligence 。新版采用实际保存的研究结果。
3. 可运行 run_research.bat 重跑历史研究；仅查询 2026-12-15 之前日线，不写行情数据库或冻结文件。输出 research_runs/v12/*.csv, results.json（重跑会覆盖这个研究目录，先备份需要保留的旧评测）。请使用原始历史快照；如继续使用新仓库，研究仍固定截止日，Agent 快照评测可能因数据库更新而不同。
4. 每日采集仍用 run_daily.bat；Windows 定时任务由 install_daily_task.bat 手工启用。V1.1 限制及独立前向闸门见 README_V11.md。
5. 私人版阅读 V12_EXPERIMENT_REPORT.md；公开版阅读根目录 V12_RELEASE.md 与本目录 PAPER_REVIEW_V12.md。结论是回顾性评测而非真实收益；严格区分价差/收益、模型代理、假设情景和独立前向。
6. `GET /intelligence` / `GET /api/v1/intelligence` 只读保存结果，本地 Host/Origin 检查。公开源码没有历史行情、私人模型权重/训练样本或冻结文件；没有数据则显示无报告。
7. Python research12.py 使用固定训练参数和三种子，NumPy非线性预测嵌入，未复刻标准 JEPA 或论文模型。使用 train-only scaling / PCA / probe / industry edges。ETF原始价格输入仅做过去截尾；没有完整公司行动或时点基本面，不能宣称消除全部数据源偏差。
