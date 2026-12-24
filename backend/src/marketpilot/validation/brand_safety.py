"""Reusable deterministic Brand Safety prohibited-claim validator.

Note: This is a lightweight rule-based check reused across draft agents.
The full Brand Safety & Compliance Agent (nuance + policy review) is planned
for Phase 8.
"""

from collections.abc import Mapping, Sequence

from pydantic import BaseModel, ConfigDict


class BrandSafetyFinding(BaseModel):
    """A single deterministic prohibited-phrase match."""

    model_config = ConfigDict(frozen=True)

    source_id: str
    phrase: str
    rule: str = "prohibited_claim"

    @property
    def risk_flag(self) -> str:
        """Canonical risk flag string preserving existing Copywriting behavior."""
        return f"{self.rule}:{self.source_id}:{self.phrase}"


class BrandSafetyReport(BaseModel):
    """Aggregate result of deterministic prohibited-claim screening."""

    model_config = ConfigDict(frozen=True)

    passed: bool
    findings: tuple[BrandSafetyFinding, ...] = ()

    @property
    def risk_flags(self) -> tuple[str, ...]:
        return tuple(finding.risk_flag for finding in self.findings)


def check_prohibited_claims(
    texts_by_source: Mapping[str, str],
    prohibited_claims: Sequence[str],
) -> BrandSafetyReport:
    """Scan labeled text blocks for case-insensitive prohibited phrases.

    Duplicates in ``prohibited_claims`` (case-insensitive) are checked once per
    source block so findings stay deterministic and noise-free.
    """
    normalized_claims: list[str] = []
    seen: set[str] = set()
    for raw_claim in prohibited_claims:
        cleaned = raw_claim.strip().lower()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            normalized_claims.append(cleaned)

    findings: list[BrandSafetyFinding] = []
    for source_id, text in texts_by_source.items():
        haystack = text.lower()
        for claim in normalized_claims:
            if claim in haystack:
                findings.append(BrandSafetyFinding(source_id=source_id, phrase=claim))

    return BrandSafetyReport(passed=len(findings) == 0, findings=tuple(findings))
