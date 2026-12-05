import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from app.security.dlp import redact_pii, sanitize_payload


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class CBSSandboxStore:
    """Thread-safe SQLite WAL Core Banking Sandbox for accounts, UTRs, tickets, approvals & insights."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute("PRAGMA foreign_keys=ON;")
            self._init_schema()
            self._seed_if_empty()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS customers (
                customer_id TEXT PRIMARY KEY,
                token_no TEXT NOT NULL,
                full_name TEXT NOT NULL,
                phone_masked TEXT NOT NULL,
                branch TEXT NOT NULL,
                preferred_lang TEXT NOT NULL,
                account_masked TEXT NOT NULL,
                account_type TEXT NOT NULL,
                balance_inr REAL NOT NULL,
                kyc_status TEXT NOT NULL,
                next_emi_amount REAL DEFAULT 0,
                next_emi_due TEXT,
                gold_loan_id TEXT,
                gold_ltv_pct REAL,
                issue_hint TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS transactions (
                utr_number TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                channel TEXT NOT NULL,
                amount_inr REAL NOT NULL,
                merchant_or_payee TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                tat_deadline TEXT NOT NULL,
                FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
            );

            CREATE TABLE IF NOT EXISTS dispute_tickets (
                ticket_id TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                utr_number TEXT NOT NULL,
                issue_type TEXT NOT NULL,
                amount_inr REAL NOT NULL,
                status TEXT NOT NULL,
                sla_tat TEXT NOT NULL,
                created_by_role TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
            );

            CREATE TABLE IF NOT EXISTS approval_requests (
                approval_id TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                customer_name TEXT NOT NULL,
                ticket_id TEXT,
                utr_number TEXT,
                approval_requested TEXT NOT NULL,
                amount_inr REAL DEFAULT 0,
                policy_citation TEXT NOT NULL,
                english_case_summary TEXT NOT NULL,
                urgency TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'PENDING',
                requested_at TEXT NOT NULL,
                decided_by TEXT,
                decided_at TEXT,
                decision_note TEXT
            );

            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                actor_role TEXT NOT NULL,
                actor_name TEXT NOT NULL,
                customer_id TEXT,
                summary_redacted TEXT NOT NULL,
                metadata_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS branch_insights (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                branch TEXT NOT NULL,
                cluster_tag TEXT NOT NULL,
                language TEXT NOT NULL,
                sentiment_peak INTEGER NOT NULL,
                summary_text TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        self._conn.commit()

    def _seed_if_empty(self) -> None:
        count = self._conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
        if count > 0:
            return

        customers = [
            (
                "CUST-4891", "T-042", "Ramesh Patil", "+91-XXXXXX4310",
                "Nashik Main (MH)", "Marathi-EN / Hinglish", "****7821", "Savings + Micro-Loan",
                4200.0, "VERIFIED", 12400.0, "Tomorrow 09:00 AM", None, None,
                "Failed Rs.18,500 UPI debit before tomorrow 9 AM EMI auto-debit"
            ),
            (
                "CUST-5102", "T-043", "Sunita Sharma", "+91-XXXXXX8821",
                "Indore Vijay Nagar (MP)", "Hindi / Hinglish", "****3194", "Savings + Gold Loan",
                11850.0, "VERIFIED", 8200.0, "12th of Month", "GL-2094", 77.4,
                "Gold loan renewal blocked: 30-day IBJA average pushed LTV to 77.4% (>75% cap)"
            ),
            (
                "CUST-6219", "T-044", "Karthik Subramanian", "+91-XXXXXX9904",
                "Coimbatore RS Puram (TN)", "Tanglish / Tamil-EN", "****3390", "Salary Savings",
                46500.0, "FROZEN_REKYC", 0.0, None, None, None,
                "Salary account partial KYC freeze; monthly salary credit held pending OVD/V-CIP"
            ),
            (
                "CUST-7045", "T-045", "Meenakshi Iyer", "+91-XXXXXX2198",
                "Coimbatore RS Puram (TN)", "Tamil-EN / English", "****9042", "Senior Citizen FD",
                215000.0, "VERIFIED", 0.0, None, None, None,
                "Senior citizen requesting premature FD closure for hospital emergency (penalty waiver)"
            ),
            (
                "CUST-8310", "T-046", "Vikram Deshmukh", "+91-XXXXXX7712",
                "Pimpri-Chinchwad (MH)", "Marathi / Hinglish", "****6610", "Savings + JLG",
                1900.0, "VERIFIED", 3400.0, "10th of Month", None, None,
                "IMPS transfer of Rs.9,200 debited yesterday, beneficiary not credited"
            ),
        ]
        self._conn.executemany(
            """
            INSERT INTO customers (
                customer_id, token_no, full_name, phone_masked, branch,
                preferred_lang, account_masked, account_type, balance_inr, kyc_status,
                next_emi_amount, next_emi_due, gold_loan_id, gold_ltv_pct, issue_hint
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            customers,
        )

        txns = [
            (
                "UTR-433591", "CUST-4891", "UPI-P2M", 18500.0,
                "Shree Ganesh Agro Traders", "PENDING_REVERSAL",
                "Yesterday 18:42 IST", "Tomorrow 10:00 AM (T+1)"
            ),
            (
                "UTR-431004", "CUST-4891", "UPI-P2P", 1200.0,
                "Suresh Kirana", "SUCCESS",
                "3 days ago", "Settled"
            ),
            (
                "UTR-882190", "CUST-5102", "GOLD-INT", 6400.0,
                "Gold Loan GL-2094 Interest", "DUE",
                "Today", "Immediate on Renewal"
            ),
            (
                "UTR-773201", "CUST-6219", "NEFT-SAL", 38500.0,
                "TexSpin Engineering Pvt Ltd", "ON_HOLD_KYC",
                "Today 09:15 IST", "4 hrs post Re-KYC"
            ),
            (
                "UTR-994102", "CUST-8310", "IMPS-P2P", 9200.0,
                "Prakash Auto Parts", "PENDING_REVERSAL",
                "Yesterday 16:10 IST", "Tomorrow (T+1)"
            ),
        ]
        self._conn.executemany(
            """
            INSERT INTO transactions (
                utr_number, customer_id, channel, amount_inr, merchant_or_payee,
                status, created_at, tat_deadline
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            txns,
        )

        insights = [
            (
                "Nashik Main (MH)", "UPI_BEFORE_EMI", "Marathi-EN / Hinglish", 84,
                "2 prior walk-ins today had failed UPI debits causing anxiety ahead of morning NACH EMI debits.",
                _now_iso(),
            ),
            (
                "Indore Vijay Nagar (MP)", "GOLD_LTV_REVAL", "Hindi / Hinglish", 72,
                "IBJA 30-day gold average dip triggered 75% LTV cap alerts on 3 bullet gold-loan renewals.",
                _now_iso(),
            ),
        ]
        self._conn.executemany(
            """
            INSERT INTO branch_insights (branch, cluster_tag, language, sentiment_peak, summary_text, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            insights,
        )
        self._conn.commit()

    def list_customers(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM customers ORDER BY token_no ASC"
            ).fetchall()
            result = []
            for r in rows:
                item = dict(r)
                txs = self._conn.execute(
                    "SELECT * FROM transactions WHERE customer_id = ? ORDER BY rowid ASC",
                    (item["customer_id"],),
                ).fetchall()
                item["transactions"] = [dict(t) for t in txs]
                result.append(item)
            return result

    def get_customer_account(self, query: str) -> dict[str, Any]:
        q = query.strip().lower()
        with self._lock:
            rows = self._conn.execute("SELECT * FROM customers").fetchall()
            matched = None
            for r in rows:
                if (
                    q in r["full_name"].lower()
                    or q == r["customer_id"].lower()
                    or q == r["token_no"].lower()
                    or q in r["phone_masked"].lower()
                ):
                    matched = dict(r)
                    break
            if not matched:
                # Token-level partial fallback
                for r in rows:
                    parts = [p for p in q.split() if len(p) >= 3]
                    if any(p in r["full_name"].lower() for p in parts):
                        matched = dict(r)
                        break
            if not matched:
                return {"found": False, "query": query, "error": "Customer record not found in branch queue."}

            txs = self._conn.execute(
                "SELECT * FROM transactions WHERE customer_id = ?",
                (matched["customer_id"],),
            ).fetchall()
            tickets = self._conn.execute(
                "SELECT * FROM dispute_tickets WHERE customer_id = ? ORDER BY rowid DESC",
                (matched["customer_id"],),
            ).fetchall()
            matched["transactions"] = [dict(t) for t in txs]
            matched["tickets"] = [dict(tk) for tk in tickets]
            matched["found"] = True
            return matched

    def create_dispute_ticket(
        self,
        *,
        customer_id: str,
        utr_number: str,
        issue_type: str,
        amount_inr: float,
        created_by_role: str = "teller",
    ) -> dict[str, Any]:
        with self._lock:
            cust = self._conn.execute(
                "SELECT customer_id, full_name FROM customers WHERE customer_id = ?",
                (customer_id,),
            ).fetchone()
            if not cust:
                raise ValueError(f"Unknown customer_id: {customer_id}")

            # Reuse existing open ticket for same UTR to prevent duplicate tickets
            existing = self._conn.execute(
                "SELECT * FROM dispute_tickets WHERE customer_id = ? AND utr_number = ?",
                (customer_id, utr_number),
            ).fetchone()
            if existing:
                d = dict(existing)
                d["already_existed"] = True
                return d

            tx_row = self._conn.execute(
                "SELECT utr_number, status FROM transactions WHERE customer_id = ? AND utr_number = ?",
                (customer_id, utr_number),
            ).fetchone()
            verified_in_cbs = tx_row is not None

            short_num = 88412 if utr_number == "UTR-433591" else int(uuid.uuid4().int % 89999 + 10000)
            ticket_id = f"UPI-{short_num}" if "upi" in issue_type.lower() or "upi" in utr_number.lower() or utr_number.startswith("UTR-") else f"CBS-{short_num}"
            sla_tat = "T+1 working day auto-reversal (Rs. 100/day penalty post-T+1)"
            now = _now_iso()
            self._conn.execute(
                """
                INSERT INTO dispute_tickets (
                    ticket_id, customer_id, utr_number, issue_type, amount_inr,
                    status, sla_tat, created_by_role, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (ticket_id, customer_id, utr_number, issue_type, amount_inr, "OPEN_DISPUTE", sla_tat, created_by_role, now),
            )
            self._conn.commit()
            return {
                "ticket_id": ticket_id,
                "customer_id": customer_id,
                "customer_name": cust["full_name"],
                "utr_number": utr_number,
                "verified_in_cbs": verified_in_cbs,
                "issue_type": issue_type,
                "amount_inr": amount_inr,
                "status": "OPEN_DISPUTE",
                "sla_tat": sla_tat,
                "created_at": now,
                "already_existed": False,
            }

    def list_tickets(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT dt.*, c.full_name AS customer_name
                FROM dispute_tickets dt
                JOIN customers c ON dt.customer_id = c.customer_id
                ORDER BY dt.rowid DESC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def create_approval_request(
        self,
        *,
        customer_id: str,
        ticket_id: Optional[str],
        utr_number: Optional[str],
        approval_requested: str,
        english_case_summary: str,
        urgency: str = "high",
        amount_inr: float = 590.0,
        policy_citation: str = "RBI DPSS.CO.PD No.629 & Credit SOP §4.2",
    ) -> dict[str, Any]:
        with self._lock:
            cust = self._conn.execute(
                "SELECT full_name FROM customers WHERE customer_id = ?",
                (customer_id,),
            ).fetchone()
            customer_name = cust["full_name"] if cust else customer_id
            approval_id = f"APR-{uuid.uuid4().hex[:6].upper()}"
            now = _now_iso()
            safe_summary = redact_pii(english_case_summary)
            self._conn.execute(
                """
                INSERT INTO approval_requests (
                    approval_id, customer_id, customer_name, ticket_id, utr_number,
                    approval_requested, amount_inr, policy_citation, english_case_summary,
                    urgency, status, requested_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING', ?)
                """,
                (
                    approval_id, customer_id, customer_name, ticket_id, utr_number,
                    approval_requested, amount_inr, policy_citation, safe_summary, urgency, now,
                ),
            )
            self._conn.commit()
            row = self._conn.execute(
                "SELECT * FROM approval_requests WHERE approval_id = ?", (approval_id,)
            ).fetchone()
            return dict(row)

    def list_approvals(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM approval_requests ORDER BY rowid DESC"
            ).fetchall()
            return [dict(r) for r in rows]

    def decide_approval(
        self,
        *,
        approval_id: str,
        decision: str,
        decided_by: str,
        decision_note: str = "",
    ) -> dict[str, Any]:
        if decision not in ("APPROVED", "REJECTED"):
            raise ValueError("Decision must be APPROVED or REJECTED")
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM approval_requests WHERE approval_id = ?", (approval_id,)
            ).fetchone()
            if not row:
                raise KeyError(f"Approval request {approval_id} not found")
            if row["status"] != "PENDING":
                raise ValueError(f"Approval {approval_id} already {row['status']}")

            now = _now_iso()
            safe_note = redact_pii(decision_note)
            self._conn.execute(
                """
                UPDATE approval_requests
                SET status = ?, decided_by = ?, decided_at = ?, decision_note = ?
                WHERE approval_id = ?
                """,
                (decision, decided_by, now, safe_note, approval_id),
            )
            self._conn.commit()
            updated = self._conn.execute(
                "SELECT * FROM approval_requests WHERE approval_id = ?", (approval_id,)
            ).fetchone()
            return dict(updated)

    def log_audit_event(
        self,
        *,
        event_type: str,
        actor_role: str,
        actor_name: str,
        summary: str,
        customer_id: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        safe_summary = redact_pii(summary)
        safe_meta = sanitize_payload(metadata or {})
        now = _now_iso()
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO audit_logs (
                    event_type, actor_role, actor_name, customer_id,
                    summary_redacted, metadata_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (event_type, actor_role, actor_name, customer_id, safe_summary, json.dumps(safe_meta), now),
            )
            self._conn.commit()
            return {
                "id": cur.lastrowid,
                "event_type": event_type,
                "actor_role": actor_role,
                "actor_name": actor_name,
                "customer_id": customer_id,
                "summary_redacted": safe_summary,
                "metadata": safe_meta,
                "created_at": now,
            }

    def list_audit_logs(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["metadata"] = json.loads(d.pop("metadata_json", "{}"))
                out.append(d)
            return out

    def add_branch_insight(
        self,
        *,
        branch: str,
        cluster_tag: str,
        language: str,
        sentiment_peak: int,
        summary_text: str,
    ) -> dict[str, Any]:
        safe_text = redact_pii(summary_text)
        now = _now_iso()
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO branch_insights (branch, cluster_tag, language, sentiment_peak, summary_text, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (branch, cluster_tag, language, sentiment_peak, safe_text, now),
            )
            self._conn.commit()
            return {
                "id": cur.lastrowid,
                "branch": branch,
                "cluster_tag": cluster_tag,
                "language": language,
                "sentiment_peak": sentiment_peak,
                "summary_text": safe_text,
                "created_at": now,
            }

    def list_insights(self) -> dict[str, Any]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM branch_insights ORDER BY id DESC LIMIT 30"
            ).fetchall()
            clusters = self._conn.execute(
                """
                SELECT cluster_tag, branch, COUNT(*) AS case_count, MAX(sentiment_peak) AS max_sentiment
                FROM branch_insights
                GROUP BY cluster_tag, branch
                ORDER BY case_count DESC
                """
            ).fetchall()
            return {
                "items": [dict(r) for r in rows],
                "clusters": [dict(c) for c in clusters],
            }
