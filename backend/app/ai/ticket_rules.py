"""Deterministic ticket analysis used by the mock provider.

Keyword rules, regex extraction and fixed templates: the same input always produces
the same output, which keeps tests and offline demos reliable.
"""

import re

from app.ai.schemas import TicketAnalysis

EMPLOYEE_NUMBER_RE = re.compile(r"\bSYN-\d{3,6}\b", re.IGNORECASE)
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
USERNAME_RE = re.compile(r"\bsyn_[a-z0-9_]+\b", re.IGNORECASE)

# (category, keyword patterns) — checked in order; the first with most hits wins.
CATEGORY_RULES: list[tuple[str, list[str]]] = [
    ("Provisioning Failure", [r"provision\w*", r"\bfail\w*", r"\berror\b", r"\bsync\w*"]),
    ("Account Unlock", [r"\blocked\b", r"\block(ed)? out\b", r"\bunlock\w*", r"\blockout\b"]),
    ("Password Reset", [r"\bpassword\b", r"\breset\b", r"\bforgot\w*", r"\bexpired\b"]),
    ("Account Creation", [r"\bnew (hire|starter|joiner|employee)\b", r"\bcreate (an? )?account\b",
                          r"\bonboard\w*"]),
    ("Access Removal", [r"\bremove\b.*\baccess\b", r"\brevoke\w*", r"\bleaver\b",
                        r"\boffboard\w*"]),
    ("Group Modification", [r"\badd\b.*\bgroup\b", r"\bgroup membership\b",
                            r"\bremove\b.*\bgroup\b", r"\bdistribution list\b"]),
    ("Access Modification", [r"\bchange\b.*\baccess\b", r"\bmodify\b", r"\bupgrade\b.*\brole\b",
                             r"\bmover\b"]),
    ("Application Access", [r"\bneed\w* access\b", r"\brequest\w* access\b", r"\baccess to\b",
                            r"\bcannot access\b", r"\bcan't access\b"]),
]

REQUIRED_INFO: dict[str, list[tuple[str, str]]] = {
    "Account Creation": [("employee", "Employee number of the new identity"),
                         ("manager", "Hiring manager"), ("start date", "Start date")],
    "Password Reset": [("identity", "Employee number or username"),
                       ("verified", "Confirmation that identity verification was completed")],
    "Account Unlock": [("identity", "Employee number or username"),
                       ("verified", "Confirmation that identity verification was completed")],
    "Group Modification": [("identity", "Employee number or username"),
                           ("group", "Exact group name"), ("justification", "Business justification")],
    "Access Removal": [("identity", "Employee number or username"),
                       ("application", "Application or group to remove")],
    "Application Access": [("identity", "Employee number or username"),
                           ("application", "Target application"),
                           ("justification", "Business justification"),
                           ("manager", "Manager approval reference")],
    "Provisioning Failure": [("identity", "Employee number or username"),
                             ("application", "Target application"),
                             ("error", "Exact error message or code")],
    "Access Modification": [("identity", "Employee number or username"),
                            ("application", "Application"),
                            ("justification", "Business justification")],
    "Other IAM Incident": [("identity", "Employee number or username"),
                           ("detail", "Clear description of the problem and its impact")],
}

STEPS: dict[str, list[str]] = {
    "Account Creation": [
        "Confirm the identity exists in Identity Management with the correct department and manager.",
        "Check that a Joiner workflow has been started; do not create accounts manually outside it.",
        "Verify birthright access matches the department role mapping.",
    ],
    "Password Reset": [
        "Verify the caller's identity using the approved verification procedure.",
        "Check the directory account is enabled (a disabled account must not be reset).",
        "Perform the simulated reset; the user must change the password at next logon.",
    ],
    "Account Unlock": [
        "Verify the caller's identity using the approved verification procedure.",
        "Check whether the account is locked or disabled — these are different states.",
        "Review recent failed sign-ins for signs of a password-guessing attempt before unlocking.",
        "Unlock the account and ask the user to update cached credentials on other devices.",
    ],
    "Group Modification": [
        "Confirm the exact group and whether it is privileged.",
        "For privileged groups, require an approved access request before any change.",
        "Make the change in Directory Management with a reason so it is audited.",
    ],
    "Access Removal": [
        "Confirm the identity and the exact access to remove.",
        "Check whether the removal is part of a Leaver or Mover workflow.",
        "Remove the membership and record the reason; confirm with the requester.",
    ],
    "Application Access": [
        "Confirm the target application and the specific group or role required.",
        "Check for an existing access request and its approval status.",
        "If none exists, ask the requester to raise an access request with business justification.",
    ],
    "Provisioning Failure": [
        "Collect the exact error message and the failing workflow step.",
        "Check the identity's status and directory account state (disabled identities cannot receive access).",
        "Verify the target group exists and the request was approved.",
        "Retry the failed step only if it is safe and idempotent; otherwise escalate.",
    ],
    "Access Modification": [
        "Compare current access with the target role requirements.",
        "Raise access requests for additions and removals with justification.",
        "Confirm approvals before any change is made.",
    ],
    "Other IAM Incident": [
        "Gather a clear description, affected users and business impact.",
        "Mark for human investigation; no automated recommendation is reliable for this ticket.",
    ],
}

