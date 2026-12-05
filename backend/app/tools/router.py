import re
from typing import Any, Callable, Awaitable

from google.genai import types

from app.db.cbs_store import CBSSandboxStore
from app.knowledge.policy_index import PolicyIndex


_UTR_RE = re.compile(r"^[A-Za-z0-9\-]{4,32}$")
_CUST_ID_RE = re.compile(r"^CUST-\d{3,8}$")

# Keywords indicating a restricted Tier-3 financial/policy exception that AI CANNOT execute autonomously
_RESTRICTED_AUTONOMOUS_ACTIONS = {
    "approve_waiver",
    "waive_fee",
    "override_limit",
    "release_emi_hold",
    "unfreeze_kyc_override",
}


def build_gemini_tools() -> list[types.Tool]:
    """Return Gemini Live API tool declarations matching Sahayak's dual-mode architecture."""
    return [
        types.Tool(
            function_declarations=[
                types.FunctionDeclaration(
                    name="push_copilot_card",
                    description=(
                        "Silently push live customer sentiment, detected intent, grounded policy citation, "
                        "vernacular talking cue, and next-step guidance to the teller's screen without speaking aloud."
                    ),
                    parameters={
                        "type": "OBJECT",
                        "properties": {
                            "sentiment": {
                                "type": "STRING",
                                "enum": ["calm", "confused", "anxious", "frustrated"],
                            },
                            "sentiment_score": {"type": "INTEGER"},
                            "detected_intent": {"type": "STRING"},
                            "detected_language": {"type": "STRING"},
                            "policy_citation": {"type": "STRING"},
                            "vernacular_cue": {"type": "STRING"},
                            "recommended_action": {"type": "STRING"},
                        },
                        "required": ["sentiment", "sentiment_score", "detected_intent", "vernacular_cue"],
                    },
                ),
                types.FunctionDeclaration(
                    name="search_bank_policy",
                    description=(
                        "Search English RBI circulars and internal bank SOPs for rules, TAT deadlines, "
                        "delay penalties, and escalation authority limits."
                    ),
                    parameters={
                        "type": "OBJECT",
                        "properties": {"query_en": {"type": "STRING"}},
                        "required": ["query_en"],
                    },
                ),
                types.FunctionDeclaration(
                    name="get_customer_account",
                    description=(
                        "Fetch customer account balance, KYC status, recent UPI/IMPS/NEFT UTR transactions, "
                        "gold loan LTV, and upcoming EMI schedule."
                    ),
                    parameters={
                        "type": "OBJECT",
                        "properties": {"customer_name_or_phone": {"type": "STRING"}},
                        "required": ["customer_name_or_phone"],
                    },
                ),
                types.FunctionDeclaration(
                    name="raise_dispute_ticket",
                    description=(
                        "Create a real CBS dispute ticket after verifying the failed transaction UTR. "
                        "Always read back the generated Ticket ID and TAT aloud to the teller."
                    ),
                    parameters={
                        "type": "OBJECT",
                        "properties": {
                            "customer_id": {"type": "STRING"},
                            "utr_number": {"type": "STRING"},
                            "issue_type": {"type": "STRING"},
                            "amount_inr": {"type": "NUMBER"},
                        },
                        "required": ["customer_id", "utr_number", "issue_type", "amount_inr"],
                    },
                ),
                types.FunctionDeclaration(
                    name="escalate_to_branch_manager",
                    description=(
                        "Hand off out-of-policy approvals (fee waivers, EMI bounce waivers, KYC overrides, "
                        "gold loan rebates) to the Branch Manager with an English compliance summary."
                    ),
                    parameters={
                        "type": "OBJECT",
                        "properties": {
                            "customer_id": {"type": "STRING"},
                            "ticket_id": {"type": "STRING"},
                            "utr_number": {"type": "STRING"},
                            "approval_requested": {"type": "STRING"},
                            "amount_inr": {"type": "NUMBER"},
                            "policy_citation": {"type": "STRING"},
                            "english_case_summary": {"type": "STRING"},
                            "urgency": {"type": "STRING", "enum": ["medium", "high"]},
                        },
                        "required": ["customer_id", "approval_requested", "english_case_summary"],
                    },
                ),
            ]
        )
    ]


