"""Runs AI ticket analysis and stores it separately from the ticket and analyst decisions.

The AI result never changes the ticket: it cannot close tickets, approve access,
change group memberships or run commands. An analyst records a decision on it
(accepted / edited / rejected), and only an explicit analyst action copies category
or priority onto the ticket.
"""

import json
import logging

from fastapi import HTTPException, status
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.providers import AIProvider, AIProviderError, MockProvider, TicketContext, get_provider
from app.ai.schemas import TicketAnalysis
from app.core.config import get_settings
from app.models import Application, AppUser, Ticket, TicketAIFeedback, TicketAIResult
from app.schemas.ticket import FeedbackIn
from app.services.audit_service import record_audit
from app.services.sop_lookup import find_sop_candidates
from app.services.ticket_service import _event

logger = logging.getLogger(__name__)
LOW_CONFIDENCE = 0.6


def _context(db: Session, ticket: Ticket) -> TicketContext:
    apps = list(db.scalars(select(Application.name).where(Application.is_active.is_(True))))
    text = f"{ticket.category} {ticket.short_description or ''} {ticket.description}"
    return TicketContext(
        ticket_number=ticket.ticket_number, short_description=ticket.short_description or "",
        description=ticket.description, current_category=ticket.category, applications=apps,
        sop_candidates=find_sop_candidates(db, text),
    )


def validate_output(raw: str, ctx: TicketContext) -> TicketAnalysis:
    """Parse and validate provider text, then enforce facts the model cannot invent."""
    analysis = TicketAnalysis.model_validate_json(raw)  # raises ValidationError on bad output
    notes = []
    if analysis.affected_application and analysis.affected_application not in ctx.applications:
        notes.append(f"Unknown application '{analysis.affected_application}' removed.")
        analysis.affected_application = None
    allowed = {c["chunk_id"]: c for c in ctx.sop_candidates}
    kept = [r for r in analysis.sop_references if r.chunk_id in allowed]
    if len(kept) != len(analysis.sop_references):
        notes.append("SOP references not found in the knowledge base were removed.")
    for ref in kept:  # titles always come from our database, never from the model
        ref.title = allowed[ref.chunk_id]["title"]
        ref.document_id = allowed[ref.chunk_id]["document_id"]
    analysis.sop_references = kept
    if notes:
        analysis.rationale = (analysis.rationale + " " + " ".join(notes)).strip()[:1000]
    return analysis


def _run(provider: AIProvider, ctx: TicketContext) -> TicketAnalysis:
    try:
        return validate_output(provider.analyze_ticket(ctx), ctx)
    except ValidationError:
        raise AIProviderError("The AI response did not match the required schema.") from None


def analyze(db: Session, actor: AppUser, ticket: Ticket,
            provider: AIProvider | None = None) -> TicketAIResult:
    if ticket.status == "closed":
        raise HTTPException(status.HTTP_409_CONFLICT, "Closed tickets are not analysed.")
    settings = get_settings()
    ctx = _context(db, ticket)
    fallback_reason = None
    try:
        provider = provider or get_provider()
        analysis = _run(provider, ctx)
    except AIProviderError as exc:
        logger.warning("AI provider failed for %s: %s", ticket.ticket_number, exc.reason)
        if settings.ai_fallback_to_mock and not isinstance(provider, MockProvider):
            fallback_reason = exc.reason
            provider = MockProvider()
            analysis = _run(provider, ctx)
        else:
            record_audit(db, actor_user_id=actor.id, action="ticket_ai_failed",
                         target_type="ticket", target_id=ticket.id,
                         details={"reason": exc.reason})
            db.commit()
            raise HTTPException(status.HTTP_502_BAD_GATEWAY,
                                f"AI analysis unavailable: {exc.reason}") from None

    needs_review = analysis.confidence < LOW_CONFIDENCE or analysis.category == "Other IAM Incident"
    result = TicketAIResult(
        ticket_id=ticket.id, provider=provider.name, model_name=provider.model_name,
        classification=analysis.category, confidence=analysis.confidence,
        result_json=analysis.model_dump_json(), needs_human_review=needs_review,
        fallback_reason=fallback_reason, requested_by_user_id=actor.id,
    )
    db.add(result)
    db.flush()
    _event(db, ticket, actor, "ai_analysis_run", to_value=f"{provider.name}:{analysis.category}",
           note=f"confidence {analysis.confidence:.2f}"
                + ("; flagged for human investigation" if needs_review else ""))
    record_audit(db, actor_user_id=actor.id, action="ticket_ai_analysis", target_type="ticket",
                 target_id=ticket.id, details={"ai_result_id": result.id,
                                               "provider": provider.name,
                                               "fallback_reason": fallback_reason})
    db.commit()
    return result


