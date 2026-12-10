"""Fictional IAM SOPs for the demo knowledge base, plus tiny PDF/DOCX writers.

Everything here is synthetic and written for IDENTIA AI. It is not taken from any
real organisation. The writers produce minimal, valid files used by the seed, the
tests and the demo samples in docs/sample-sops/ (run this module to regenerate them).
"""

import io
import zipfile
from dataclasses import dataclass
from xml.sax.saxutils import escape


@dataclass
class SampleSOP:
    title: str
    category: str
    audience: str  # "all" | "staff"
    description: str
    sections: list[tuple[str, str]]  # (heading, body)


SEEDED_SOPS: list[SampleSOP] = [
    SampleSOP(
        "SOP-JML-01: Joiner Process", "Identity Lifecycle", "all",
        "How a new starter receives an identity and birthright access.",
        [
            ("Purpose", "The Joiner process creates a digital identity for a new employee before "
             "their start date. HR is the authoritative source and triggers the process by "
             "creating the employee record."),
            ("Steps", "Validate the mandatory attributes: legal name, department, manager, job "
             "title and start date. Create the directory account in the department OU with "
             "'must change password at first logon' set. Assign birthright groups from the "
             "role mapping for the department. Submit access requests for any additional "
             "applications the manager selects. Record every step in the audit log."),
            ("Completion", "The joiner is complete when the account is enabled, birthright "
             "access is provisioned and the manager has confirmed the start date. Credentials "
             "are delivered to the employee through the approved onboarding channel, never by "
             "email to the manager."),
        ],
    ),
    SampleSOP(
        "SOP-JML-02: Leaver Process", "Identity Lifecycle", "all",
        "Offboarding steps when an employee leaves.",
        [
            ("Trigger", "The Leaver process starts when HR records a termination date. For "
             "immediate terminations the IAM team must disable the account within one hour."),
            ("Steps", "Disable the directory account and move it to the Disabled Accounts OU. "
             "Revoke all group memberships and application access, recording each revocation. "
             "Transfer ownership of shared resources to the manager. Retain the identity "
             "record and audit history; identities are never deleted."),
        ],
    ),
    SampleSOP(
        "SOP-AD-01: Account Lockout Troubleshooting", "Active Directory", "all",
        "What to check before unlocking an account.",
        [
            ("Verification", "Verify the caller's identity using the employee number and a "
             "second factor before unlocking any account. Never unlock an account for a caller "
             "who cannot be verified."),
            ("Checks", "For an account lockout, check the lockout source and the number of "
             "failed sign-in attempts. Check for a recent password change, because devices with "
             "a cached old password often cause repeated lockouts. Check whether the account is "
             "also disabled; unlocking does not enable a disabled account."),
            ("Escalation", "If lockouts repeat more than three times in a day, or the failed "
             "attempts come from an unknown location, escalate to Security Operations as a "
             "possible password-spraying attempt instead of unlocking."),
        ],
    ),
    SampleSOP(
        "SOP-AD-02: Password Reset", "Active Directory", "all",
        "Self-service and assisted password reset.",
        [
            ("Self-service", "Employees should use self-service password reset first. The "
             "service desk performs an assisted reset only after identity verification."),
            ("Assisted reset", "Set 'must change password at next logon' after every assisted "
             "password reset. Temporary passwords are never sent by email or chat and are never "
             "recorded in the ticket."),
        ],
    ),
    SampleSOP(
        "SOP-ACC-01: Application Access Requests", "Access Management", "all",
        "Information required to request application access.",
        [
            ("Required information", "An application access request must include the "
             "employee number of the person who needs access, the application name, the role "
             "or group requested, a business justification, and the manager's approval "
             "reference. Requests for privileged roles also need the data owner's approval."),
            ("Approval", "Managers approve standard access for their direct reports. "
             "Privileged access is approved by the IAM team. Nobody may approve their own "
             "request."),
        ],
    ),
    SampleSOP(
        "SOP-GOV-01: RBAC and Least Privilege", "Governance", "all",
        "Access model principles.",
        [
            ("RBAC", "Role-based access control (RBAC) grants access through roles that bundle "
             "the groups a job needs. Users receive access by being assigned a role, not by "
             "individual grants."),
            ("Least privilege", "Least privilege is the principle that each identity holds only "
             "the minimum access needed for its current job, for the shortest time needed. RBAC "
             "is a mechanism for granting access; least privilege is the goal used to decide "
             "what a role should contain. Access reviews remove access that is no longer "
             "needed."),
        ],
    ),
    SampleSOP(
        "SOP-PRV-01: Provisioning Failure Handling", "Provisioning", "staff",
        "Internal runbook for failed provisioning jobs.",
        [
            ("Detection", "When provisioning fails, the workflow step is marked failed and the "
             "error is recorded with the target application and the identity."),
            ("Response", "Check whether the target application is reachable and whether the "
             "account already exists. Retry only the failed step; a retry must never repeat a "
             "step that already completed. After two failed retries, escalate to Application "
             "Support with the error details and keep the ticket in pending status."),
        ],
    ),
    SampleSOP(
        "SOP-PAM-01: Privileged Access Handling", "Privileged Access", "staff",
        "Internal rules for administrator accounts.",
        [
            ("Separate accounts", "Administrators use a separate privileged account for admin "
             "tasks and never browse email or the web with it."),
            ("Reviews", "Privileged group membership is reviewed monthly. Any privileged access "
             "without an approved request is removed and reported to Security Operations."),
        ],
    ),
]