class RiskTieredToolRouter:
    """
    Deterministic Risk-Tiered Guardrail Engine:
      - Tier 1 (Read/UI): search_bank_policy, get_customer_account, push_copilot_card -> Auto-executed
      - Tier 2 (Standard Service Action): raise_dispute_ticket -> Validated & executed + requires spoken read-back
      - Tier 3 (Financial/Policy Exception): Hard-blocked from autonomous AI approval; strictly routes via escalate_to_branch_manager
    """

    def __init__(self, store: CBSSandboxStore, policy_index: PolicyIndex):
        self.store = store
        self.policy_index = policy_index

    async def execute(
        self,
        *,
        name: str,
        args: dict[str, Any],
        actor_role: str = "teller",
        actor_name: str = "Teller Priya",
        ui_emitter: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
    ) -> dict[str, Any]:
        # Hard defense against unexpected or restricted Tier-3 direct execution attempts
        if name in _RESTRICTED_AUTONOMOUS_ACTIONS:
            self.store.log_audit_event(
                event_type="GUARDRAIL_BLOCK",
                actor_role="ai_guardrail",
                actor_name=actor_name,
                customer_id=args.get("customer_id"),
                summary=f"Blocked unauthorized Tier-3 AI call '{name}'. Escalation required.",
                metadata={"blocked_tool": name, "args": args},
            )
            return {
                "ok": False,
                "tier": "TIER_3_HARD_BLOCKED",
                "error": "Financial waivers/overrides cannot be auto-approved by AI. Call escalate_to_branch_manager instead.",
            }

        if name == "push_copilot_card":
            score = max(0, min(100, int(args.get("sentiment_score", 50))))
            card = {
                "sentiment": str(args.get("sentiment", "calm")),
                "sentiment_score": score,
                "detected_intent": str(args.get("detected_intent", "")),
                "detected_language": str(args.get("detected_language", "Code-Switched Indic")),
                "policy_citation": str(args.get("policy_citation", "")),
                "vernacular_cue": str(args.get("vernacular_cue", "")),
                "recommended_action": str(args.get("recommended_action", "")),
            }
            if ui_emitter:
                await ui_emitter({"type": "copilot_card", "tier": "TIER_1_SILENT", "card": card})
            return {"ok": True, "tier": "TIER_1_SILENT", "pushed": True, "card": card}

        if name == "search_bank_policy":
            query = str(args.get("query_en", "")).strip()
            if not query:
                return {"ok": False, "tier": "TIER_1_READ", "error": "query_en cannot be empty"}
            res = self.policy_index.search(query, top_k=3)
            if ui_emitter:
                await ui_emitter({"type": "policy_matches", "tier": "TIER_1_READ", "result": res})
            return {"ok": True, "tier": "TIER_1_READ", **res}

        if name == "get_customer_account":
            lookup = str(args.get("customer_name_or_phone", "")).strip()
            if not lookup:
                return {"ok": False, "tier": "TIER_1_READ", "error": "customer_name_or_phone is required"}
            acct = self.store.get_customer_account(lookup)
            if acct.get("found") and ui_emitter:
                await ui_emitter({"type": "customer_snapshot", "tier": "TIER_1_READ", "customer": acct})
            self.store.log_audit_event(
                event_type="CBS_ACCOUNT_LOOKUP",
                actor_role=actor_role,
                actor_name=actor_name,
                customer_id=acct.get("customer_id"),
                summary=f"Looked up customer '{lookup}' -> found={acct.get('found')}",
                metadata={"query": lookup, "found": acct.get("found")},
            )
            return {"ok": bool(acct.get("found")), "tier": "TIER_1_READ", **acct}

        if name == "raise_dispute_ticket":
            customer_id = str(args.get("customer_id", "")).strip().upper()
            utr_number = str(args.get("utr_number", "")).strip().upper()
            issue_type = str(args.get("issue_type", "")).strip()
            try:
                amount_inr = float(args.get("amount_inr", 0))
            except (TypeError, ValueError):
                return {"ok": False, "tier": "TIER_2_WRITE", "error": "Invalid amount_inr"}

            if not _CUST_ID_RE.match(customer_id):
                return {"ok": False, "tier": "TIER_2_WRITE", "error": f"Invalid customer_id format: {customer_id}"}
            if not _UTR_RE.match(utr_number):
                return {"ok": False, "tier": "TIER_2_WRITE", "error": f"Invalid utr_number format: {utr_number}"}
            if amount_inr <= 0 or amount_inr > 10_000_000:
                return {"ok": False, "tier": "TIER_2_WRITE", "error": "amount_inr must be > 0 and <= 10,000,000"}
            if not issue_type:
                return {"ok": False, "tier": "TIER_2_WRITE", "error": "issue_type is required"}

            ticket = self.store.create_dispute_ticket(
                customer_id=customer_id,
                utr_number=utr_number,
                issue_type=issue_type,
                amount_inr=amount_inr,
                created_by_role=actor_role,
            )
            self.store.log_audit_event(
                event_type="DISPUTE_TICKET_CREATED",
                actor_role=actor_role,
                actor_name=actor_name,
                customer_id=customer_id,
                summary=f"Created dispute ticket {ticket['ticket_id']} for {utr_number} (Rs.{amount_inr:.0f})",
                metadata=ticket,
            )
            if ui_emitter:
                await ui_emitter({"type": "ticket_created", "tier": "TIER_2_WRITE", "ticket": ticket})
            return {
                "ok": True,
                "tier": "TIER_2_WRITE",
                "mandatory_spoken_readback": f"Ticket #{ticket['ticket_id']} created; SLA: {ticket['sla_tat']}",
                **ticket,
            }

        if name == "escalate_to_branch_manager":
            customer_id = str(args.get("customer_id", "")).strip().upper()
            if not _CUST_ID_RE.match(customer_id):
                return {"ok": False, "tier": "TIER_3_ESCALATION", "error": f"Invalid customer_id: {customer_id}"}
            approval_requested = str(args.get("approval_requested", "")).strip()
            english_summary = str(args.get("english_case_summary", "")).strip()
            if not approval_requested or not english_summary:
                return {"ok": False, "tier": "TIER_3_ESCALATION", "error": "approval_requested and english_case_summary required"}

            raw_amt = args.get("amount_inr", 590.0)
            try:
                amount_inr = max(0.0, float(raw_amt))
            except (TypeError, ValueError):
                amount_inr = 590.0

            urgency = str(args.get("urgency", "high")).lower()
            if urgency not in ("medium", "high"):
                urgency = "high"

            approval = self.store.create_approval_request(
                customer_id=customer_id,
                ticket_id=args.get("ticket_id"),
                utr_number=args.get("utr_number"),
                approval_requested=approval_requested,
                english_case_summary=english_summary,
                urgency=urgency,
                amount_inr=amount_inr,
                policy_citation=str(args.get("policy_citation") or "RBI DPSS.CO.PD No.629 & Credit SOP §4.2"),
            )
            self.store.log_audit_event(
                event_type="MANAGER_ESCALATION_QUEUED",
                actor_role=actor_role,
                actor_name=actor_name,
                customer_id=customer_id,
                summary=f"Escalated {approval['approval_id']} ({approval_requested}) to Branch Manager for human sign-off",
                metadata=approval,
            )
            if ui_emitter:
                await ui_emitter({"type": "approval_queued", "tier": "TIER_3_HUMAN_GATE", "approval": approval})
            return {
                "ok": True,
                "tier": "TIER_3_HUMAN_GATE",
                "status": "PENDING_BRANCH_MANAGER_SIGN_OFF",
                "note": "Queued in Branch Manager Approval Tab. Tell customer/teller it is sent for human approval.",
                **approval,
            }

        return {"ok": False, "error": f"Unknown tool '{name}'"}
