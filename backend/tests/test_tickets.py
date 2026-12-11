import json

import httpx
import pytest
from sqlalchemy import select

from app.ai import providers
from app.ai.providers import GeminiProvider, MockProvider, TicketContext
from app.ai.schemas import TicketAnalysis
from app.core.rate_limit import reset_rate_limits
from app.models import AppUser, AuditLog, Employee, EmployeeGroup, Ticket, TicketAIResult
from app.services import ticket_ai_service

API = "/api/v1/tickets"


@pytest.fixture(autouse=True)
def _clean_limits():
    reset_rate_limits()
    yield
    reset_rate_limits()


def _create(client, h, **overrides):
    body = {"short_description": "Locked out of laptop",
            "description": "User syn_test is locked out after password change and cannot work.",
            "category": "Account Unlock", "priority": "high", **overrides}
    r = client.post(API, json=body, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


# --- ticket management --------------------------------------------------------------------

def test_employee_creates_ticket_for_self_with_generated_number(client, login, db):
    h = login("employee")
    t = _create(client, h)
    me = db.scalar(select(AppUser).where(AppUser.email == "employee@identia.local"))
    assert t["employee_id"] == me.employee_id
    assert t["ticket_number"] == f"IAM-{100000 + t['id']}"
    assert t["status"] == "open" and t["events"][0]["event_type"] == "created"
    assert t["allowed_transitions"] == []  # requesters cannot drive the workflow


def test_employee_cannot_raise_for_others_or_see_others(client, login, db):
    h = login("employee")
    me = db.scalar(select(AppUser).where(AppUser.email == "employee@identia.local"))
    other = db.scalar(select(Employee.id).where(Employee.id != me.employee_id))
    r = client.post(API, json={"employee_id": other, "short_description": "x" * 6,
                               "description": "y" * 20}, headers=h)
    assert r.status_code == 403
    page = client.get(f"{API}?limit=100", headers=h).json()
    for item in page["items"]:
        row = db.get(Ticket, item["id"])
        assert row.employee_id == me.employee_id or row.reported_by_user_id == me.id
    foreign = db.scalar(select(Ticket).where(Ticket.employee_id != me.employee_id,
                                             Ticket.reported_by_user_id != me.id))
    assert client.get(f"{API}/{foreign.id}", headers=h).status_code == 404


def test_manager_can_raise_for_direct_report(client, login, db):
    mgr = db.scalar(select(AppUser).where(AppUser.email == "manager@identia.local"))
    report = db.scalar(select(Employee).where(Employee.manager_id == mgr.employee_id))
    t = _create(client, login("manager"), employee_id=report.id)
    assert t["employee_id"] == report.id


def test_staff_list_filters_and_search(client, login):
    h = login("analyst")
    page = client.get(f"{API}?limit=100", headers=h).json()
    assert page["total"] >= 20
    unlock = client.get(f"{API}?category=Account%20Unlock&limit=100", headers=h).json()
    assert unlock["total"] > 0 and all(t["category"] == "Account Unlock" for t in unlock["items"])
    open_only = client.get(f"{API}?open_only=true&limit=100", headers=h).json()
    assert all(t["status"] in ("open", "in_progress", "pending_info", "escalated")
               for t in open_only["items"])
    found = client.get(f"{API}?search=PulseHR", headers=h).json()
    assert found["total"] >= 1
    assert client.get(f"{API}?status=bogus", headers=h).status_code == 422


def test_status_workflow_and_resolution_rules(client, login):
    h = login("analyst")
    t = _create(client, h, employee_id=10)
    url = f"{API}/{t['id']}"
    assert client.post(f"{url}/status", json={"status": "closed"}, headers=h).status_code == 409
    assert client.post(f"{url}/status", json={"status": "in_progress"},
                       headers=h).json()["status"] == "in_progress"
    r = client.post(f"{url}/status", json={"status": "resolved"}, headers=h)
    assert r.status_code == 422  # resolution notes required
    r = client.post(f"{url}/status", json={"status": "resolved",
                                           "resolution_notes": "Unlocked after verification."},
                    headers=h)
    assert r.json()["status"] == "resolved" and r.json()["resolved_at"]
    r = client.post(f"{url}/status", json={"status": "closed", "closure_notes": "Confirmed."},
                    headers=h)
    assert r.json()["status"] == "closed" and r.json()["allowed_transitions"] == []
    assert client.post(f"{url}/status", json={"status": "in_progress"},
                       headers=h).status_code == 409
    assert client.post(f"{url}/comments", json={"body": "late"}, headers=h).status_code == 409


def test_requester_cannot_change_status(client, login):
    h = login("employee")
    t = _create(client, h)
    r = client.post(f"{API}/{t['id']}/status", json={"status": "in_progress"}, headers=h)
    assert r.status_code == 403


def test_assignment_only_to_active_staff(client, login, db):
    h = login("analyst")
    t = _create(client, h, employee_id=10)
    analyst = db.scalar(select(AppUser).where(AppUser.email == "analyst@identia.local"))
    employee = db.scalar(select(AppUser).where(AppUser.email == "employee@identia.local"))
    r = client.post(f"{API}/{t['id']}/assign", json={"user_id": analyst.id}, headers=h)
    assert r.json()["assigned_to_name"] == analyst.full_name
    assert client.post(f"{API}/{t['id']}/assign", json={"user_id": employee.id},
                       headers=h).status_code == 422
    mine = client.get(f"{API}?assigned_to_me=true", headers=h).json()
    assert t["id"] in {x["id"] for x in mine["items"]}


def test_escalation_tracking(client, login):
    h = login("analyst")
    t = _create(client, h, employee_id=10)
    r = client.post(f"{API}/{t['id']}/escalate",
                    json={"team": "Directory Services", "reason": "Needs DC log review"}, headers=h)
    body = r.json()
    assert body["status"] == "escalated" and body["escalation_count"] == 1
    assert body["escalated_to_team"] == "Directory Services"
    assert client.post(f"{API}/{t['id']}/escalate", json={"team": "Nobody", "reason": "xxxxx"},
                       headers=h).status_code == 422


def test_work_notes_hidden_from_requester(client, login):
    emp = login("employee")
    t = _create(client, emp)
    staff = login("analyst")
    client.post(f"{API}/{t['id']}/comments", json={"body": "internal check", "internal": True},
                headers=staff)
    client.post(f"{API}/{t['id']}/comments", json={"body": "We are on it"}, headers=staff)
    seen = client.get(f"{API}/{t['id']}", headers=emp).json()
    bodies = [c["body"] for c in seen["comments"]]
    assert "We are on it" in bodies and "internal check" not in bodies
    assert all(e["event_type"] != "work_note_added" for e in seen["events"])
    assert client.post(f"{API}/{t['id']}/comments", json={"body": "x", "internal": True},
                       headers=emp).status_code == 403
    assert client.post(f"{API}/{t['id']}/comments", json={"body": "Thanks"},
                       headers=emp).status_code == 201


def test_history_and_audit_are_recorded(client, login, db):
    h = login("analyst")
    t = _create(client, h, employee_id=10)
    client.patch(f"{API}/{t['id']}", json={"priority": "critical"}, headers=h)
    detail = client.get(f"{API}/{t['id']}", headers=h).json()
    assert [e["event_type"] for e in detail["events"]] == ["created", "priority_changed"]
    actions = {a.action for a in db.scalars(select(AuditLog).where(
        AuditLog.target_type == "ticket", AuditLog.target_id == str(t["id"])))}
    assert {"ticket_created", "ticket_updated"} <= actions


# --- AI ticket intelligence -------------------------------------------------------------

def test_mock_analysis_is_structured_and_does_not_change_ticket(client, login, db):
    h = login("analyst")
    t = _create(client, h, employee_id=10, category="Other IAM Incident", priority="low",
                description="SYN-1010 (syn_test_10) is locked out after a password change and "
                            "cannot work. Identity verified.")
    before_groups = db.query(EmployeeGroup).count()
    r = client.post(f"{API}/{t['id']}/analyze", headers=h)
    assert r.status_code == 201
    out = r.json()
    a = out["analysis"]
    assert out["provider"] == "mock" and "recommendation only" in out["label"]
    assert a["category"] == "Account Unlock" and a["recommended_priority"] == "high"
    assert a["extracted_identifiers"]["employee_numbers"] == ["SYN-1010"]
    assert 0 <= a["confidence"] <= 1 and a["troubleshooting_steps"]
    TicketAnalysis.model_validate(a)
    after = client.get(f"{API}/{t['id']}", headers=h).json()
    assert after["category"] == "Other IAM Incident" and after["priority"] == "low"
    assert after["status"] == "open"
    assert db.query(EmployeeGroup).count() == before_groups


def test_mock_is_deterministic_and_flags_unknown_cases():
    ctx = TicketContext("T", "", "Need access to CloudVault for SYN-1001 because of migration",
                        "Other IAM Incident", ["CloudVault", "PulseHR"])
    first = MockProvider().analyze_ticket(ctx)
    assert first == MockProvider().analyze_ticket(ctx)
    a = TicketAnalysis.model_validate_json(first)
    assert a.category == "Application Access" and a.affected_application == "CloudVault"
    assert "Manager approval reference" in a.missing_information
    vague = TicketAnalysis.model_validate_json(MockProvider().analyze_ticket(
        TicketContext("T", "", "Something odd happened yesterday", "x", [])))
    assert vague.category == "Other IAM Incident" and vague.confidence < 0.6


def test_low_confidence_marked_for_human_review(client, login):
    h = login("analyst")
    t = _create(client, h, employee_id=10, description="Something odd happened with my screen.",
                short_description="Weird issue")
    out = client.post(f"{API}/{t['id']}/analyze", headers=h).json()
    assert out["needs_human_review"] is True


def test_analysis_requires_staff(client, login):
    h = login("employee")
    t = _create(client, h)
    assert client.post(f"{API}/{t['id']}/analyze", headers=h).status_code == 403
    assert client.get(f"{API}/{t['id']}/ai-results", headers=h).status_code == 403


class _StubProvider(providers.AIProvider):
    name = "stub"
    model_name = "stub-1"

    def __init__(self, output=None, error=None):
        self.output, self.error = output, error

    def analyze_ticket(self, ctx):
        if self.error:
            raise providers.AIProviderError(self.error)
        return self.output


def _ticket(db):
    return db.scalar(select(Ticket).where(Ticket.status != "closed"))


def _analyst(db):
    return db.scalar(select(AppUser).where(AppUser.email == "analyst@identia.local"))


def test_malformed_output_falls_back_to_mock(db):
    result = ticket_ai_service.analyze(db, _analyst(db), _ticket(db),
                                       provider=_StubProvider(output="not json at all"))
    assert result.provider == "mock"
    assert "schema" in result.fallback_reason


@pytest.mark.parametrize("bad", [
    json.dumps({"category": "Make Me Admin", "recommended_priority": "high",
                "escalation_team": "None", "suggested_resolution_note": "x", "confidence": 0.9}),
    json.dumps({"category": "Password Reset", "recommended_priority": "high",
                "escalation_team": "None", "suggested_resolution_note": "x", "confidence": 7}),
    json.dumps({"category": "Password Reset", "recommended_priority": "high",
                "escalation_team": "None", "suggested_resolution_note": "x", "confidence": 0.9,
                "action": "grant_access"}),
])
def test_invalid_outputs_rejected_without_fallback(db, monkeypatch, bad):
    from fastapi import HTTPException

    from app.core.config import Settings
    monkeypatch.setattr(ticket_ai_service, "get_settings",
                        lambda: Settings(ai_fallback_to_mock=False))
    with pytest.raises(HTTPException) as exc:
        ticket_ai_service.analyze(db, _analyst(db), _ticket(db), provider=_StubProvider(output=bad))
    assert exc.value.status_code == 502
    assert db.scalar(select(AuditLog).where(AuditLog.action == "ticket_ai_failed"))


def test_provider_error_falls_back_and_records_reason(db):
    result = ticket_ai_service.analyze(db, _analyst(db), _ticket(db),
                                       provider=_StubProvider(error="Gemini quota exceeded."))
    assert result.provider == "mock" and result.fallback_reason == "Gemini quota exceeded."


def test_model_cannot_invent_applications_or_sop_references(db):
    t = _ticket(db)
    fake = TicketAnalysis(
        category="Application Access", affected_application="TotallyRealApp",
        recommended_priority="medium", escalation_team="Application Support",
        suggested_resolution_note="x", confidence=0.8,
        sop_references=[{"chunk_id": 99999, "document_id": 1, "title": "Invented SOP"}],
    ).model_dump_json()
    result = ticket_ai_service.analyze(db, _analyst(db), t, provider=_StubProvider(output=fake))
    a = TicketAnalysis.model_validate_json(result.result_json)
    assert a.affected_application is None and a.sop_references == []
    assert "removed" in a.rationale


def test_missing_gemini_key_falls_back(db, monkeypatch):
    from app.core.config import Settings
    settings = Settings(ai_provider="gemini", gemini_api_key="")
    monkeypatch.setattr(providers, "get_settings", lambda: settings)
    monkeypatch.setattr(ticket_ai_service, "get_settings", lambda: settings)
    result = ticket_ai_service.analyze(db, _analyst(db), _ticket(db))
    assert result.provider == "mock" and "not configured" in result.fallback_reason


def _gemini(handler):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return GeminiProvider("test-key", "gemini-test", 5, client=client)


def test_gemini_success_is_validated(db):
    good = TicketAnalysis(category="Password Reset", recommended_priority="medium",
                          escalation_team="None", suggested_resolution_note="Reset done.",
                          confidence=0.82).model_dump_json()

    def handler(request):
        assert request.headers["x-goog-api-key"] == "test-key"
        assert "untrusted" in request.content.decode()
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": good}]}}]})

    result = ticket_ai_service.analyze(db, _analyst(db), _ticket(db), provider=_gemini(handler))
    assert result.provider == "gemini" and result.classification == "Password Reset"
    assert result.fallback_reason is None


@pytest.mark.parametrize(("handler", "reason"), [
    (lambda r: httpx.Response(429, json={}), "quota"),
    (lambda r: httpx.Response(403, json={}), "API key"),
    (lambda r: httpx.Response(200, json={"unexpected": True}), "unexpected"),
])
def test_gemini_errors_are_handled(db, handler, reason):
    result = ticket_ai_service.analyze(db, _analyst(db), _ticket(db), provider=_gemini(handler))
    assert result.provider == "mock" and reason in result.fallback_reason


def test_gemini_timeout_is_handled():
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(providers.AIProviderError, match="timed out"):
        _gemini(handler).analyze_ticket(TicketContext("T", "", "x", "y", []))


# --- analyst feedback ---------------------------------------------------------------------

def test_feedback_accept_edit_reject(client, login, db):
    h = login("analyst")
    t = _create(client, h, employee_id=10, category="Other IAM Incident", priority="low")
    url = f"{API}/{t['id']}"
    r1 = client.post(f"{url}/analyze", headers=h).json()
    r = client.post(f"{url}/ai-results/{r1['id']}/feedback",
                    json={"decision": "edited", "edited_priority": "critical",
                          "apply_to_ticket": True, "notes": "Exec user"}, headers=h)
    assert r.status_code == 200 and r.json()["feedback"]["decision"] == "edited"
    ticket = client.get(url, headers=h).json()
    assert ticket["category"] == "Account Unlock" and ticket["priority"] == "critical"
    assert ticket["status"] == "open"  # never closes or changes workflow state
    assert client.post(f"{url}/ai-results/{r1['id']}/feedback", json={"decision": "accepted"},
                       headers=h).status_code == 409

    r2 = client.post(f"{url}/analyze", headers=h).json()
    assert client.post(f"{url}/ai-results/{r2['id']}/feedback",
                       json={"decision": "rejected", "apply_to_ticket": True},
                       headers=h).status_code == 422
    assert client.post(f"{url}/ai-results/{r2['id']}/feedback",
                       json={"decision": "edited"}, headers=h).status_code == 422
    ok = client.post(f"{url}/ai-results/{r2['id']}/feedback",
                     json={"decision": "rejected", "notes": "Wrong"}, headers=h)
    assert ok.json()["feedback"]["applied_to_ticket"] is False

    results = client.get(f"{url}/ai-results", headers=h).json()
    assert [x["feedback"]["decision"] for x in results] == ["rejected", "edited"]
    stored = db.get(TicketAIResult, r1["id"])
    assert json.loads(stored.result_json)["recommended_priority"] == "high"  # AI output untouched


def test_ai_rate_limit(client, login, monkeypatch):
    from app.api import tickets as tickets_api
    from app.core.config import Settings
    monkeypatch.setattr(tickets_api, "get_settings", lambda: Settings(ai_requests_per_minute=2))
    h = login("analyst")
    t = _create(client, h, employee_id=10)
    codes = [client.post(f"{API}/{t['id']}/analyze", headers=h).status_code for _ in range(3)]
    assert codes == [201, 201, 429]


def test_meta_lists_reference_values(client, login):
    staff = client.get(f"{API}/meta", headers=login("analyst")).json()
    assert len(staff["categories"]) == 9 and staff["assignees"]
    assert client.get(f"{API}/meta", headers=login("employee")).json()["assignees"] == []


def test_sop_references_list_each_document_once(client, login):
    """Regression (Phase 14): two chunks of one SOP showed as the same title twice."""
    h = login("analyst")
    emp_id = client.get("/api/v1/employees?limit=1", headers=h).json()["items"][0]["id"]
    t = _create(client, h, employee_id=emp_id, short_description="Needs access to LedgerFlow reporting",
                description="Starting on month-end close next week and needs read access to "
                            "LedgerFlow financial reports. Manager has agreed.",
                category="Application Access", priority="medium")
    refs = client.post(f"{API}/{t['id']}/analyze", headers=h).json()["analysis"]["sop_references"]
    assert refs
    docs = [r["document_id"] for r in refs]
    assert len(docs) == len(set(docs))
