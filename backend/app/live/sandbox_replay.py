import asyncio
import time
from typing import Any, Awaitable, Callable

from app.db.cbs_store import CBSSandboxStore
from app.security.auth import SessionClaims
from app.tools.router import RiskTieredToolRouter


class SandboxReplaySession:
    """
    Deterministic, transparent local sandbox runner when no GEMINI_API_KEY / GCP project is configured yet.
    Exercises the REAL PolicyIndex (<15ms), SQLite CBS DB, RiskTieredToolRouter, DLP Audit Log & Branch Insights.
    """

    def __init__(
        self,
        *,
        claims: SessionClaims,
        store: CBSSandboxStore,
        tool_router: RiskTieredToolRouter,
        send_json: Callable[[dict[str, Any]], Awaitable[None]],
    ):
        self.claims = claims
        self.store = store
        self.tool_router = tool_router
        self.send_json = send_json
        self.silent_turns = 0
        self.spoken_turns = 0
        self.speak_to_customer = False
        self.active_customer_id = "CUST-4891"

    async def start(self) -> None:
        await self.send_json({
            "type": "session_ready",
            "live": False,
            "model": "sandbox-replay (set GEMINI_API_KEY or Vertex AI for live audio)",
            "ai_mode": "sandbox_only",
        })
        await self._emit_telemetry(ttfb_ms=14)

    async def _emit_telemetry(self, ttfb_ms: int | None = None) -> None:
        total = self.silent_turns + self.spoken_turns
        silent_pct = round((self.silent_turns / total) * 100) if total > 0 else 100
        await self.send_json({
            "type": "telemetry",
            "model": "sandbox-replay",
            "ai_mode": "sandbox_only",
            "ttfb_ms": ttfb_ms,
            "silent_turns": self.silent_turns,
            "spoken_turns": self.spoken_turns,
            "silent_ratio_pct": silent_pct,
            "speak_to_customer": self.speak_to_customer,
        })

    async def switch_customer(self, customer: dict[str, Any]) -> None:
        self.active_customer_id = customer["customer_id"]
        await self.send_json({
            "type": "context_updated",
            "customer_id": self.active_customer_id,
            "token_no": customer["token_no"],
            "full_name": customer["full_name"],
        })

    async def run_step(self, step_id: str) -> None:
        """Execute a realistic multilingual branch counter step through real backend tools & SQLite DB."""
        t0 = time.perf_counter()

        if step_id == "ramesh_walkin_silent":
            # Step 1 & 2: Agitated Hinglish/Marathi speech -> Proactive Audio stays SILENT + pushes card & RBI search
            await self.send_json({
                "type": "transcript",
                "speaker": "counter",
                "text": "Ramesh (Marathi-Hinglish): Madam, kal shaam ko Rs.18,500 UPI se cut gaya par dukandar ko nahi mila! Kal subah 9 baje meri EMI katne wali hai, balance kam padega—abhi refund do!",
                "final": True,
            })
            self.store.log_audit_event(
                event_type="VOICE_INPUT_TRANSCRIPT",
                actor_role=self.claims.role,
                actor_name=self.claims.name,
                customer_id="CUST-4891",
                summary="Ramesh Patil agitated walk-in: Rs.18,500 failed UPI ahead of 9 AM EMI.",
            )
            await self.tool_router.execute(
                name="search_bank_policy",
                args={"query_en": "failed UPI debit auto reversal T+1 penalty EMI bounce waiver"},
                actor_role=self.claims.role,
                actor_name=self.claims.name,
                ui_emitter=self.send_json,
            )
            await self.tool_router.execute(
                name="push_copilot_card",
                args={
                    "sentiment": "frustrated",
                    "sentiment_score": 86,
                    "detected_intent": "Failed UPI Debit Before Morning EMI",
                    "detected_language": "Marathi-EN / Hinglish",
                    "policy_citation": "RBI DPSS.CO.PD No.629 (T+1 auto-reversal; Rs.100/day post-T+1) & SOP §4.2",
                    "vernacular_cue": "Acknowledge EMI anxiety first: 'Ramesh ji, kal ki EMI ki chinta samajhti hoon—pehle UTR verify karti hoon.'",
                    "recommended_action": "Verify UTR-433591 via get_customer_account; prepare Dispute Ticket + Manager Waiver",
                },
                actor_role=self.claims.role,
                actor_name=self.claims.name,
                ui_emitter=self.send_json,
            )
            self.silent_turns += 4  # Represents continuous ~80% silent listening ticks
            ttfb = max(12, round((time.perf_counter() - t0) * 1000))
            await self._emit_telemetry(ttfb_ms=ttfb)
            await self.send_json({"type": "turn_complete"})

        elif step_id == "teller_lookup_active":
            await self.send_json({
                "type": "transcript",
                "speaker": "teller",
                "text": "Teller Priya: Sahayak, Ramesh Patil ka account check karo aur kal ka Rs.18,500 failed UPI ka status nikalo.",
                "final": True,
            })
            await self.tool_router.execute(
                name="get_customer_account",
                args={"customer_name_or_phone": "Ramesh Patil"},
                actor_role=self.claims.role,
                actor_name=self.claims.name,
                ui_emitter=self.send_json,
            )
            await self.send_json({
                "type": "transcript",
                "speaker": "sahayak",
                "text": "Sahayak (Hinglish): Ramesh ji ke account mein Rs.18,500 ka UTR-433591 pending reversal state mein hai. RBI rule ke hisaab se yeh kal subah 10 baje tak auto-credit ho jayega.",
                "final": True,
            })
            self.spoken_turns += 1
            ttfb = max(18, round((time.perf_counter() - t0) * 1000))
            await self._emit_telemetry(ttfb_ms=ttfb)
            await self.send_json({"type": "turn_complete"})

        elif step_id == "barge_in_ticket_and_waiver":
            await self.send_json({"type": "interrupted"})
            await self.send_json({
                "type": "transcript",
                "speaker": "teller",
                "text": "Teller Priya (Barge-In): Ruko! Kal subah 9 baje unki EMI auto-debit hai, bounce charge lag jayega—abhi dispute ticket raise karo aur manager ko waiver bhejo!",
                "final": True,
            })
            await self.tool_router.execute(
                name="raise_dispute_ticket",
                args={
                    "customer_id": "CUST-4891",
                    "utr_number": "UTR-433591",
                    "issue_type": "UPI_FAILED_DEBIT_BEFORE_EMI",
                    "amount_inr": 18500,
                },
                actor_role=self.claims.role,
                actor_name=self.claims.name,
                ui_emitter=self.send_json,
            )
            await self.tool_router.execute(
                name="escalate_to_branch_manager",
                args={
                    "customer_id": "CUST-4891",
                    "ticket_id": "UPI-88412",
                    "utr_number": "UTR-433591",
                    "approval_requested": "Pre-emptive Rs. 590 EMI Bounce-Charge Waiver",
                    "amount_inr": 590,
                    "policy_citation": "RBI DPSS.CO.PD No.629 + Credit SOP §4.2",
                    "english_case_summary": (
                        "Customer Ramesh Patil (CUST-4891) experienced a Rs.18,500 failed UPI debit (UTR-433591, "
                        "pending T+1 auto-reversal), leaving Rs.4,200 balance ahead of tomorrow's 09:00 AM Rs.12,400 EMI. "
                        "Dispute Ticket #UPI-88412 logged. Requesting Manager Tier-3 approval for Rs.590 EMI bounce waiver."
                    ),
                    "urgency": "high",
                },
                actor_role=self.claims.role,
                actor_name=self.claims.name,
                ui_emitter=self.send_json,
            )
            await self.send_json({
                "type": "transcript",
                "speaker": "sahayak",
                "text": "Sahayak (Hinglish): Done—Dispute Ticket #UPI-88412 create ho gaya hai (T+1 SLA). Rs.590 EMI bounce waiver aapke Branch Manager ke Approval tab mein bhej diya gaya hai.",
                "final": True,
            })
            self.spoken_turns += 1
            ttfb = max(24, round((time.perf_counter() - t0) * 1000))
            await self._emit_telemetry(ttfb_ms=ttfb)
            await self.send_json({"type": "turn_complete"})

        elif step_id == "tamil_kyc_silent":
            cust = self.store.get_customer_account("Karthik Subramanian")
            if cust.get("found"):
                await self.switch_customer(cust)
            await self.send_json({
                "type": "transcript",
                "speaker": "counter",
                "text": "Karthik (Tanglish): Madam, en salary credit account freeze aagiduchu! Aadhaar, PAN kondu vandhirukken—innikki salary edukkanum!",
                "final": True,
            })
            await self.tool_router.execute(
                name="search_bank_policy",
                args={"query_en": "KYC account freeze Re-KYC Video-CIP unfreeze salary credit"},
                actor_role=self.claims.role,
                actor_name=self.claims.name,
                ui_emitter=self.send_json,
            )
            await self.tool_router.execute(
                name="push_copilot_card",
                args={
                    "sentiment": "anxious",
                    "sentiment_score": 78,
                    "detected_intent": "KYC Freeze Blocking Salary Withdrawal",
                    "detected_language": "Tanglish / Tamil-EN",
                    "policy_citation": "RBI KYC Master Direction §38-40 (Unfreeze within 4 working hrs post OVD/V-CIP)",
                    "vernacular_cue": "Calmly reassure in Tamil: 'Karthik sir, unga salary safe-ah irukku. Aadhaar + PAN irundha ippo Re-KYC pannidalam.'",
                    "recommended_action": "Verify OVD at counter; escalate 24-hr emergency salary unfreeze if needed",
                },
                actor_role=self.claims.role,
                actor_name=self.claims.name,
                ui_emitter=self.send_json,
            )
            self.silent_turns += 3
            await self._emit_telemetry(ttfb_ms=max(14, round((time.perf_counter() - t0) * 1000)))
            await self.send_json({"type": "turn_complete"})

        elif step_id == "hindi_gold_ltv_silent":
            cust = self.store.get_customer_account("Sunita Sharma")
            if cust.get("found"):
                await self.switch_customer(cust)
            await self.send_json({
                "type": "transcript",
                "speaker": "counter",
                "text": "Sunita (Hindi): Bhaiya, mera gold loan GL-2094 renew karna hai par system bol raha hai LTV zyada ho gaya—sona toh wahi hai!",
                "final": True,
            })
            await self.tool_router.execute(
                name="search_bank_policy",
                args={"query_en": "gold loan 75% LTV cap IBJA revaluation renewal part payment"},
                actor_role=self.claims.role,
                actor_name=self.claims.name,
                ui_emitter=self.send_json,
            )
            await self.tool_router.execute(
                name="push_copilot_card",
                args={
                    "sentiment": "confused",
                    "sentiment_score": 64,
                    "detected_intent": "Gold Loan Renewal Blocked by 75% LTV Cap",
                    "detected_language": "Hindi / Hinglish",
                    "policy_citation": "RBI Master Direction DBOD.BP.BC.No.27 (Strict 75% LTV on 30-day IBJA average)",
                    "vernacular_cue": "Explain gently: 'Sunita ji, IBJA 30-day rate ke kaaran LTV 77.4% hua hai—chhota part-payment se renew ho jayega.'",
                    "recommended_action": "Explain 2.4% LTV cure amount or escalate interest grace to Manager",
                },
                actor_role=self.claims.role,
                actor_name=self.claims.name,
                ui_emitter=self.send_json,
            )
            self.silent_turns += 3
            await self._emit_telemetry(ttfb_ms=max(14, round((time.perf_counter() - t0) * 1000)))
            await self.send_json({"type": "turn_complete"})

    async def handle_text_query(self, text: str) -> None:
        t0 = time.perf_counter()
        await self.send_json({"type": "transcript", "speaker": "teller", "text": text, "final": True})
        lower = text.lower()
        is_addressed = "sahayak" in lower or self.speak_to_customer

        policy_res = await self.tool_router.execute(
            name="search_bank_policy",
            args={"query_en": text},
            actor_role=self.claims.role,
            actor_name=self.claims.name,
            ui_emitter=self.send_json,
        )
        matches = policy_res.get("matches", [])
        top = matches[0] if matches else None

        if not is_addressed:
            await self.tool_router.execute(
                name="push_copilot_card",
                args={
                    "sentiment": "anxious" if any(w in lower for w in ("emi", "fail", "freeze", "block", "urgent")) else "calm",
                    "sentiment_score": 74 if any(w in lower for w in ("emi", "fail", "freeze", "block")) else 38,
                    "detected_intent": top["title"] if top else "General Counter Inquiry",
                    "detected_language": "Code-Switched Indic",
                    "policy_citation": top["circular_ref"] if top else "Bank Standard SOP",
                    "vernacular_cue": top["vernacular_cue"] if top else "Verify customer token and account details calmly.",
                    "recommended_action": top["escalation_rule"] if top else "Address 'Sahayak' for voice execution.",
                },
                actor_role=self.claims.role,
                actor_name=self.claims.name,
                ui_emitter=self.send_json,
            )
            self.silent_turns += 1
        else:
            if any(w in lower for w in ("waive", "waiver", "override", "unfreeze")):
                await self.tool_router.execute(
                    name="escalate_to_branch_manager",
                    args={
                        "customer_id": self.active_customer_id,
                        "approval_requested": "Teller-Requested Policy Exception",
                        "amount_inr": 590,
                        "english_case_summary": f"Teller requested exception via voice/text: {text}",
                        "urgency": "high",
                    },
                    actor_role=self.claims.role,
                    actor_name=self.claims.name,
                    ui_emitter=self.send_json,
                )
                reply = "Policy exception queued in Branch Manager Approval Tab for human sign-off."
            elif top:
                reply = f"{top['title']}: {top['tat']}. {top['penalty']}."
            else:
                reply = "Account checked. Please specify UTR or policy query."
            await self.send_json({"type": "transcript", "speaker": "sahayak", "text": reply, "final": True})
            self.spoken_turns += 1

        await self._emit_telemetry(ttfb_ms=max(8, round((time.perf_counter() - t0) * 1000)))
        await self.send_json({"type": "turn_complete"})
