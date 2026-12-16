# proforma

[![CI](https://github.com/billdmar/proforma/actions/workflows/ci.yml/badge.svg)](https://github.com/billdmar/proforma/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](pyproject.toml)

📄 [Read the memo (PDF)](releases/SNPS_ANSS_deal_memo.pdf) ·
📊 [Download the model (Excel)](releases/SNPS_ANSS_merger_model.xlsx) ·
🧾 [Assumptions ledger](docs/ASSUMPTIONS.md)

**A full merger model built on a real announced deal — Synopsys's ~$34B
acquisition of ANSYS — reconstructed from the actual SEC filings into a
live-formula Excel model and an M&A committee memo, then differentially verified
against the deal's own disclosed fairness opinion.** Every number is computed by
a Python engine; the workbook expresses it as live formulas; the memo renders
it; and a verification suite proves the three agree to the cent.

> _Educational reconstruction from public SEC filings. Not investment advice.
> Synergy figures are labeled assumptions, not forecasts. No verdict is passed
> on whether the transaction should occur; no endorsement by the SEC, the named
> companies, or their financial advisors is implied._

---

## Headline — Synopsys (SNPS) / ANSYS (ANSS)

| | |
|---|---|
| **Consideration** | **$197.00 cash + 0.3450 SNPS share** per ANSYS share |
| **Implied value / premium** | **$390.19 / share** · **28.7% premium** (Dec-21-2023 unaffected) |
| **Equity purchase price** | **~$34.1B** (30.1M new SNPS shares; target holders own ~16%) |
| **Financing** | $10.0B senior notes + $4.3B term loan + ~$3.0B cash (disclosed structure) |
| **Goodwill (our PPA)** | **$25.4B** on an $8.0B intangible step-up _(vs. ~$26.9B actually recorded)_ |
| **Accretion/(dilution), base case** | **−38.5% / −31.4% / −25.6%** (Yr 1–3) — GAAP-dilutive, cash-EPS far less so |
| **Breakeven synergies (Yr-1 A/D = 0)** | **~$1.25B/yr** — well above our $150M–$300M cases |
| **Standalone ANSYS DCF (ours)** | **~$140 (Gordon) / ~$264 (exit)** vs. the $390 offer → premium is for control/strategy |
| **Fairness reproduction (mean overlap)** | **67.3%** vs. Qatalyst's disclosed ranges (DCF 46% · comps 79% · precedents 77%) |

_Every figure above is engine-computed and machine-verified (below); synergy
cases and the standalone DCF are **our** labeled assumptions (see
[ASSUMPTIONS.md](docs/ASSUMPTIONS.md)), the consideration/premium/financing are
disclosed facts with SEC provenance._

<p align="center">
  <img src="docs/img/accretion_by_year.png" width="47%" alt="Accretion/dilution by year">
  <img src="docs/img/target_football.png" width="47%" alt="Target valuation football field">
</p>
<sub>Left: pro forma EPS accretion/(dilution) by year, both synergy cases. Right:
standalone ANSYS valuation (our DCF / reproduced comps / precedents) vs. the
offered $390.19.</sub>

## Deliverables
- **`releases/SNPS_ANSS_merger_model.xlsx`** — 13-tab live-formula merger model:
  Cover · Assumptions (blue inputs) · Acquirer · Target · Deal & S&U · PPA ·
  Pro Forma IS · Pro Forma BS · Accretion-Dilution · Contribution ·
  Sensitivities · Precedents · Fairness Comparison.
- **`releases/SNPS_ANSS_deal_memo.pdf`** — a 9-section M&A committee memo: deal
  overview, strategic rationale, target valuation, structure & financing,
  purchase price accounting, accretion/dilution, synergies, risks, and the
  fairness-opinion comparison appendix.
- **`src/`** — the Python engine (EDGAR extraction → dual standalone models →
  deal engine → combination engine → workbook + memo + verification).

## The engine generalizes — a second deal, unchanged
To show the platform isn't hand-tuned to one transaction, the **same engine**
also reconstructs **Cisco's acquisition of Splunk** (announced Sept 2023, closed
Mar 2024 — ~$26.5B equity purchase price / ~$28B enterprise value) — a
deliberately different shape: pure cash/debt (no stock leg), an *unprofitable,
negative-book-equity* target, and **two** fairness advisors (Qatalyst Partners
**and** Morgan Stanley). No engine code changed; only the deal-specific inputs
(fixtures, proxy extraction, assumptions, narrative) are new — the reuse *is* the
proof.

- Deliverables: **`releases/CSCO_SPLK_merger_model.xlsx`** and
  **`releases/CSCO_SPLK_deal_memo.pdf`** (see `docs/ASSUMPTIONS_CSCO_SPLK.md`).
- Result — the mirror image of deal #1: **$157/share all-cash, 31% premium,
  goodwill $20.9B**, and **accretion/(dilution) of −12.3% / −9.8% / −7.3%**
  (Yr 1–3) that narrows as Splunk's margin ramps — heavily dilutive early because
  an all-cash buy of a loss-making target adds ~$22B of after-tax interest with
  no offsetting share effect. **Breakeven synergies ~$2.1B** confirm it's a
  growth/strategic bet, not an EPS deal. Feeding each advisor's *own* disclosed
  UFCF stream and discount/growth bands through our engine reproduces their
  disclosed DCF ranges (Qatalyst 39% / Morgan Stanley 40% overlap) plus
  Qatalyst's Selected-Companies analysis (63%).
- Honest scope note: the deal, PPA, combination, workbook, memo, verifier, DCF
  and comps engines are reused verbatim; the **fairness harness** dispatches on
  deal-#1 disclosure conventions, so deal #2's advisors are reproduced through
  the same underlying valuation primitives with deal-specific dispatch, and
  **3 of the 6 disclosed market sub-analyses** (whose taxonomy our harness
  doesn't yet parse) are reported as honest "not reproduced" rather than a
  manufactured fit — a real generalization boundary, documented not papered over.

## Verification — how every number is checked
Every number is engine-computed and machine-checked in CI (committed SEC
fixtures only; live EDGAR is never called in CI):
- **Dual-company XBRL tie-out** — **1,728** historical statement lines (SNPS 907
  / ANSS 821) reconcile to SEC-reported facts **to the dollar** (tol = $0.00).
- **Excel ↔ Python differential** — the workbook is recalculated (via the
  `formulas` library) and **61 computed formula cells match the engine to the
  cent**, including the sensitivity and fairness tabs.
- **Deal invariants** — sources = uses; goodwill ties the purchase-price walk;
  the pro forma balance sheet balances every period; the EPS bridge and
  accretion/dilution recompute independently; contribution ties to ownership;
  synergy phase-in sums.
- **Fairness differential** — Qatalyst's **disclosed** assumptions, run through
  our engine, reproduce their disclosed implied per-share ranges (mean overlap
  67.3%); deviations are explained in writing, never tuned away.
- **Report-number lint** — every figure in every memo exhibit table traces to an
  engine value; a fabricated table number fails the build.
- **Sensitivity sanity** — premium ↑ ⇒ more dilutive, synergies ↑ ⇒ more
  accretive (monotone), breakeven consistent with the grids.
- **Determinism** — a full rebuild from cached data reproduces identical numbers
  and a byte-identical workbook.
- **≥90% coverage, gated in CI** — **97.3%** line coverage across **300 tests**,
  green on committed fixtures.

## Architecture
```
SEC EDGAR (XBRL CompanyFacts + DEFM14A/S-4/8-K text)
  └─ src/edgar      NormalizedFacts (both companies) + DealTerms + FairnessDisclosure (provenance-stamped)
       │
  src/standalone    driver-based 3-statement models (revolver plug, fixed-point interest, balances by construction)
       │
  src/deal          consideration · sources & uses · purchase price accounting → goodwill
       │
  src/combine       pro forma IS/BS · EPS bridge · accretion/dilution · contribution
       ├─ src/valuation, src/comps   standalone ANSYS DCF + reproduced comps
       ├─ src/scenarios              premium×synergies / mix grids + breakeven
       ├─ src/fairness               reproduce Qatalyst's disclosed ranges → overlap
       │
  src/primary  →   one MergerModelBundle (single source of truth)
       ├─ src/workbook   live-formula .xlsx
       ├─ src/report     WeasyPrint memo PDF + matplotlib charts
       └─ src/verify     tie-out · Excel↔Python differential · invariants · report-lint · determinism
```

## Quickstart
```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"

# run the full verification suite (offline, committed fixtures)
PROFORMA_OFFLINE=1 .venv/bin/python -m pytest -m "not live" --cov=src

# rebuild the workbook + memo deterministically into out/ and releases/
PROFORMA_OFFLINE=1 .venv/bin/python scripts/build_deliverables.py
```
macOS needs the WeasyPrint native libs (`brew install pango cairo gdk-pixbuf
libffi`); see [docs/ENV.md](docs/ENV.md). Architecture in
[docs/DESIGN.md](docs/DESIGN.md); every assumption is argued in
[docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md).

## Data & disclaimer
All data is from SEC EDGAR under its fair-access policy; committed fixtures are
public-domain filings. This is an educational reconstruction — not investment
advice, and not affiliated with or endorsed by Synopsys, ANSYS, their advisors,
or the SEC.

## License
MIT — see [LICENSE](LICENSE).
