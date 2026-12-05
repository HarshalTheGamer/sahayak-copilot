import React, { useState } from "react";
import { BookOpen, Database, Search, Ticket, Users } from "lucide-react";
import { CustomerProfile, DisputeTicket, PolicyMatch } from "../types";

interface CbsPoliciesViewProps {
  customers: CustomerProfile[];
  activeCustomerId: string;
  policyMatches: PolicyMatch[];
  policyLatencyMs: number | null;
  tickets: DisputeTicket[];
  onSelectCustomer: (cust: CustomerProfile) => void;
  onManualPolicySearch: (query: string) => void;
}

export const CbsPoliciesView: React.FC<CbsPoliciesViewProps> = ({
  customers,
  activeCustomerId,
  policyMatches,
  policyLatencyMs,
  tickets,
  onSelectCustomer,
  onManualPolicySearch,
}) => {
  const [searchText, setSearchText] = useState("");
  const activeCustomer = customers.find((c) => c.customer_id === activeCustomerId) || null;

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    if (searchText.trim().length >= 2) {
      onManualPolicySearch(searchText.trim());
    }
  };

  return (
    <div className="cbs-grid">
      {/* Column 1: Walk-in Token Queue */}
      <section className="panel">
        <div className="panel-header">
          <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <Users size={15} /> Branch Token Queue
          </span>
          <span style={{ fontSize: 11, color: "#64748b" }}>5 Seeded Profiles</span>
        </div>
        <div className="panel-body">
          <div style={{ fontSize: 12, color: "#475569", lineHeight: 1.4 }}>
            Select a customer to inspect their CBS account and update the live Gemini session via{" "}
            <code>ContextUpdate</code>:
          </div>
          {customers.map((c) => {
            const active = c.customer_id === activeCustomerId;
            return (
              <button
                key={c.customer_id}
                onClick={() => onSelectCustomer(c)}
                style={{
                  textAlign: "left",
                  padding: "9px 11px",
                  borderRadius: 9,
                  border: active ? "2px solid #2563eb" : "1px solid #cbd5e1",
                  background: active ? "#eff6ff" : "#fff",
                  cursor: "pointer",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 3 }}>
                  <strong style={{ fontSize: 12.5, color: "#002553" }}>
                    #{c.token_no} • {c.full_name}
                  </strong>
                  <span
                    style={{
                      fontSize: 10.5,
                      fontWeight: 700,
                      padding: "1px 6px",
                      borderRadius: 6,
                      background: c.kyc_status === "FROZEN_REKYC" ? "#fee2e2" : "#e0f2fe",
                      color: c.kyc_status === "FROZEN_REKYC" ? "#b91c1c" : "#0369a1",
                    }}
                  >
                    {c.preferred_lang.split("/")[0].trim()}
                  </span>
                </div>
                <div style={{ fontSize: 11, color: "#475569" }}>
                  {c.branch} • {c.account_masked}
                </div>
                <div style={{ fontSize: 11.5, color: "#334155", marginTop: 4 }}>{c.issue_hint}</div>
              </button>
            );
          })}
        </div>
      </section>

      {/* Column 2: Customer Account, UTRs & Dispute Tickets */}
      <section className="panel">
        <div className="panel-header">
          <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <Database size={15} /> Core Banking Sandbox
          </span>
          <span style={{ fontSize: 11, color: "#64748b" }}>SQLite WAL</span>
        </div>
        <div className="panel-body">
          {activeCustomer && (
            <div
              style={{
                padding: "11px 12px",
                borderRadius: 10,
                background: "#f8fafc",
                border: "1px solid #cbd5e1",
              }}
            >
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  marginBottom: 8,
                }}
              >
                <strong style={{ color: "#002553", fontSize: 13.5 }}>
                  {activeCustomer.full_name} ({activeCustomer.customer_id})
                </strong>
                <span
                  style={{
                    fontSize: 10.5,
                    fontWeight: 700,
                    padding: "2px 7px",
                    borderRadius: 6,
                    background: activeCustomer.kyc_status === "VERIFIED" ? "#dcfce7" : "#fee2e2",
                    color: activeCustomer.kyc_status === "VERIFIED" ? "#15803d" : "#b91c1c",
                  }}
                >
                  KYC: {activeCustomer.kyc_status}
                </span>
              </div>
              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "1fr 1fr",
                  gap: 6,
                  fontSize: 12,
                  marginBottom: 8,
                }}
              >
                <div>
                  <strong>Account:</strong> {activeCustomer.account_masked}
                </div>
                <div>
                  <strong>Balance:</strong> ₹{activeCustomer.balance_inr.toLocaleString("en-IN")}
                </div>
                <div>
                  <strong>Next EMI:</strong>{" "}
                  {activeCustomer.next_emi_amount > 0
                    ? `₹${activeCustomer.next_emi_amount.toLocaleString("en-IN")} (${activeCustomer.next_emi_due})`
                    : "None"}
                </div>
                <div>
                  <strong>Gold Loan:</strong>{" "}
                  {activeCustomer.gold_loan_id
                    ? `${activeCustomer.gold_loan_id} (${activeCustomer.gold_ltv_pct}% LTV)`
                    : "None"}
                </div>
              </div>
              <div style={{ fontSize: 11.5, fontWeight: 700, color: "#475569", marginBottom: 4 }}>
                Recent Transactions
              </div>
              {activeCustomer.transactions.map((tx) => (
                <div
                  key={tx.utr_number}
                  style={{
                    padding: "6px 8px",
                    borderRadius: 7,
                    background: "#fff",
                    border: "1px solid #e2e8f0",
                    fontSize: 11.5,
                    marginTop: 4,
                    display: "flex",
                    justifyContent: "space-between",
                  }}
                >
                  <span>
                    <strong>{tx.utr_number}</strong> • ₹{tx.amount_inr.toLocaleString("en-IN")} (
                    {tx.merchant_or_payee})
                  </span>
                  <span style={{ fontWeight: 700, color: "#b45309" }}>{tx.status}</span>
                </div>
              ))}
            </div>
          )}

          <div>
            <div
              style={{
                fontSize: 12,
                fontWeight: 700,
                color: "#002553",
                display: "flex",
                alignItems: "center",
                gap: 5,
                marginBottom: 6,
              }}
            >
              <Ticket size={14} color="#15803d" /> Dispute Tickets ({tickets.length})
            </div>
            {tickets.length === 0 ? (
              <div style={{ fontSize: 12, color: "#64748b" }}>
                No tickets created yet. Voice commands or the guided walkthrough create live records
                here.
              </div>
            ) : (
              tickets.map((tk) => (
                <div
                  key={tk.ticket_id}
                  style={{
                    padding: "8px 10px",
                    borderRadius: 8,
                    background: "#f0fdf4",
                    border: "1px solid #86efac",
                    fontSize: 12,
                    marginBottom: 6,
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", fontWeight: 700 }}>
                    <span style={{ color: "#15803d" }}>
                      #{tk.ticket_id} • {tk.utr_number}
                    </span>
                    <span>₹{tk.amount_inr.toLocaleString("en-IN")}</span>
                  </div>
                  <div style={{ fontSize: 11.5, color: "#334155", marginTop: 2 }}>
                    {tk.customer_name || tk.customer_id} — {tk.sla_tat}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </section>

      {/* Column 3: Sub-15ms RBI Policy Explorer */}
      <section className="panel">
        <div className="panel-header">
          <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <BookOpen size={15} /> RBI Circular Index (20 Clauses)
          </span>
          <span style={{ fontSize: 11, fontWeight: 700, color: "#15803d" }}>
            {policyLatencyMs !== null ? `${policyLatencyMs} ms` : "<15 ms"}
          </span>
        </div>
        <div className="panel-body">
          <form onSubmit={handleSearch} style={{ display: "flex", gap: 6 }}>
            <input
              type="text"
              value={searchText}
              onChange={(e) => setSearchText(e.target.value)}
              placeholder="Search RBI rules (e.g., UPI T+1, gold LTV, 1930 fraud, FD)..."
              style={{
                flex: 1,
                padding: "7px 10px",
                borderRadius: 8,
                border: "1px solid #cbd5e1",
                fontSize: 12.5,
              }}
            />
            <button type="submit" className="btn btn-teal">
              <Search size={14} /> Search
            </button>
          </form>

          <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
            {["UPI T+1", "EMI bounce waiver", "Gold loan LTV", "KYC freeze", "Fraud 1930"].map(
              (chip) => (
                <button
                  key={chip}
                  className="btn"
                  style={{ fontSize: 11, padding: "4px 8px" }}
                  onClick={() => {
                    setSearchText(chip);
                    onManualPolicySearch(chip);
                  }}
                >
                  {chip}
                </button>
              )
            )}
          </div>

          {policyMatches.length === 0 ? (
            <div style={{ fontSize: 12, color: "#64748b" }}>
              Try a preset chip above to benchmark sub-15ms BM25 + bigram retrieval.
            </div>
          ) : (
            policyMatches.map((p) => (
              <div
                key={p.clause_id}
                style={{
                  padding: "10px 12px",
                  borderRadius: 9,
                  background: "#eff6ff",
                  border: "1px solid #93c5fd",
                }}
              >
                <div style={{ fontSize: 10.5, fontWeight: 700, color: "#002553", marginBottom: 3 }}>
                  {p.circular_ref}
                </div>
                <div style={{ fontWeight: 700, fontSize: 12.5, color: "#0f172a", marginBottom: 4 }}>
                  {p.title}
                </div>
                <div style={{ fontSize: 11.5, color: "#1e293b", lineHeight: 1.45 }}>
                  {p.summary_en}
                </div>
                <div style={{ fontSize: 11, color: "#92400e", marginTop: 5, fontWeight: 600 }}>
                  Teller Cue: {p.vernacular_cue}
                </div>
              </div>
            ))
          )}
        </div>
      </section>
    </div>
  );
};
