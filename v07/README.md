# V0.7 research source (public)

See `../V07_RELEASE.md` for findings and limitations. `research.py`, `diagnostics.py`, `engine.py` and `dashboard.py` contain the actual research pipeline. The published HTML is `../docs/index.html`. Full reproduction requires privately held V0.6 baseline: `frozen_etf.zip`, `prior_inputs.npz`, `stock_actions.csv`, `freeze.json`, original `run.py`, `paper_update.py`, and `results_final/` gates, annual parameters and model weights. These files are not included in the public repository; use licensed data and the original private research snapshot.

```
python -m pip install -r requirements.txt
python research.py --v6 PATH_TO_PRIVATE_V06 --out rerun
python diagnostics.py --v6 PATH_TO_PRIVATE_V06 --out rerun
python dashboard.py --out rerun --dest local_dashboard.html
```

The frozen V0.6 protocol is not modified. `forward.py` only delegates to the original immutable protocol. `report_agent.py` is offline rule-based reporting. `research/` contains summary results, not raw prices, weights or trade histories. No claim of proven alpha or live trading. See project root release notes and the previous V0.6 methods for historical data limits. Public website only permits precomputed action presets; the private site permits custom risk calculations using historical analog arrays.
