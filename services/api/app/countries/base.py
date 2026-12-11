"""CountryAdapter contract. Only the US adapter is functional; others declare themselves unsupported."""
from dataclasses import dataclass, field
from datetime import date
from typing import Protocol


@dataclass(frozen=True)
class RoadmapStep:
    key: str
    title: str
    status: str  # done | current | upcoming | blocked | not_applicable
    group: str  # steps sharing a group may proceed in parallel
    source_url: str | None = None
    note: str | None = None


@dataclass(frozen=True)
class PendingAction:
    key: str
    title: str
    severity: str  # info | warning | urgent
    applicant_id: str | None = None
    detail: str | None = None


@dataclass
class CaseFacts:
    category: str
    stage: str
    priority_date: date | None
    approval_date: date | None
    dq_date: date | None
    consular_post: str | None
    chargeability_country: str | None
    applicants: list[dict] = field(default_factory=list)
    done_keys: set[str] = field(default_factory=set)
    today: date | None = None


class CountryAdapter(Protocol):
    code: str
    name: str
    supported: bool

    def categories(self) -> list[dict]: ...
    def roadmap(self, facts: CaseFacts) -> list[RoadmapStep]: ...
    def pending_actions(self, facts: CaseFacts) -> list[PendingAction]: ...


class UnsupportedAdapter:
    supported = False

    def __init__(self, code: str, name: str, authority: str):
        self.code, self.name, self.authority = code, name, authority

    def categories(self) -> list[dict]:
        return []

    def roadmap(self, facts: CaseFacts) -> list[RoadmapStep]:
        raise NotImplementedError(f"{self.name} rules are not implemented (future market)")

    def pending_actions(self, facts: CaseFacts) -> list[PendingAction]:
        raise NotImplementedError(f"{self.name} rules are not implemented (future market)")
