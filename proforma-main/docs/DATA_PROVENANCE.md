# Data Provenance

Every financial value stored or displayed in M&A Intelligence OS is classified into one of five provenance categories (`ValueKind`):

1. **`reported_fact`**: Extracted unchanged from SEC EDGAR XBRL CompanyFacts or filings with `accession`, `form`, `filed` date, `xbrl_tag`, `source_url`, and `validation_status`.
2. **`derived_metric`**: Computed deterministically from reported facts (`src/research/ratios.py`), storing the exact `formula` and `inputs`.
3. **`assumption`**: Analyst-supplied input, versioned in `deal_assumptions` so edits never overwrite history.
4. **`model_output`**: Computed by deterministic Python engines (`src/valuation`, `src/deal`, `src/combine`, `src/lbo`, `backend/app/services/monte_carlo.py`, `src/ranking`), tagged with `model_version` and invariant pass/fail status.
5. **`ai_commentary`**: Generated prose from `backend/app/services/ai_assistant.py`. Strictly read-only, cites retrieved source IDs, and never originates or modifies financial numbers.

## Non-US Jurisdiction Policy
`IndiaProvider` (`india_mca_sebi`) and `GenericProvider` (`generic`) raise `NotImplementedError` (HTTP 501) rather than fabricating or mis-mapping US GAAP data.
