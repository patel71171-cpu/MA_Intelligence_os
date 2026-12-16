"""Data-provider adapters for SEC EDGAR and extensible non-US sources."""

from src.providers.base import (
    CompanyRef,
    DataProvider,
    FixtureProvider,
    GenericProvider,
    IndiaProvider,
    ProviderInfo,
    SecEdgarProvider,
    get_provider,
    list_providers,
)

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
