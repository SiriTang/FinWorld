# FinWorld — Financial World Modeling & Quantitative Research Lab

**V1.0 Mist · AI-assisted research product prototype**

[Product demo](https://siritang.github.io/FinWorld/) · [Case study](PRODUCT_CASE_STUDY.md) · [V1.0 application source](v10/) · [Technical setup](v10/README_V10.md) · [Mist theme](THEME_MIST.md)

FinWorld explores financial world models, cost-aware quantitative research and tool-grounded AI workflows for China markets. It integrates a local data center, historical research, portfolio risk, scenario analysis, a knowledge retrieval layer and a model registry. It does not offer live investment advice or automated trading.

| V1.0 private acceptance | Result |
|---|---:|
| Historical OHLC records (multiple adjustment variants) | 1,518,980 |
| Automated software tests passed | 61 (25 new) |
| Verified model/config/source artifacts | 51 |
| Frozen V0.6 checksum matches | 9/9 |
| Live LLM calls / independent forward returns | none / unavailable |

The data snapshot ends on 2026-12-15. No new strategy returns are produced in V1.0. Previous experiments do not establish statistically significant Alpha. GitHub Pages only serves a static browser-based demo: hypothetical calculations and keyword notes. It does not access the private market DB, execute Python or run a live LLM.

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
See [v10/README_V10.md](v10/README_V10.md). Supply your own compatible V0.8/V0.9 private `warehouse.sqlite` (not distributed here), then `cd v10`, `python -m pip install -r requirements.txt`, `python server.py --open`. Without an API key the local deterministic mode remains available. Private model files and the frozen baseline are not distributed, so their entries remain metadata-only in the public code. Tests requiring the original private snapshot skip without it; results above are for the private release. Native Windows, Docker and a real external LLM call have not been validated. Do not expose the local service publicly.

AI-assisted development; project owner is responsible for understanding, testing and deploying the software. Research only. No performance guarantee. No license change assumed.
