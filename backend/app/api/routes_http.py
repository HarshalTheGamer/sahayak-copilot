import hmac
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.db.cbs_store import CBSSandboxStore
from app.knowledge.policy_index import PolicyIndex
from app.security.auth import (
    RoleType,
    SessionClaims,
    create_session_token,
    get_current_session,
    require_branch_manager,
)

router = APIRouter()


class AuthSessionRequest(BaseModel):
    role: RoleType = "teller"
    staff_name: Optional[str] = Field(default=None, max_length=80)
    branch_id: str = Field(default="Nashik Main (MH)", max_length=80)
    pin: Optional[str] = Field(default=None, max_length=16)


class DecisionRequest(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]
    decision_note: str = Field(default="", max_length=400)


class CloseSessionInsightRequest(BaseModel):
    branch: str = Field(default="Nashik Main (MH)", max_length=80)
    cluster_tag: str = Field(default="UPI_BEFORE_EMI", max_length=60)
    language: str = Field(default="Marathi-EN / Hinglish", max_length=60)
    sentiment_peak: int = Field(default=86, ge=0, le=100)
    summary_text: str = Field(..., min_length=5, max_length=500)


def _get_store(request: Request) -> CBSSandboxStore:
    return request.app.state.store


def _get_policy_index(request: Request) -> PolicyIndex:
    return request.app.state.policy_index


@router.get("/healthz")
async def healthz():
    return {"status": "ok"}


@router.get("/readyz")
async def readyz(request: Request, settings: Settings = Depends(get_settings)):
    store = _get_store(request)
    customers = store.list_customers()
    return {
        "status": "ready",
        "ai_mode": settings.resolved_ai_mode(),
        "seeded_customers": len(customers),
        "policy_clauses": len(_get_policy_index(request).clauses),
    }


@router.get("/api/config")
async def public_config(settings: Settings = Depends(get_settings)):
    return {
        "ai_mode": settings.resolved_ai_mode(),
        "model": settings.gemini_live_model,
        "fallback_model": settings.gemini_live_fallback_model,
        "sandbox_replay_enabled": settings.enable_sandbox_replay,
        "require_manager_pin": settings.require_manager_pin,
        "vertex_provision_ready": bool(settings.google_cloud_project),
    }


@router.post("/api/auth/session")
async def issue_session(
    body: AuthSessionRequest,
    settings: Settings = Depends(get_settings),
):
    if body.role == "branch_manager" and settings.require_manager_pin:
        expected = settings.manager_pin.get_secret_value()
        provided = body.pin or ""
        if not hmac.compare_digest(expected, provided):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid Branch Manager PIN",
            )

    default_name = "Priya Kulkarni (RO)" if body.role == "teller" else "Rajesh Deshmukh (Branch Manager)"
    staff_id = "RO-1042" if body.role == "teller" else "BM-2001"
    token, claims = create_session_token(
        staff_id=staff_id,
        staff_name=body.staff_name or default_name,
        role=body.role,
        branch_id=body.branch_id,
        settings=settings,
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "claims": claims.model_dump(),
    }


@router.get("/api/customers")
async def list_customers(
    request: Request,
    _claims: SessionClaims = Depends(get_current_session),
):
    return {"customers": _get_store(request).list_customers()}


@router.get("/api/policy/search")
async def search_policy(
    request: Request,
    q: str = Query(..., min_length=2, max_length=200),
    top_k: int = Query(default=3, ge=1, le=10),
    _claims: SessionClaims = Depends(get_current_session),
):
    return _get_policy_index(request).search(q, top_k=top_k)


@router.get("/api/tickets")
async def list_tickets(
    request: Request,
    _claims: SessionClaims = Depends(get_current_session),
):
    return {"tickets": _get_store(request).list_tickets()}


@router.get("/api/approvals")
async def list_approvals(
    request: Request,
    _claims: SessionClaims = Depends(get_current_session),
):
    return {"approvals": _get_store(request).list_approvals()}


@router.post("/api/approvals/{approval_id}/decide")
async def decide_approval(
    approval_id: str,
    body: DecisionRequest,
    request: Request,
    claims: SessionClaims = Depends(require_branch_manager),
):
    store = _get_store(request)
    try:
        updated = store.decide_approval(
            approval_id=approval_id,
            decision=body.decision,
            decided_by=claims.name,
            decision_note=body.decision_note,
        )
    except KeyError:
        raise HTTPException(status_code=404, detail="Approval request not found")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    store.log_audit_event(
        event_type=f"TIER3_MANAGER_{body.decision}",
        actor_role=claims.role,
        actor_name=claims.name,
        customer_id=updated["customer_id"],
        summary=f"Manager {claims.name} {body.decision} {approval_id} ({updated['approval_requested']})",
        metadata=updated,
    )
    return {"approval": updated}


@router.get("/api/insights")
async def list_insights(
    request: Request,
    _claims: SessionClaims = Depends(get_current_session),
):
    return _get_store(request).list_insights()


@router.post("/api/insights/close-session")
async def close_session_insight(
    body: CloseSessionInsightRequest,
    request: Request,
    claims: SessionClaims = Depends(get_current_session),
):
    store = _get_store(request)
    created = store.add_branch_insight(
        branch=body.branch,
        cluster_tag=body.cluster_tag,
        language=body.language,
        sentiment_peak=body.sentiment_peak,
        summary_text=body.summary_text,
    )
    store.log_audit_event(
        event_type="BRANCH_INSIGHT_LOGGED",
        actor_role=claims.role,
        actor_name=claims.name,
        summary=f"Logged Branch Insight cluster '{body.cluster_tag}': {body.summary_text}",
        metadata=created,
    )
    return {"insight": created, "insights": store.list_insights()}


@router.get("/api/audit")
async def list_audit_logs(
    request: Request,
    limit: int = Query(default=40, ge=1, le=200),
    claims: SessionClaims = Depends(get_current_session),
):
    logs = _get_store(request).list_audit_logs(limit=limit)
    if claims.role != "branch_manager":
        # Tellers only view counter/AI actions scoped to non-manager audit visibility
        logs = [lg for lg in logs if lg.get("actor_role") != "branch_manager"]
    return {"logs": logs, "scope": "full_branch" if claims.role == "branch_manager" else "counter_scoped"}
