# Portfolio Analytics & Simulation Methodology (Milestone 7)

This document defines the exact quantitative rules implemented in `src/market_intelligence/portfolio/` and exposed via `/api/v1/portfolios/*` and `apps/web/src/app/portfolios/*`.

---

## 1. Hypothetical Scope & Price Basis

- **Hypothetical Simulation Only:** Portfolios represent historical backtested scenarios rather than live brokerage holdings or investment recommendations.
- **Total-Return Price Basis (`adj_close`):** Every valuation, return, drift, and contribution calculation uses split- and dividend-adjusted closing prices (`adj_close`). Unadjusted raw `close` is never used for total-return simulation.

## 2. Portfolio Weights & Long-Only Validation

- **Long-Only Constraint:** Each target weight $w_i$ must satisfy $0.0 \le w_i \le 1.0$ (no shorting or leverage).
- **Exact Sum Enforcement:** Target weights must satisfy $\left|\sum_i w_i - 1.0\right| \le 10^{-4}$ ($\pm 0.01\%$). Invalid sums are rejected explicitly by both backend APIs and the frontend builder without silent auto-normalization.
- **Uniqueness:** Duplicate tickers within one portfolio are rejected.

## 3. Buy-and-Hold Valuation & Initial Units

Let $V_0$ be initial hypothetical capital (`default: $10,000 USD`) and $P_{i,t}^{\text{adj}}$ be asset $i$'s Adjusted Close on aligned trading day $t \in \{0, \dots, T\}$:

1. **Initial Units ($t = 0$):**
   $$u_{i,0} = \frac{w_i^{\text{target}} \cdot V_0}{P_{i,0}^{\text{adj}}}$$
2. **Subsequent Valuation ($t \ge 1$):** Fixed units $u_{i,t} = u_{i,0}$ are held without rebalancing:
   $$M_{i,t} = u_{i,0} \cdot P_{i,t}^{\text{adj}}, \qquad V_t = \sum_i M_{i,t}$$
3. **Portfolio Daily Returns:**
   $$r_{p,t} = \frac{V_t}{V_{t-1}} - 1$$
4. **Market Weight Drift:**
   $$w_{i,t} = \frac{M_{i,t}}{V_t}, \qquad \Delta w_i = w_{i,T} - w_i^{\text{target}}$$

Buy-and-hold returns are **never** computed as a static weighted average $\sum_i w_i r_{i,t}$ on every day (which would implicitly describe continuous daily rebalancing).

## 4. Periodic Rebalancing Conventions

Supported strategies alongside default `buy_and_hold`:
- **`monthly`:** Rebalanced on the first aligned trading day of each new calendar month `(year, month)`.
- **`quarterly`:** Rebalanced on the first aligned trading day of each new calendar quarter `(year, quarter)`.
- **`annual`:** Rebalanced on the first aligned trading day of each new calendar year `(year)`.

**Rebalance Execution Rule:** On each rebalance day $d_t$, end-of-day mark-to-market value $V_t = \sum_i u_{i,t-1} P_{i,t}^{\text{adj}}$ is recorded first using the units actually held during $(d_{t-1}, d_t]$. Units are then reset at closing Adjusted Close to restore exact target weights:
$$u_{i,t} = \frac{w_i^{\text{target}} \cdot V_t}{P_{i,t}^{\text{adj}}}, \qquad \tau_t = \frac{1}{2 V_t} \sum_i \left| w_i^{\text{target}} V_t - u_{i,t-1} P_{i,t}^{\text{adj}} \right|$$

## 5. Trading Calendar Alignment & Missing Data

- Constituent Adjusted Close series are inner-aligned on common valid (`> 0`, finite) trading dates within `[start_date, end_date]`.
- Missing observations are **never** invented or forward-filled across assets. Union dates with incomplete constituent coverage are excluded and reported transparently (`excluded_dates_count`).
- At least 2 common aligned trading days are required; fewer sessions raise an explicit validation error.

## 6. Contribution Reconciliation

Daily dollar P&L for asset $i$ from $t-1 \to t$ equals $u_{i,t-1}(P_{i,t}^{\text{adj}} - P_{i,t-1}^{\text{adj}})$. Accumulating across all sessions:
$$\Delta M_i^{\text{contrib}} = \sum_{t=1}^{T} u_{i,t-1}\left(P_{i,t}^{\text{adj}} - P_{i,t-1}^{\text{adj}}\right), \qquad c_i^{\text{return}} = \frac{\Delta M_i^{\text{contrib}}}{V_0}$$

Because pre-rebalance value equals post-rebalance value at every trade date, contributions satisfy exact algebraic identities for **both** Buy-and-Hold and periodically rebalanced portfolios:
$$\sum_i \Delta M_i^{\text{contrib}} = V_T - V_0, \qquad \sum_i c_i^{\text{return}} = \frac{V_T}{V_0} - 1$$

## 7. Risk, Risk-Free Rate & Benchmark Methodology

- **Annualization:** Uses $252$ trading sessions per year (`TRADING_DAYS_PER_YEAR = 252`), reusing `market_intelligence.analytics` engines directly.
- **Risk-Free Rate:** Uses official **FRED `DGS3MO`** (3-month constant-maturity Treasury yield) aligned backward-only (`rf_date <= trading_date`). Missing yields are never replaced silently with zero (`risk_free_coverage_pct` reported explicitly).
- **Risk & Tail Metrics:** Computes Sharpe, Sortino, Calmar, Treynor, annualized volatility, downside/upside volatility, historical non-parametric `VaR` / `CVaR` (`90%`, `95%`, `99%`), drawdown series, and recovery episodes.
- **Benchmark (`SPY` default):** Re-scaled cleanly to identical `initial_capital` over identical aligned trading dates for side-by-side return, drawdown, CAPM beta, Jensen's alpha, tracking error, and information ratio. Note that `SPY` reflects large-cap US equities and is not universally appropriate for every hypothetical allocation.

## 8. Excluded Costs, Cash Flows & Limitations

- Excludes brokerage commissions, bid-ask spreads, market impact, margin interest, and capital-gains/dividend taxes.
- Excludes recurring cash deposits, withdrawals, or cash-paid dividend streams outside `adj_close` total-return reinvestment assumptions.
- Periodic rebalancing turnover ignores real-world trade frictions and fractional-share rounding rules.
