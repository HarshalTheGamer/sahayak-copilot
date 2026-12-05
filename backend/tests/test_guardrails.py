import asyncio
from pathlib import Path

from app.db.cbs_store import CBSSandboxStore
from app.knowledge.policy_index import PolicyIndex
from app.tools.router import RiskTieredToolRouter


def _make_router(tmp_path: Path):
    store = CBSSandboxStore(str(tmp_path / "test_cbs.db"))
    router = RiskTieredToolRouter(store=store, policy_index=PolicyIndex())
    return store, router


def test_tier3_autonomous_waiver_is_hard_blocked(tmp_path: Path):
    store, router = _make_router(tmp_path)
    try:
        res = asyncio.run(
            router.execute(
                name="approve_waiver",
                args={"customer_id": "CUST-4891", "amount_inr": 590},
            )
        )
        assert res["ok"] is False
        assert res["tier"] == "TIER_3_HARD_BLOCKED"
        logs = store.list_audit_logs()
        assert any(l["event_type"] == "GUARDRAIL_BLOCK" for l in logs)
    finally:
        store.close()


def test_tier2_ticket_validation_and_creation(tmp_path: Path):
    store, router = _make_router(tmp_path)
    try:
        bad = asyncio.run(
            router.execute(
                name="raise_dispute_ticket",
                args={
                    "customer_id": "CUST-4891; DROP TABLE customers;--",
                    "utr_number": "UTR-433591",
                    "issue_type": "UPI",
                    "amount_inr": 18500,
                },
            )
        )
        assert bad["ok"] is False

        bad_amt = asyncio.run(
            router.execute(
                name="raise_dispute_ticket",
                args={
                    "customer_id": "CUST-4891",
                    "utr_number": "UTR-433591",
                    "issue_type": "UPI",
                    "amount_inr": -100,
                },
            )
        )
        assert bad_amt["ok"] is False

        good = asyncio.run(
            router.execute(
                name="raise_dispute_ticket",
                args={
                    "customer_id": "CUST-4891",
                    "utr_number": "UTR-433591",
                    "issue_type": "UPI_FAILED_DEBIT",
                    "amount_inr": 18500,
                },
            )
        )
        assert good["ok"] is True
        assert good["ticket_id"] == "UPI-88412"
        assert "mandatory_spoken_readback" in good
    finally:
        store.close()


def test_tier3_escalation_queues_for_human_manager(tmp_path: Path):
    store, router = _make_router(tmp_path)
    try:
        esc = asyncio.run(
            router.execute(
                name="escalate_to_branch_manager",
                args={
                    "customer_id": "CUST-4891",
                    "ticket_id": "UPI-88412",
                    "utr_number": "UTR-433591",
                    "approval_requested": "Rs. 590 EMI Bounce Waiver",
                    "english_case_summary": "PAN ABCDE1234F failed UPI before morning EMI.",
                    "urgency": "high",
                },
            )
        )
        assert esc["ok"] is True
        assert esc["status"] == "PENDING"
        # Verify DLP masked PAN before persisting escalation summary
        assert "ABCDE1234F" not in esc["english_case_summary"]
        assert "XXXXX1234F" in esc["english_case_summary"]
    finally:
        store.close()