def to_out(result: TicketAIResult) -> dict:
    fb = result.feedback
    return {
        "id": result.id, "provider": result.provider, "model_name": result.model_name,
        "created_at": result.created_at, "needs_human_review": result.needs_human_review,
        "fallback_reason": result.fallback_reason,
        "analysis": TicketAnalysis.model_validate_json(result.result_json),
        "feedback": None if fb is None else {
            "decision": fb.decision, "notes": fb.notes,
            "edited_fields": json.loads(fb.edited_fields_json or "{}"),
            "applied_to_ticket": fb.applied_to_ticket, "analyst_user_id": fb.analyst_user_id,
            "created_at": fb.created_at,
        },
    }


def list_results(db: Session, ticket: Ticket) -> list[dict]:
    rows = db.scalars(select(TicketAIResult).where(TicketAIResult.ticket_id == ticket.id)
                      .order_by(TicketAIResult.id.desc())).all()
    out = []
    for r in rows:
        try:
            out.append(to_out(r))
        except ValidationError:
            # A stored result that no longer matches the schema must not break the ticket.
            logger.warning("Skipping unreadable AI result %s on ticket %s", r.id, ticket.id)
    return out


def record_feedback(db: Session, actor: AppUser, ticket: Ticket, result_id: int,
                    data: FeedbackIn) -> TicketAIResult:
    result = db.get(TicketAIResult, result_id)
    if result is None or result.ticket_id != ticket.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "AI result not found.")
    if result.feedback is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "A decision was already recorded.")
    edited = {k.removeprefix("edited_"): v for k, v in data.model_dump().items()
              if k.startswith("edited_") and v is not None}
    if data.decision == "edited" and not edited:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Provide at least one edited field.")
    if data.decision != "edited" and edited:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Edited fields are only allowed with decision 'edited'.")
    if data.decision == "rejected" and data.apply_to_ticket:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "A rejected suggestion cannot be applied.")
    if data.apply_to_ticket and ticket.status == "closed":
        raise HTTPException(status.HTTP_409_CONFLICT, "Closed tickets cannot be changed.")

    analysis = TicketAnalysis.model_validate_json(result.result_json)
    applied = {}
    if data.apply_to_ticket:
        # Only descriptive fields; never status, assignment or access.
        new_category = edited.get("category", analysis.category)
        new_priority = edited.get("priority", analysis.recommended_priority)
        for field, value in (("category", new_category), ("priority", new_priority)):
            if getattr(ticket, field) != value:
                _event(db, ticket, actor, f"{field}_changed", getattr(ticket, field), value,
                       note="Applied by analyst from AI suggestion")
                applied[field] = value
                setattr(ticket, field, value)
    db.add(TicketAIFeedback(ai_result_id=result.id, analyst_user_id=actor.id,
                            decision=data.decision, notes=data.notes,
                            edited_fields_json=json.dumps(edited) if edited else None,
                            applied_to_ticket=bool(applied)))
    _event(db, ticket, actor, "ai_feedback", to_value=data.decision, note=data.notes)
    record_audit(db, actor_user_id=actor.id, action="ticket_ai_feedback", target_type="ticket",
                 target_id=ticket.id, details={"ai_result_id": result.id,
                                               "decision": data.decision, "applied": applied})
    db.commit()
    db.refresh(result)
    return result