# Not seeded: written to docs/sample-sops/ so they can be uploaded in the demo.
UPLOAD_SAMPLES: list[SampleSOP] = [
    SampleSOP(
        "SOP-MFA-01: Multi-Factor Authentication Reset", "Authentication", "all",
        "Resetting a lost MFA device.",
        [
            ("When to use", "Use this procedure when an employee has lost or replaced the phone "
             "used for multi-factor authentication."),
            ("Steps", "Verify the employee through a video call with their manager present. "
             "Remove the old MFA registration, then issue a one-time registration code that "
             "expires after 24 hours. Record the reset in the ticket without the code."),
        ],
    ),
    SampleSOP(
        "SOP-SVC-01: Service Account Management", "Access Management", "staff",
        "Ownership and rotation of service accounts.",
        [
            ("Ownership", "Every service account has a named human owner and a documented "
             "purpose. Service accounts cannot sign in interactively."),
            ("Rotation", "Service account credentials are rotated every 90 days and immediately "
             "when the owner leaves."),
        ],
    ),
]


# --- DOCX writer ---------------------------------------------------------------------

_CT = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/word/document.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
    "</Types>"
)
_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" '
    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
    'Target="word/document.xml"/></Relationships>'
)


def _para(text: str, style: str | None = None) -> str:
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f'<w:p>{ppr}<w:r><w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p>'


def make_docx(title: str, sections: list[tuple[str, str]]) -> bytes:
    body = _para(title, "Title") + "".join(
        _para(h, "Heading1") + _para(b) for h, b in sections
    )
    doc = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body}</w:body></w:document>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", _CT)
        z.writestr("_rels/.rels", _RELS)
        z.writestr("word/document.xml", doc)
    return buf.getvalue()


# --- PDF writer (text only, Helvetica) -----------------------------------------------

def _wrap(text: str, width: int = 90) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        if line and len(line) + 1 + len(word) > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    if line:
        lines.append(line)
    return lines


def _pdf_escape(s: str) -> str:
    s = s.encode("latin-1", "replace").decode("latin-1")
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf(pages: list[list[str]]) -> bytes:
    """Each page is a list of paragraphs; paragraphs are wrapped to fit the page."""
    objects: list[bytes] = []
    page_ids = []
    font_id = 3
    next_id = 4
    contents = []
    for paragraphs in pages:
        lines = []
        for p in paragraphs:
            lines.extend(_wrap(p))
            lines.append("")
        ops = ["BT", "/F1 11 Tf", "14 TL", "50 790 Td"]
        ops += [f"({_pdf_escape(line)}) Tj T*" for line in lines[:52]]
        ops.append("ET")
        stream = "\n".join(ops).encode("latin-1")
        page_ids.append(next_id)
        contents.append((next_id, next_id + 1, stream))
        next_id += 2

    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode())
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for _page_id, content_id, stream in contents:
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 842] "
            f"/Resources << /Font << /F1 {font_id} 0 R >> >> /Contents {content_id} 0 R >>".encode()
        )
        objects.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")

    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{i} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for off in offsets:
        out.write(f"{off:010d} 00000 n \n".encode())
    out.write(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
              .encode())
    return out.getvalue()


def sop_as_pdf(sop: SampleSOP) -> bytes:
    """One section per page, so page numbers in citations are meaningful."""
    return make_pdf([[sop.title, heading, body] for heading, body in sop.sections])


def sop_as_docx(sop: SampleSOP) -> bytes:
    return make_docx(sop.title, sop.sections)


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description="Write the demo SOP upload samples.")
    parser.add_argument("--out", default="../docs/sample-sops")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    mfa, svc = UPLOAD_SAMPLES
    (out / "SOP-MFA-01-mfa-reset.pdf").write_bytes(sop_as_pdf(mfa))
    (out / "SOP-SVC-01-service-accounts.docx").write_bytes(sop_as_docx(svc))
    print(f"Wrote samples to {out.resolve()}")
