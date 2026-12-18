"""Extensible data-provider architecture for M&A Intelligence OS.

Design rules:
* Every provider implements :class:`DataProvider` and stamps full provenance
  on returned facts and filings.
* ``SecEdgarProvider`` wraps the existing ``src.edgar`` offline/live modules.
* ``FixtureProvider`` reads committed offline SEC fixtures (clearly labelled).
* Non-US jurisdictions (e.g. ``IndiaProvider``) are explicit stubs raising
  ``NotImplementedError`` — never fabricate data for unsupported jurisdictions.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from src.edgar.client import EdgarClient
from src.edgar.filings import FilingRef, list_filings
from src.edgar.normalize import load_normalized_facts
from src.schema import CompanyMeta, NormalizedFacts

__all__ = [
    "CompanyRef",
    "DataProvider",
    "FixtureProvider",
    "GenericProvider",
    "IndiaProvider",
    "ProviderInfo",
    "SecEdgarProvider",
    "get_provider",
    "list_providers",
]


@dataclass(frozen=True)
class CompanyRef:
    """Reference identifying a company for provider lookup."""

    ticker: str
    cik: str | None = None
    country: str = "US"
    exchange: str = ""


@dataclass(frozen=True)
class ProviderInfo:
    """Metadata describing a registered data provider."""

    id: str
    name: str
    jurisdictions: tuple[str, ...]
    available: bool
    offline_capable: bool
    notes: str


@runtime_checkable
class DataProvider(Protocol):
    """Protocol implemented by all financial data-source adapters."""

    provider_id: str

    def available(self) -> bool: ...

    def company_profile(self, ref: CompanyRef) -> CompanyMeta: ...

    def financial_statements(self, ref: CompanyRef) -> NormalizedFacts: ...

    def filings(
        self, ref: CompanyRef, forms: tuple[str, ...] = ("10-K", "10-Q", "8-K", "DEFM14A")
    ) -> list[FilingRef]: ...


class SecEdgarProvider:
    """US SEC EDGAR provider backed by ``src.edgar`` (offline-first)."""

    provider_id = "sec_edgar"

    def __init__(self, offline: bool = True, facts_dir: str | None = None) -> None:
        self.offline = offline
        self.facts_dir = facts_dir

    def available(self) -> bool:
        return True

    def company_profile(self, ref: CompanyRef) -> CompanyMeta:
        facts = self.financial_statements(ref)
        return facts.company

    def financial_statements(self, ref: CompanyRef) -> NormalizedFacts:
        ticker = ref.ticker.upper()
        facts_dir = self.facts_dir
        if not self.offline and facts_dir is None:
            # Live mode: warm the cache-first EDGAR client for this ticker so the
            # offline normalizer has real XBRL on disk. In offline mode a missing
            # cache is a loud error (never a silent network call).
            EdgarClient(offline=False).get_company_facts(ticker)
        if facts_dir is not None:
            return load_normalized_facts(ticker, facts_dir=facts_dir)
        return load_normalized_facts(ticker)

    def filings(
        self, ref: CompanyRef, forms: tuple[str, ...] = ("10-K", "10-Q", "8-K", "DEFM14A")
    ) -> list[FilingRef]:
        # list_filings resolves by TICKER (via the CIK index), not by CIK string.
        return list_filings(
            ref.ticker.upper(),
            forms=forms,
            client=EdgarClient(offline=self.offline),
        )


class FixtureProvider(SecEdgarProvider):
    """Explicit offline committed-fixture provider (always offline)."""

    provider_id = "fixture"

    def __init__(self, facts_dir: str | None = None) -> None:
        super().__init__(offline=True, facts_dir=facts_dir)


class IndiaProvider:
    """Stub adapter for Indian filings (MCA / SEBI / BSE / NSE).

    Intentionally raises ``NotImplementedError`` rather than returning
    fabricated or incomplete US-mapped figures for Indian issuers.
    """

    provider_id = "india_mca_sebi"

    def available(self) -> bool:
        return False

    def company_profile(self, ref: CompanyRef) -> CompanyMeta:
        raise NotImplementedError(
            f"IndiaProvider is a stub adapter and is not yet connected to MCA/SEBI/BSE/NSE for {ref.ticker}."
        )

    def financial_statements(self, ref: CompanyRef) -> NormalizedFacts:
        raise NotImplementedError(
            f"IndiaProvider financial statement extraction is not implemented for {ref.ticker}."
        )

    def filings(
        self, ref: CompanyRef, forms: tuple[str, ...] = ("Annual Report", "Results")
    ) -> list[FilingRef]:
        raise NotImplementedError(
            f"IndiaProvider filing retrieval is not implemented for {ref.ticker}."
        )


class GenericProvider:
    """Stub adapter for non-US / custom jurisdictions."""

    provider_id = "generic"

    def available(self) -> bool:
        return False

    def company_profile(self, ref: CompanyRef) -> CompanyMeta:
        raise NotImplementedError(
            f"No live data adapter is configured for country={ref.country!r} ({ref.ticker})."
        )

    def financial_statements(self, ref: CompanyRef) -> NormalizedFacts:
        raise NotImplementedError(
            f"No financial statement adapter is configured for country={ref.country!r} ({ref.ticker})."
        )

    def filings(self, ref: CompanyRef, forms: tuple[str, ...] = ()) -> list[FilingRef]:
        raise NotImplementedError(
            f"No filing adapter is configured for country={ref.country!r} ({ref.ticker})."
        )


def list_providers() -> list[ProviderInfo]:
    """Return all registered data providers and their availability."""
    return [
        ProviderInfo(
            id="sec_edgar",
            name="SEC EDGAR (US XBRL & Filings)",
            jurisdictions=("US",),
            available=True,
            offline_capable=True,
            notes="Uses committed offline fixtures when PROFORMA_OFFLINE=1; live EDGAR under fair-access policy otherwise.",
        ),
        ProviderInfo(
            id="fixture",
            name="Committed Benchmark Fixtures",
            jurisdictions=("US",),
            available=True,
            offline_capable=True,
            notes="Committed offline SEC fixtures (SNPS, ANSS, CSCO, SPLK). Clearly labelled demonstration/benchmark data.",
        ),
        ProviderInfo(
            id="india_mca_sebi",
            name="India MCA / SEBI / NSE / BSE (Stub)",
            jurisdictions=("IN",),
            available=False,
            offline_capable=False,
            notes="Extension point for Indian filings; raises NotImplementedError until credentials/feed are connected.",
        ),
        ProviderInfo(
            id="generic",
            name="Generic International Provider (Stub)",
            jurisdictions=("*",),
            available=False,
            offline_capable=False,
            notes="Extension point for non-US jurisdictions.",
        ),
    ]


def get_provider(provider_id: str = "sec_edgar", offline: bool = True) -> DataProvider:
    """Resolve a provider adapter by id."""
    pid = provider_id.lower().strip()
    if pid in ("sec_edgar", "edgar"):
        return SecEdgarProvider(offline=offline)
    if pid in ("fixture", "fixtures"):
        return FixtureProvider()
    if pid in ("india", "india_mca_sebi", "in"):
        return IndiaProvider()
    if pid == "generic":
        return GenericProvider()
    raise ValueError(f"Unknown data provider {provider_id!r}")
