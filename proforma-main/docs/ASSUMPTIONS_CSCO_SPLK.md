# ASSUMPTIONS_CSCO_SPLK.md — deal #2 ledger (Cisco / Splunk)

**The generalization test.** This second deal runs through the *same engine* as
Synopsys/ANSYS — no engine code is deal-specific. Only the inputs below (and the
extraction + assembler + narrative modules) are new. Same rule as deal #1:
**disclosed facts** (SEC filings, provenance-stamped) are kept strictly separate
from **our assumptions** ("OURS"); nothing is investment advice.

Why this deal: an **all-cash, debt-financed** acquisition of an **unprofitable,
negative-book-equity** high-growth software target — a deliberately different
shape from deal #1 (cash-and-stock, profitable target). It stress-tests the same
engine on (a) a pure cash/debt structure, (b) a loss-making target, and (c)
negative target equity in the PPA. Two fairness advisors (Qatalyst + Morgan
Stanley) instead of one.

---

## 1. Disclosed deal facts (SEC provenance — NOT our assumptions)
From Splunk's DEFM14A (accession 0001140361-23-050211, filed 2023-10-30) and the
completion 8-K, all extracted by `src/edgar/extract_csco_splk.py`:

| Fact | Value | Source |
|---|---|---|
| Consideration | **$157.00 / share, all cash** | DEFM14A · "Merger Consideration" |
| Premium | **~31%** over $119.59 unaffected close (Sept 20 2023) | DEFM14A · "Reasons for the Merger" |
| Target shares outstanding | 168,536,732 | DEFM14A · "Record Date and Quorum" |
| Announce / close | 2023-09-21 / 2024-03-18 | 425 / Splunk completion 8-K |
| Advisors (to Splunk) | Qatalyst Partners **and** Morgan Stanley | DEFM14A · "Opinion of…" |
| Qatalyst DCF | implied **$100.95–$196.81**; discount 12.0–14.0%, perpetuity 3.0–5.0% | DEFM14A |
| Morgan Stanley DCF | implied **$100.00–$212.00**; discount 11.6–13.5%, growth 3.0–5.0% | DEFM14A |
| Management projections | Revenue $4,038M→$13,462M, UFCF $937M→$5,483M (FY24E–FY34E) | DEFM14A |

Aggregate equity value ≈ $157 × 168.5M ≈ **$26.5B** (~$28B enterprise incl. net
debt/cash-settled equity awards, as widely reported).

## 2. Pre-close base-year cut (critical — same discipline as deal #1)
A post-close period already consolidates the target, so both standalone models
use the **last pre-close fiscal year**:
- **Acquirer = Cisco FY2023 (ended 2023-07-29):** revenue $56.998B (FY23 actual;
  our engine reads the reported line), operating margin ~26%, ~4.11B diluted
  shares, ~$46B equity. **NOT** FY2024/FY2025 — those already include Splunk
  (goodwill jumps to ~$58.7B). Cisco FY2023 goodwill was ~$38–39B (pre-Splunk).
- **Target = Splunk FY2023 (ended 2023-01-31):** revenue $3,653.7M, operating
  margin −6.4% (net loss −$277.9M), **negative book equity −$110.5M**, goodwill
  $1,416.9M, ~162.4M diluted shares.

