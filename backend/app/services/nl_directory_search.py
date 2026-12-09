"""Restricted natural-language directory search.

The query text is matched against a small allowlist of intents with regular
expressions and turned into the same structured filters the directory list uses.
Nothing here builds SQL from user text or executes generated code: unknown
questions are rejected with the list of supported examples.
"""

import re
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AccessGroup, Department

SUPPORTED_EXAMPLES = [
    "Find inactive Finance users",
    "Show users inactive for 30 days",
    "Show users belonging to group CloudVault - Administrator",
    "Find users with privileged group membership",
    "Show locked accounts",
    "Show disabled accounts in Engineering",
]

DEFAULT_INACTIVE_DAYS = 90


class UnsupportedQuery(Exception):
    pass


@dataclass
class ParsedQuery:
    intents: list[str] = field(default_factory=list)
    filters: dict = field(default_factory=dict)
    explanation: list[str] = field(default_factory=list)


def _longest_name_match(text: str, names: dict[str, int]) -> tuple[str, int] | None:
    hits = [(n, i) for n, i in names.items() if n.lower() in text]
    return max(hits, key=lambda h: len(h[0])) if hits else None


def parse(db: Session, query: str) -> ParsedQuery:
    text = " ".join(query.lower().split())
    result = ParsedQuery()

    group_names = {g.name: g.id for g in db.scalars(select(AccessGroup)).all()}
    group = _longest_name_match(text, group_names)
    if group and re.search(r"\b(member|members|belong|belonging|in group|group)\b", text):
        result.intents.append("group_members")
        result.filters["group_id"] = group[1]
        result.explanation.append(f"member of group '{group[0]}'")
        text = text.replace(group[0].lower(), " ")

    if re.search(r"\blocked\b|\blockout\b|\blocked out\b", text):
        result.intents.append("locked_accounts")
        result.filters["locked"] = True
        result.explanation.append("account is locked")

    if re.search(r"\bdisabled\b", text):
        result.intents.append("disabled_accounts")
        result.filters["enabled"] = False
        result.explanation.append("account is disabled")

    if re.search(r"\bprivileged\b|\badmin(istrator)? (group|access)\b", text):
        result.intents.append("privileged_members")
        result.filters["privileged"] = True
        result.explanation.append("has privileged group membership")

    if re.search(r"\binactive\b|\bdormant\b|\bstale\b|\bnot logged (on|in)\b", text):
        days_match = re.search(r"\b(\d+)\s*days?\b", text)
        days = int(days_match.group(1)) if days_match else DEFAULT_INACTIVE_DAYS
        if not 1 <= days <= 3650:
            raise UnsupportedQuery("Inactivity window must be between 1 and 3650 days.")
        result.intents.append("inactive_accounts")
        result.filters["inactive_days"] = days
        result.explanation.append(f"no logon in the last {days} days")

    if not result.intents:
        raise UnsupportedQuery("This question is not supported by the directory search.")

    dept_names = {d.name: d.id for d in db.scalars(select(Department)).all()}
    dept = _longest_name_match(text, dept_names)
    if dept:
        result.filters["department_id"] = dept[1]
        result.explanation.append(f"in department '{dept[0]}'")
    return result
