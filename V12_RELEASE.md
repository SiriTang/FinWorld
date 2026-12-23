# FinWorld V1.2 Research Intelligence — 2026-12-23

Actual retrospective research on the private source snapshot through 2026-12-15. No new market data, LLM calls, simulated account returns, or independent forward results. Original V0.6 freeze preserved (9/9 hashes), warehouse SHA-256 unchanged. Mist theme and earlier features retained.

| Acceptance | Actual result |
|---|---|
| ETF raw OHLC | 52,204 records / 22 assets |
| Industry index price data | 71,236 records / 27 selected indices |
| Expanding annual folds | 5, 2022–2026 |
| Joint evaluation dates | 971 (world), 896 (industry) |
| Private software tests | 98/98 pass, 15 new |
| Public tests | 42 pass / 56 skipped (private data unavailable) |
| Local Agent benchmark | Initial 28/29; corrected real-time question guard and added four paraphrases; final 33/33 development cases |
| Freeze forward | 0 new independent days; returns unavailable |

## P0 comparative benchmark (MAE lower is better)
| Representation | Market 20d MAE | Volatility MAE | Industry Rank IC | Cross-asset correlation MAE | Regime macro F1 |
|---|---:|---:|---:|---:|---:|
| Raw Ridge | 0.0586 | 0.0870 | 0.0146 | 0.2643 | 0.2098 |
| Training mean | 0.0373 | 0.0554 | 0.0247 | 0.2214 | 0.1617 |
| PCA + probe | 0.0404 | 0.0523 | 0.0107 | 0.2308 | 0.2629 |
| JEPA-inspired | 0.0493 | 0.0797 | 0.0257 | 0.2234 | 0.2221 |
| Persistence | 0.0532 | 0.0599 | -0.0330 | 0.2828 | 0.2719 |

Fixed train-only future PCA target and small NumPy context encoder; 3 seeds, not canonical LeJEPA or replication of Market-1T. Mixed findings, no universal winner. 2026 was previously observed in earlier research, not a truly blind test. Complete outcome rows are used for common retrospective evaluation; future availability is not a trading rule. Unresolved point-in-time vendor revisions, static retrospective ETF universe, industry constituent drift, and raw corporate action effects.

## P1
Sector rank IC: momentum -0.0576, own Ridge 0.0141, lead-lag 0.0202, regime-shrink 0.0302 (95% block interval -0.0233 to 0.0823; Holm p≈0.7373). 100 independent random rank controls, not fabricated prices. No significant Alpha shown. 44 fixed-calendar evaluable blocks in the non-investable industry index proxy; all approaches have negative mean block change after a hypothetical 30bp one-way friction. This is not an executable backtest.

Historical nearest-neighbor evaluation, 53 queries each: latent market20 MAE 0.0447 vs raw feature 0.0466; neighbor empirical range coverage 49.1% vs 66.0%. No future forecast claim. Local interactive hypothetical weighting only in private edition.

Agent 33/33 after guard fix is a local deterministic development regression score, not external LLM generalization, investment banking or options evaluation. Zero actual LLM calls. See [paper provenance](v12/PAPER_REVIEW_V12.md) and [local setup](v12/README_V12.md). Public [research dashboard](https://siritang.github.io/FinWorld/intelligence.html) includes dated aggregate metrics only; private result data excluded.