## 3. Our modeling assumptions (OURS)
### 3.1 Cisco (acquirer) standalone drivers
Mature networking/software leader. Revenue growth **4% → 3%** (low-single-digit,
GDP-plus; Cisco is ex-growth). Operating margin held ~**26%** (FY23 level). Tax
**16%** normalized. Capex ~1.5% of revenue; D&A ~3%. Dividend payout **~50%**
(Cisco pays a large dividend — but for the pro forma BS we model the *combined*
entity; acquirer standalone payout is set so its own equity roll is realistic).
Diluted shares held ~4.11B (4,105M, FY23 diluted; no standalone buyback
modeled). Note two Splunk share counts feed different calcs, by design: the
**disclosed record-date 168,536,732** shares gross up the cash consideration and
premium (that's who gets paid $157.00), while Splunk's **FY23 diluted ~162.4M**
feed the standalone DCF and the EPS-bridge target earnings (the valuation basis).

### 3.2 Splunk (target) standalone drivers — the judgment call
Splunk was unprofitable at close but rapidly approaching breakeven (operating
margin improved −42.9% → −6.4% in one year; it was a classic "Rule of 40"
software story mid-inflection). We model a **credible margin ramp to
profitability** — deliberately **more conservative than** management's disclosed
projections (which showed UFCF $937M in FY24E rising to $5,483M by FY34E, i.e.
the Street/advisors underwrote a much more profitable Splunk at maturity; we
stop at an ~18% operating margin, well below what their UFCF/revenue implies):
- Revenue growth **15% → 10%** tapering (FY23 grew ~37%; decelerating as it scales).
- Operating margin ramps **2% → 18%** over five years (from ~breakeven toward a
  mature-software margin; more conservative than the ~40% UFCF/revenue the
  management case implies at maturity).
- Tax **16%** once profitable; capex ~2%; D&A ~6% (heavy acquired-intangible
  amortization). **Dividend payout = 100%** post-close (same BS-balancing
  simplification as deal #1 §3.2 — holds target book equity flat).
- **Negative base equity (−$110.5M)** is carried as-is into the PPA — it is the
  reported figure. A target worth ~$26.5B with negative book equity simply means
  almost the entire purchase price becomes step-ups + goodwill (see §3.4).

### 3.3 Financing (structure disclosed; blended rate OURS)
Cisco funded the ~$28B all-cash deal with **$22.0B of new senior notes** (issued
Feb 2024 across multiple tranches — disclosed) plus **cash on hand**; a bridge
facility was arranged and terminated. We model **$22.0B new debt** at a blended
**5.0% (OURS** — 2024 IG coupons across 2–30yr tranches; exact per-tranche
coupons not needed for the blended interest line) plus the remainder from cash
on hand at a **4.0% foregone yield (OURS)**. Advisory + financing fees **$150M
(OURS)**.

### 3.4 Purchase price accounting (OURS, standard method)
Equity purchase price ≈ $26.5B. Write off Splunk's existing $1,417M goodwill;
**intangible step-up = $9.0B (OURS**, 10-yr life — Splunk's ~$3.7B revenue base
carries substantial developed-technology + customer-relationship intangibles);
DTL at **21%** statutory on the step-up. Goodwill is the plug. Because Splunk's
identifiable net assets are *negative* (−$110.5M equity, less $1,417M existing
goodwill written off), goodwill is large — most of the price is intangibles +
goodwill, exactly as expected for a high-growth software target bought at a 31%
premium to an already-rich multiple.

### 3.5 Synergies — BOTH cases OURS (proxy quantifies none)
Grounded in Splunk's ~$3.9B FY23 cost base: **Conservative $200M** (33/67/100%)
and **Base $400M** (50/75/100%) annual run-rate cost synergies. Breakeven-synergy
framing against these; no figure presented as management's.

### 3.6 Marginal tax = 16% (OURS) for pro forma adjustments; DTL 21% statutory.

## 4. Computed results (engine outputs — the headline)
All figures are produced by `src.flagship_csco_splk.build_flagship_bundle` from
§3's assumptions; none is hand-typed, and a rebuild reproduces them identically.

**Deal:** equity purchase price **$26.46B** ($157.00 all-cash × 168.5M shares);
premium **31.3%**; **goodwill $20.88B** on the $9.0B intangible step-up (DTL
$1.89B at 21%; ~$0.9B/yr incremental step-up amortization). All-cash ⇒ **no new
Cisco shares** and target holders own **0%** of the combined company. Splunk's
negative book equity means almost the entire price becomes intangibles +
goodwill.

**Accretion/(dilution), pro forma diluted EPS vs. Cisco standalone:**
| Case (annual synergy run-rate) | Y1 | Y2 | Y3 | Y4 | Y5 |
|---|---|---|---|---|---|
| Base (ours, $400M) | −12.3% | −9.8% | −7.3% | −5.3% | −3.3% |
| Conservative (ours, $200M) | −13.2% | −10.8% | −8.5% | −6.5% | −4.3% |

Heavily dilutive early — the honest, correct result of an all-cash buy of a
loss-making target (Splunk's losses + ~$22B of after-tax interest, no offsetting
new-share denominator effect) — narrowing every year as Splunk's margin ramps
and synergies phase in. This is the mirror image of a stock-for-a-profitable-
target deal. **Breakeven synergies (Year-1 A/D = 0): ~$2.10B/yr** — several times
either case, i.e. the deal does not pay for itself on cost synergies; the
rationale is strategic (security + observability + AI), not near-term EPS.

**Standalone Splunk DCF (ours):** WACC **10.3%**, implied **$67.51 (Gordon) /
$153.55 (exit)** — a wide spread, reported honestly, since a single-point DCF is
least informative for a barely-profitable, high-growth target; both sit below
the $157 offer, quantifying how much of the price is growth/strategic premium.

## 5. Fairness differential — OUR engine vs. the advisors' disclosed ranges
Fed each advisor's **disclosed** assumptions (discount-rate and perpetuity-growth
bands, and the disclosed management-case UFCF stream) our engine reproduces their
disclosed implied per-share ranges — **measured, never tuned:**
| Advisor · methodology | Disclosed | Our reproduction | Overlap |
|---|---|---|---|
| Qatalyst · DCF | $100.95–$196.81 | $159–$205 | 39% |
| Qatalyst · Selected Companies | $90.78–$204.55 | $103–$175 | 63% |
| Morgan Stanley · DCF | $100.00–$212.00 | $167–$215 | 40% |
| **Mean overlap (reproducible set)** | | | **47.3%** |

**Deviation investigated (not tuned):** the advisors' disclosed ranges are the
*union* across several downside projection scenarios, while we reproduce the
single tabulated management case — so our single-case range is narrower and sits
toward the upper end of each band. Three further market sub-analyses (Qatalyst
Selected Transactions, Morgan Stanley Public Trading Comparables and Precedent
Transactions) publish an implied range but not a single reproducible assumption
set, so they are reported as honest "not reproduced" rather than a manufactured
fit.
