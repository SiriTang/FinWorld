# FinWorld V1.1 Mist — research operations release
Date: 2026-12-23 (Beijing time).

V1.1 adds local daily ETF ingestion, source integrity and completeness checks, read-only data health and risk monitoring, a manually gated frozen replay workflow, and exportable research reports. Existing multi-turn AI research workspace, portfolio ledger, knowledge notes, research terminal and model registry remain available.

## Actual acceptance
| Check | Result |
|---|---|
| Private historical OHLC rows (includes multiple variants) | 1,518,980 |
| Raw ETF symbols at last historical date 2026-12-15 | 22/22 |
| Private software tests | 83 passed (22 new; test fixtures isolated) |
| Public software tests | 33 passed, 50 skipped because no private data |
| V0.6 checksums | 9/9 original hashes match |
| Attempt to collect on 2026-12-23 | Failed: AKShare not installed in authoring environment |
| New real bars imported | 0 |
| Frozen independent forward result | Unavailable; no new real checked data or company-action review |
| External LLM calls | None |
| Windows scheduling and real-provider integration | Implemented, not validated on Windows or live API |
| Public deployment | Static documentation and actual dated status snapshot only |

No claim of investment performance, live prices, verified new corporate actions or independent validation. The private data remains unchanged. Test fixtures are not market observations. See [local setup and gates](v11/README_V11.md). The public [daily monitor](https://siritang.github.io/FinWorld/daily.html) is a dated aggregate report, not a running data service.
