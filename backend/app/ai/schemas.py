"""Pydantic contracts for AI output. Anything a provider returns must pass these."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

TICKET_CATEGORIES = (
    "Account Creation",
    "Password Reset",
    "Account Unlock",
    "Group Modification",
    "Access Removal",
    "Application Access",
    "Provisioning Failure",
    "Access Modification",
    "Other IAM Incident",
)
PRIORITIES = ("low", "medium", "high", "critical")
ESCALATION_TEAMS = (
    "None",
    "IAM Operations",
    "Directory Services",
    "Application Support",
    "Identity Governance",
    "Security Operations",
)

Category = Literal[
    "Account Creation", "Password Reset", "Account Unlock", "Group Modification",
    "Access Removal", "Application Access", "Provisioning Failure", "Access Modification",
    "Other IAM Incident",
]
Priority = Literal["low", "medium", "high", "critical"]
Team = Literal[
    "None", "IAM Operations", "Directory Services", "Application Support",
    "Identity Governance", "Security Operations",
]


class ExtractedIdentifiers(BaseModel):
    model_config = ConfigDict(extra="forbid")

    employee_numbers: list[str] = Field(default_factory=list, max_length=20)
    usernames: list[str] = Field(default_factory=list, max_length=20)
    emails: list[str] = Field(default_factory=list, max_length=20)


class SOPReference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chunk_id: int
    document_id: int
    title: str = Field(max_length=200)


class TicketAnalysis(BaseModel):
    """Structured ticket analysis. A recommendation only; it never authorises anything."""

    model_config = ConfigDict(extra="forbid")

    category: Category
    affected_application: str | None = Field(default=None, max_length=150)
    extracted_identifiers: ExtractedIdentifiers = Field(default_factory=ExtractedIdentifiers)
    missing_information: list[str] = Field(default_factory=list, max_length=10)
    recommended_priority: Priority
    troubleshooting_steps: list[str] = Field(default_factory=list, max_length=12)
    sop_references: list[SOPReference] = Field(default_factory=list, max_length=5)
    escalation_team: Team
    suggested_resolution_note: str = Field(max_length=2000)
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str = Field(default="", max_length=1000)

    @field_validator("missing_information", "troubleshooting_steps")
    @classmethod
    def _short_items(cls, items: list[str]) -> list[str]:
        cleaned = [i.strip()[:300] for i in items if i and i.strip()]
        return cleaned



INSUFFICIENT_EVIDENCE_MESSAGE = (
    "The knowledge base does not contain enough evidence to answer this question. "
    "Please check with the IAM team or rephrase the question."
)


class KnowledgeAnswer(BaseModel):
    """A grounded answer. `cited_sources` are 1-based indexes into the retrieved sources
    the service supplied; the service rejects any index it did not supply."""

    model_config = ConfigDict(extra="forbid")

    answer: str = Field(max_length=4000)
    cited_sources: list[int] = Field(default_factory=list, max_length=10)
    insufficient_evidence: bool = False


class RiskSummary(BaseModel):
    """A plain-language explanation of rule findings. It cannot carry a score: the score is
    computed by the deterministic rules and returned separately by the service."""

    model_config = ConfigDict(extra="forbid")

    summary: str = Field(max_length=2000)
    cited_rules: list[str] = Field(default_factory=list, max_length=12)
