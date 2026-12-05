import React, { useState } from "react";
import { CheckCircle2, Lock, ShieldAlert, XCircle } from "lucide-react";
import { ApprovalRequest, RoleType } from "../types";

interface ManagerApprovalPaneProps {
  approvals: ApprovalRequest[];
  role: RoleType;
  rbacError: string | null;
  onDecide: (approvalId: string, decision: "APPROVED" | "REJECTED", note: string) => void;
  onSwitchToManager: () => void;
}

export const ManagerApprovalPane: React.FC<ManagerApprovalPaneProps> = ({
  approvals,
  role,
  rbacError,
  onDecide,
  onSwitchToManager,
}) => {
  const [notes, setNotes] = useState<Record<string, string>>({});

  return (
    <section className="panel" style={{ borderColor: "#7f1d1d" }}>
      <div
        className="panel-header"
        style={{ background: "#4a151b", color: "#fff", borderBottomColor: "#4a151b" }}
      >
        <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
          <ShieldAlert size={15} /> Branch Manager Approval Queue
        </span>
        <span
          style={{
            fontSize: 10.5,
            background: "#fef3c7",
            color: "#92400e",
            padding: "2px 7px",
            borderRadius: 99,
            fontWeight: 700,
          }}
        >
          TIER-3 HARD GATE
        </span>
      </div>

      <div className="panel-body">
        <div
          style={{
            padding: "8px 10px",
            borderRadius: 8,
            background: role === "branch_manager" ? "#f0fdf4" : "#fffbeb",
            border: `1px solid ${role === "branch_manager" ? "#86efac" : "#fcd34d"}`,
            fontSize: 11.5,
            color: "#1e293b",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 8,
          }}
        >
          <span>
            {role === "branch_manager" ? (
              <strong>Authenticated as Branch Manager: Human sign-off unlocked.</strong>
            ) : (
              <>
                <Lock size={12} style={{ verticalAlign: "middle", marginRight: 4 }} />
                <strong>RBAC Locked (Teller Session):</strong> AI & tellers cannot approve waivers.
              </>
            )}
          </span>
          {role !== "branch_manager" && (
            <button
              className="btn btn-crimson"
              onClick={onSwitchToManager}
              style={{ padding: "4px 8px", fontSize: 11 }}
            >
              Manager Sign-In
            </button>
          )}
        </div>

        {rbacError && (
          <div
            style={{
              padding: "7px 10px",
              borderRadius: 8,
              background: "#fef2f2",
              border: "1px solid #ef4444",
              color: "#b91c1c",
              fontSize: 11.5,
              fontWeight: 600,
            }}
          >
            {rbacError}
          </div>
        )}

        {approvals.length === 0 ? (
          <div
            style={{
              padding: 12,
              borderRadius: 9,
              background: "#f8fafc",
              border: "1px dashed #cbd5e1",
              fontSize: 12,
              color: "#64748b",
            }}
          >
            No Tier-3 escalations queued yet. Out-of-policy fee waivers, EMI holds, or KYC overrides
            appear here as structured English Compliance Cards.
          </div>
        ) : (
          approvals.map((apr) => {
            const isPending = apr.status === "PENDING";
            return (
              <div
                key={apr.approval_id}
                style={{
                  padding: "10px 12px",
                  borderRadius: 10,
                  background: "#fff",
                  border: `1.5px solid ${
                    isPending ? "#f59e0b" : apr.status === "APPROVED" ? "#22c55e" : "#ef4444"
                  }`,
                }}
              >
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    marginBottom: 4,
                  }}
                >
                  <span style={{ fontWeight: 700, fontSize: 12, color: "#002553" }}>
                    {apr.approval_id} • {apr.customer_name}
                  </span>
                  <span
                    style={{
                      fontSize: 10.5,
                      fontWeight: 700,
                      padding: "2px 7px",
                      borderRadius: 99,
                      background:
                        apr.status === "APPROVED"
                          ? "#dcfce7"
                          : apr.status === "REJECTED"
                          ? "#fee2e2"
                          : "#fef3c7",
                      color:
                        apr.status === "APPROVED"
                          ? "#15803d"
                          : apr.status === "REJECTED"
                          ? "#b91c1c"
                          : "#b45309",
                    }}
                  >
                    {apr.status}
                  </span>
                </div>

                <div style={{ fontWeight: 700, fontSize: 12.5, color: "#4a151b", marginBottom: 4 }}>
                  {apr.approval_requested}
                </div>

                <div style={{ fontSize: 11, color: "#475569", marginBottom: 5 }}>
                  {apr.ticket_id ? `Ticket #${apr.ticket_id} | ` : ""}
                  {apr.utr_number ? `${apr.utr_number} | ` : ""}
                  <strong>Policy:</strong> {apr.policy_citation}
                </div>

                <div
                  style={{
                    padding: "7px 8px",
                    borderRadius: 7,
                    background: "#f8fafc",
                    border: "1px solid #e2e8f0",
                    fontSize: 11.5,
                    color: "#0f172a",
                    lineHeight: 1.4,
                    marginBottom: 8,
                  }}
                >
                  {apr.english_case_summary}
                </div>

                {isPending ? (
                  <>
                    <input
                      type="text"
                      value={notes[apr.approval_id] || ""}
                      onChange={(e) =>
                        setNotes((prev) => ({ ...prev, [apr.approval_id]: e.target.value }))
                      }
                      placeholder="Optional Manager audit note..."
                      style={{
                        width: "100%",
                        padding: "5px 8px",
                        borderRadius: 7,
                        border: "1px solid #cbd5e1",
                        fontSize: 11.5,
                        marginBottom: 7,
                      }}
                    />
                    <div style={{ display: "flex", gap: 8 }}>
                      <button
                        className="btn btn-green"
                        style={{ flex: 1 }}
                        onClick={() =>
                          onDecide(apr.approval_id, "APPROVED", notes[apr.approval_id] || "")
                        }
                      >
                        <CheckCircle2 size={14} /> APPROVE
                      </button>
                      <button
                        className="btn btn-red-outline"
                        style={{ flex: 1 }}
                        onClick={() =>
                          onDecide(apr.approval_id, "REJECTED", notes[apr.approval_id] || "")
                        }
                      >
                        <XCircle size={14} /> REJECT
                      </button>
                    </div>
                  </>
                ) : (
                  <div style={{ fontSize: 11, color: "#475569" }}>
                    Decided by <strong>{apr.decided_by}</strong>
                    {apr.decision_note ? ` — "${apr.decision_note}"` : ""}
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>
    </section>
  );
};
