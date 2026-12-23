# FinWorld — Financial World Modeling & Quantitative Research Lab

**V1.1 Mist · AI-assisted research & daily operations prototype**

[Product demo](https://siritang.github.io/FinWorld/) · [Case study](PRODUCT_CASE_STUDY.md) · [V1.1 application source](v11/) · [Technical setup](v11/README_V11.md) · [V1.1 release](V11_RELEASE.md) · [Daily monitor](https://siritang.github.io/FinWorld/daily.html) · [Mist theme](THEME_MIST.md)

FinWorld explores financial world models, cost-aware quantitative research and tool-grounded AI workflows for China markets. It integrates a local data center, historical research, portfolio risk, scenario analysis, a knowledge retrieval layer and a model registry. It does not offer live investment advice or automated trading.

| V1.1 private acceptance | Result |
|---|---:|
| Historical OHLC records (multiple adjustment variants) | 1,518,980 |
| Automated software tests passed | 83 (22 new in V1.1) |
| Verified model/config/source artifacts | 51 |
| Frozen V0.6 checksum matches | 9/9 |
| Live LLM calls / independent forward returns | none / unavailable |

The data snapshot ends on 2026-12-15. V1.1 attempted a collection on 2026-12-23, but AKShare was not installed in the authoring environment: zero new rows, no independent forward returns. Daily monitoring is implemented with append-only data validation, risk alerts, and a manual corporate-action gate. The new public view is a dated status snapshot, not a running service. Previous experiments do not establish statistically significant Alpha. GitHub Pages only serves a static browser-based demo: hypothetical calculations and keyword notes. It does not access the private market DB, execute Python or run a live LLM.

## Daily research operations

`AKShare / local provider archive → integrity + session check → atomic raw ETF append → data health / risk report → manual company-action review → frozen replay (explicit only)`. Daily refresh is ETF raw only. No automatic broker execution.

## Architecture
```mermaid
flowchart TD
    U[Terminal] --> S[Session and portfolio context]
    S --> P[Bounded multi-step workflow]
    P --> L[Optional LLM tool selection]
    L --> G[Allowlist and argument validation]
    P --> G
    G --> T[Deterministic market / risk tools]
    G --> K[BM25 knowledge notes]
    T --> D[(Private market SQLite)]
    T --> R[Source-grounded report]
    K --> R
    S --> W[(Separate local workspace)]
    U --> M[Model registry]
    U --> F[V0.6 frozen protocol]
```

## Run locally
See [v11/README_V11.md](v11/README_V11.md). Supply your own compatible V0.8/V0.9 private `warehouse.sqlite` (not distributed here), then `cd v11`, `python -m pip install -r requirements.txt`, `python server.py --open`. Without an API key the local deterministic mode remains available. Private model files and the frozen baseline are not distributed, so their entries remain metadata-only in the public code. Tests requiring the original private snapshot skip without it; results above are for the private release. Native Windows, Docker and a real external LLM call have not been validated. Do not expose the local service publicly.

AI-assisted development; project owner is responsible for understanding, testing and deploying the software. Research only. No performance guarantee. No license change assumed.