TEAM: dict[str, str] = {
    "Account Creation": "IAM Operations",
    "Password Reset": "None",
    "Account Unlock": "None",
    "Group Modification": "Directory Services",
    "Access Removal": "IAM Operations",
    "Application Access": "Application Support",
    "Provisioning Failure": "IAM Operations",
    "Access Modification": "Identity Governance",
    "Other IAM Incident": "IAM Operations",
}

DEFAULT_PRIORITY: dict[str, str] = {
    "Account Unlock": "high",
    "Password Reset": "medium",
    "Provisioning Failure": "high",
    "Access Removal": "high",
}


def _classify(text: str) -> tuple[str, int]:
    best, best_hits = "Other IAM Incident", 0
    for category, patterns in CATEGORY_RULES:
        hits = sum(1 for p in patterns if re.search(p, text))
        if hits > best_hits:
            best, best_hits = category, hits
    return best, best_hits


def _priority(text: str, category: str) -> str:
    if re.search(r"\b(outage|all users|entire (team|department)|production down)\b", text):
        return "critical"
    if re.search(r"\b(urgent|asap|cannot work|can't work|blocked from working|immediately)\b",
                 text):
        return "high"
    return DEFAULT_PRIORITY.get(category, "medium")


def analyze(description: str, applications: list[str],
            sop_candidates: list[dict]) -> TicketAnalysis:
    text = " ".join(description.lower().split())
    category, hits = _classify(text)
    confidence = {0: 0.3, 1: 0.65}.get(hits, 0.88)

    app = next((a for a in sorted(applications, key=len, reverse=True) if a.lower() in text), None)
    ids = {
        "employee_numbers": sorted({m.upper() for m in EMPLOYEE_NUMBER_RE.findall(description)}),
        "usernames": sorted({m.lower() for m in USERNAME_RE.findall(description)}),
        "emails": sorted({m.lower() for m in EMAIL_RE.findall(description)}),
    }
    has_identity = any(ids.values())
    present = {
        "identity": has_identity,
        "employee": bool(ids["employee_numbers"]),
        "application": app is not None,
        "justification": bool(re.search(r"\b(because|so that|in order to|justification|needed for|"
                                         r"required for)\b", text)),
        "manager": bool(re.search(r"\bmanager\b", text)),
        "verified": bool(re.search(r"\bverif(ied|ication)\b", text)),
        "group": bool(re.search(r"\bgroup\b", text)),
        "error": bool(re.search(r"\b(error|code|exception|failed with)\b", text)),
        "start date": bool(re.search(r"\b(start(s|ing)? (on|date)|\d{4}-\d{2}-\d{2})\b", text)),
        "detail": len(text) > 80,
    }
    missing = [label for key, label in REQUIRED_INFO[category] if not present.get(key, False)]
    if missing and confidence > 0.6:
        confidence -= 0.05 * len(missing)

    refs = [
        {"chunk_id": c["chunk_id"], "document_id": c["document_id"], "title": c["title"]}
        for c in sop_candidates[:3]
    ]
    who = (ids["employee_numbers"] or ids["usernames"] or ["the affected user"])[0]
    note = (
        f"{category} handled for {who}"
        + (f" ({app})" if app else "")
        + ". Steps taken: [analyst to confirm]. Outcome: [analyst to confirm]."
    )
    return TicketAnalysis(
        category=category,
        affected_application=app,
        extracted_identifiers=ids,
        missing_information=missing,
        recommended_priority=_priority(text, category),
        troubleshooting_steps=STEPS[category],
        sop_references=refs,
        escalation_team=TEAM[category],
        suggested_resolution_note=note,
        confidence=round(max(0.1, min(confidence, 0.95)), 2),
        rationale=(f"Matched {hits} keyword rule(s) for '{category}'." if hits
                   else "No category rule matched; human investigation recommended."),
    )
