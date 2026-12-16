# FinWorld Terminal · Research Engine V0.7

This is a public research demonstration, not a live investment or trading tool.

## What's new
- Action-conditioned 20-session historical analog model, with a separate JEPA-embedding neighbor model. 84 rolling nonoverlapping evaluation dates. Neither method consistently beat the unconditional baseline.
- Historical crisis replay and hypothetical gold/rate/correlation shocks.
- Cost-aware offline tabular fitted-Q iteration compared against fixed risk budgets. RL did not outperform simpler controls in the historical account tests.
- 53 historical portfolio configurations with integer lots and core-satellite allocations; 5,926 simulated fills.
- Proxy factor regression, HAC confidence intervals and block bootstrap. No statistically demonstrated stable alpha.
- Rule-based research report; public build hides specific stock positions and executions.
- V0.6 prospective research unchanged; no new forward sessions and no independent return yet.

The interactive site is in `docs/index.html` and requires no backend. V0.7 source in `v07/`. For full reproduction, users must supply their own licensed historical data and the V0.6 baseline artifacts described in `v07/README.md`. Raw vendor files, model weights, position histories and historical path arrays are not distributed in this public bundle. All historical dates have been repeatedly researched and universe selection remains retrospective. Risk scenarios are hypothetical, not investment guidance. No live LLM, live brokerage, or market impact model. Review vendor data rights before public distribution of aggregate outputs.
