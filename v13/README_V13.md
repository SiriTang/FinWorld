# FinWorld V1.3 — Financial World Model 3.0 (Mist)
Research-only release. The original V0.6 frozen baseline remains byte-identical.
## Private Windows
1. Unzip to a new directory, do not overwrite personal workspace.sqlite. Use Python 3.13.
2. Run setup_v13.bat once if dependencies are missing. Existing V1.2 Python environment works if all imports succeed.
3. Run run_v13.bat; keep the console open. Open http://127.0.0.1:8765/world if browser does not open. This starts the service, not training. If connection is refused, check console for import/port errors. If port is taken, use `py -3.13 server.py --port 8766 --open`.
4. Run run_world.bat to recompute V1.3. It reads the original database without writing and replaces saved results in research_runs/v13. Back up original results before rerunning. V1.2 research is separate under run_research.bat. No new market data or broker order is performed.
5. The local /world UI displays historical results, cost/capital filters, time-varying past correlations, and hypothetical action-conditioned scenarios. /intelligence, /daily and / retain earlier modules. See V13_EXPERIMENT_REPORT.md for precise methodology and limitations.
## CLI
`python research13.py --db warehouse.sqlite --out research_runs/v13`; `python -m unittest discover -s tests -p "test_*.py" -v`. Use original trusted warehouse plus baseline_v06 files. Source snapshot is intentionally fixed to 2026-12-15. The public repository omits these private data, residual samples, ledgers and weights; without them the local world UI must display unavailable. Public static page shows aggregate historical evidence only.
## Boundaries
Price-taking scenario, not market impact or causal market prediction; raw historical opening-price proxies, not total-return or actual broker fills. 20-session rebalancing, 100-unit lots, no shorting or borrowing, same 60% individual target cap (integer rounding / drift may exceed target), fees and liquidation; no verified full company actions, exchange-level tradability or point-in-time universe. No proof of Alpha or independent forward performance.
