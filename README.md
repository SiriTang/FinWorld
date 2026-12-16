# FinWorld · Financial World Modeling & Quantitative Research Lab

> A research prototype exploring whether self-supervised market representations improve portfolio decisions in Chinese financial markets.

[Interactive research demo](docs/index.html) · [Methodology](research/METHODS.md) · [Experiment metrics](research/metrics.csv) · [中文介绍](#中文介绍)

**Public preview v0.1.0 / research engine V0.6.** This is a portfolio research project, not a validated investment strategy or a live trading service.

## Why FinWorld?

Can latent market-state prediction improve investment decisions after realistic transaction costs, discrete trading lots and risk constraints? FinWorld tests that question against simpler alternatives, including when the simpler model wins.

## Architecture

```mermaid
flowchart LR
    A[Authorized market data] --> B[Corporate action checks]
    B --> C[Walk-forward features]
    C --> D[JEPA / HMM / trend / volatility]
    C --> E[Stock Alpha / Ridge]
    D --> F[Allocation: fixed / RP / HRP]
    E --> F
    F --> G[MILP integer lots]
    G --> H[Next-open account simulation]
    H --> I[Bootstrap and comparison]
    H --> J[Research dashboard]
```

## Research evidence

Historical data through 2026-12-15; test window 2020–2026. 22 ETF series, 21 ETF JEPA-like training runs, 64 backtest configurations and 5,090 MILP optimal-status solves (0.5% relative tolerance). Historical data have been reused across versions.

| CNY 10,000, base cost | Total return | CAGR | Max drawdown |
|---|---:|---:|---:|
| Fixed allocation / MILP | 34.52% | 4.54% | −15.81% |
| Fixed half risk | 40.26% | 5.19% | −9.66% |
| JEPA timing | 46.52% | 5.88% | −15.53% |
| Stock Alpha + ETF | 113.80% | 12.03% | −18.76% |

**Negative results matter:** no strategy passed the 5% familywise significance threshold in the V0.6 test. Mean ETF-JEPA return-prediction correlation was near zero. The hybrid result is survivor-sensitive. No independent forward observations are included. These are historical simulations, not projected returns.

## Quick start

Open `docs/index.html` in a browser: no Python or external JavaScript required. The demo contains aggregate experiment results and monthly derived portfolio NAV, not live prices. To host, configure GitHub Pages from `main` / `docs`.

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

The tests use small, explicitly synthetic numerical fixtures to verify algorithm invariants, not financial performance. Python 3.13 is a reasonable local choice; tests in this release ran in the existing environment. Dependency versions may differ.

### Reproduce the historical study (private inputs required)

The public repository intentionally excludes vendor quotes, source ZIPs, stock prediction arrays, detailed trade records and weights. Owners of the original private FinWorld V0.6 package can place its `frozen_etf.zip`, `prior_inputs.npz`, `stock_actions.csv` at the repo root, then run:

```bash
python run.py --etf frozen_etf.zip --prior prior_inputs.npz --actions stock_actions.csv --out results_final
python significance.py
python dashboard.py
```

Use a separate copy for reruns; never overwrite frozen forward artifacts. `pipeline/train_stock_alpha.py` is the original V0.4b stock training entry point; the V0.6 stock action table came from the earlier V0.4a pipeline. Rebuilding all private inputs from scratch is not yet an end-to-end public workflow. `collector/collect_etf.py` provides a vendor-dependent AKShare collection entry point; schema normalization and coverage checks may be needed. Install `akshare` separately if using it. `paper_update.py` requires the original frozen private files and hashes; no forward data are provided. Only use trusted local model/NPZ/joblib files (deserialization risk).

## Repository map

- `run.py`: ETF action repair, market representations, allocation and account simulator.
- `pipeline/`: prior stock Alpha training code.
- `collector/`: AKShare forward data collection.
- `research/`: methodology, aggregate historical metrics and statistical diagnostics.
- `docs/`: static interactive project website.
- `tests/`: local smoke/invariant tests.

## Limitations and disclosure

Retrospective ETF selection, original stock survivor bias, incomplete payment dates and exact trading constraints, reused historical window, and no live verification. The project is not an exact implementation of LeJEPA or a causal simulator of market impact. See the full methodology for data sources and assumptions. AI-assisted research and implementation; the portfolio owner should review and be able to explain the code before presenting it. No license selected yet; public visibility does not imply an open-source license or permission to redistribute data. No investment advice.

## 中文介绍

FinWorld 是一个金融世界模型与量化研究项目。它结合 JEPA 自监督表征、传统 Alpha 模型、多资产配置、整数手优化、交易成本模拟与统计显著性检验，探索金融 AI 是否能带来可验证的决策价值。

项目已完成历史实验与交互式可视化。未证明稳定盈利，尚无独立模拟盘收益。原始行情与模型权重不随公开仓库发布。下一步是补足数据审计、扩大自动化测试、实现完整可复现数据管线，并按冻结参数开展真实新增行情验证。
