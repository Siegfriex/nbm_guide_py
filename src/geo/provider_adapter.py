"""Provider boundary for place/event resolution.

This module defines the INTERFACE a future provider-enabled run will
implement (Google Places, Geocoding, a culture-event API, ...). In
``LOCAL_ONLY`` pilot mode, ``DryRunProviderAdapter`` is the only
implementation available, and it never performs a network call — every
"resolution" is a stub that records the query and marks it
``NOT_QUERIED`` / ``DRY_RUN_LOCAL_ONLY``.

No coordinates, provider entity IDs, canonical names, or match scores are
ever fabricated by this module. A real adapter (e.g.
``GooglePlacesAdapter``) is out of scope for this pilot and must not be
added here without an explicit provider-enabled task.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class ProviderRoute(str, Enum):
    PLACE_PROVIDER = "PLACE_PROVIDER"
    CULTURE_EVENT_PROVIDER = "CULTURE_EVENT_PROVIDER"


class ResolutionStatus(str, Enum):
    NOT_QUERIED = "NOT_QUERIED"


class ResolutionMode(str, Enum):
    DRY_RUN_LOCAL_ONLY = "DRY_RUN_LOCAL_ONLY"


@dataclass(frozen=True)
class ProviderResolution:
    queryId: str
    resolutionStatus: str
    resolutionMode: str
    # Deliberately no lat/lng/providerEntityId/officialUrl/canonicalName
    # fields exist on this dataclass: a provider-enabled run adds a
    # different, explicit result type rather than populating these with
    # placeholder values.


class ProviderAdapterProtocol:
    """Interface a real adapter must implement. Not instantiated in this pilot."""

    def resolve(self, query_text: str, *, region_hint: str | None, category_hint: str | None):
        raise NotImplementedError


class DryRunProviderAdapter:
    """The only adapter permitted when ENABLE_PROVIDER_CALLS is False.

    ``resolve`` never opens a socket. It exists so the query-queue/
    resolution wiring can be exercised end-to-end today and swapped for a
    real adapter later without changing caller code.
    """

    def __init__(self) -> None:
        self.calls_made = 0  # must remain 0 for the lifetime of a LOCAL_ONLY run

    def resolve(self, query_id: str, query_text: str, *, region_hint: str | None = None, category_hint: str | None = None) -> ProviderResolution:
        return ProviderResolution(
            queryId=query_id,
            resolutionStatus=ResolutionStatus.NOT_QUERIED.value,
            resolutionMode=ResolutionMode.DRY_RUN_LOCAL_ONLY.value,
        )
