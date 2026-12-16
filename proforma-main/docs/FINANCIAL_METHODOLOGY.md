# Financial Methodology

All authoritative financial calculations are executed deterministically in Python (`src/` and `backend/app/services/monte_carlo.py`).

## 1. Standalone & Valuation
- **CAPM & WACC**: $K_e = R_f + \beta \cdot ERP$, $WACC = w_e K_e + w_d K_d (1 - t)$ using market equity and book debt.
- **FCFF DCF**: $FCFF = EBIT(1 - t) + D\&A - |CapEx| + \Delta WC_{cf}$, discounted with optional mid-year convention ($t - 0.5$). Both Gordon Growth ($g < WACC$) and Exit EV/EBITDA terminal values are computed.
- **Reverse DCF**: Bisection solver over annual revenue growth $g \in [-20\%, +80\%]$ matching target share price, plus synergy-adjusted EV ($\text{PV}(\text{Synergies}_{after\text{-}tax}) - \text{Integration Cost PV}$).

## 2. Merger Model & Purchase Accounting
- **Consideration**: Cash per share + Exchange ratio $\times$ Reference acquirer price.
- **Purchase Price Allocation (ASC 805 / IFRS 3)**: $\text{Goodwill} = \text{Equity Purchase Price} - (\text{Book Equity} - \text{Existing Goodwill} + \text{Intangible Step-up} + \text{PP\&E Step-up} - \text{DTL})$.
- **Pro Forma Net Income & EPS Bridge**: Incremental accretion/dilution walk deducting after-tax incremental debt interest, foregone cash interest, and step-up D&A, and adding after-tax realized synergies.

## 3. Private Equity LBO
- **Circularity**: Interest expense $\leftrightarrow$ tax shield $\leftrightarrow$ FCF $\leftrightarrow$ cash sweep is resolved via fixed-point iteration (`_TOL = 1e-9`, `_MAX_ITERS = 200`), surfacing convergence status explicitly.
- **Debt Schedule Invariant**: $\text{Opening} + \text{Draw} + \text{PIK Accrual} - \text{Mandatory Repay} - \text{Optional Repay} = \text{Closing}$ per tranche per year.
- **Returns**: Sponsor IRR and MOIC, plus value creation attribution (EBITDA growth, multiple expansion, net debt paydown).

## 4. Monte Carlo Risk
- Seeded `numpy.random.Generator` across Normal, Uniform, Triangular, Lognormal, and Beta-PERT distributions.
- Correlated sampling via rank-preserving Gaussian copula + Cholesky decomposition (eigenvalue-repaired if needed).
- Reports Mean, Std, P5/P25/Median/P75/P95, $P(>0)$, VaR 95%, and CVaR 95% (Expected Shortfall).
