import React from "react";
import {
  Activity,
  BookOpen,
  Compass,
  Headphones,
  Radio,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { CustomerProfile, RoleType, TelemetryState } from "../types";

export type AppTab = "counter" | "cbs" | "manager" | "system";

interface HeaderBarProps {
  activeTab: AppTab;
  onSelectTab: (tab: AppTab) => void;
  pendingApprovalsCount: number;
  customers: CustomerProfile[];
  activeCustomerId: string;
  onSelectCustomer: (cust: CustomerProfile) => void;
  role: RoleType;
  staffName: string;
  telemetry: TelemetryState;
  onSwitchRole: (role: RoleType) => void;
}

export const HeaderBar: React.FC<HeaderBarProps> = ({
  activeTab,
  onSelectTab,
  pendingApprovalsCount,
  customers,
  activeCustomerId,
  onSelectCustomer,
  role,
  staffName,
  telemetry,
  onSwitchRole,
}) => {
  return (
    <>
      <header className="topbar">
        <div style={{ display: "flex", alignItems: "center", gap: 11 }}>
          <div
            style={{
              width: 34,
              height: 34,
              borderRadius: 9,
              background: "linear-gradient(135deg, #4285F4, #0097A7)",
              display: "grid",
              placeItems: "center",
              fontWeight: 800,
              fontSize: 16,
            }}
          >
            S
          </div>
          <div>
            <div style={{ fontWeight: 700, fontSize: 15, letterSpacing: "0.01em" }}>
              SAHAYAK COPILOT
            </div>
            <div style={{ fontSize: 11.5, color: "#cbd5e1" }}>
              Frontline Branch Copilot • {staffName}
            </div>
          </div>
        </div>

        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8 }}>
          <span
            className="badge-pill"
            style={{
              background: telemetry.ai_mode === "sandbox_only" ? "#334155" : "#0f3a75",
              border: "1px solid rgba(255,255,255,0.22)",
              color: "#e2e8f0",
            }}
            title={`Model: ${telemetry.model}`}
          >
            <Radio size={13} />
            {telemetry.ai_mode === "vertexai"
              ? "Vertex AI Live"
              : telemetry.ai_mode === "gemini_api"
              ? "Gemini Live API"
              : "Sandbox Replay"}
          </span>

          <span
            className="badge-pill"
            style={{
              background:
                telemetry.ttfb_ms !== null && telemetry.ttfb_ms <= 500 ? "#15803d" : "#1e293b",
              border: "1px solid rgba(255,255,255,0.2)",
              color: "#fff",
            }}
          >
            <Activity size={13} />
            TTFB: {telemetry.ttfb_ms !== null ? `${telemetry.ttfb_ms} ms` : "—"}
          </span>

          <button
            className="btn"
            onClick={() => onSwitchRole(role === "teller" ? "branch_manager" : "teller")}
            style={{
              background: role === "branch_manager" ? "#7f1d1d" : "rgba(255,255,255,0.12)",
              color: "#fff",
              borderColor: "rgba(255,255,255,0.28)",
            }}
            title="Switch between Teller (RO) and Branch Manager session roles"
          >
            <ShieldCheck size={14} />
            {role === "teller" ? "Teller View" : "Manager View"}
          </button>
        </div>
      </header>

      <nav className="nav-bar">
        <div className="nav-tabs">
          <button
            className={`nav-tab ${activeTab === "counter" ? "active" : ""}`}
            onClick={() => onSelectTab("counter")}
          >
            <Headphones size={15} />
            Counter
          </button>

          <button
            className={`nav-tab ${activeTab === "cbs" ? "active" : ""}`}
            onClick={() => onSelectTab("cbs")}
          >
            <BookOpen size={15} />
            CBS & Policies
          </button>

          <button
            className={`nav-tab ${activeTab === "manager" ? "active" : ""}`}
            onClick={() => onSelectTab("manager")}
          >
            <ShieldAlert size={15} />
            Manager Desk
            {pendingApprovalsCount > 0 && (
              <span
                style={{
                  background: "#dc2626",
                  color: "#fff",
                  fontSize: 11,
                  fontWeight: 700,
                  padding: "1px 6px",
                  borderRadius: 99,
                }}
              >
                {pendingApprovalsCount}
              </span>
            )}
          </button>

          <button
            className={`nav-tab ${activeTab === "system" ? "active" : ""}`}
            onClick={() => onSelectTab("system")}
          >
            <Compass size={15} />
            Guide & Insights
          </button>
        </div>

        {/* Clean Active Walk-In Selector */}
        <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "6px 0" }}>
          <span style={{ fontSize: 12, color: "#64748b", fontWeight: 600 }}>Active Token:</span>
          <select
            value={activeCustomerId}
            onChange={(e) => {
              const found = customers.find((c) => c.customer_id === e.target.value);
              if (found) onSelectCustomer(found);
            }}
            style={{
              padding: "5px 10px",
              borderRadius: 8,
              border: "1px solid #cbd5e1",
              fontSize: 12.5,
              fontWeight: 600,
              color: "#002553",
              background: "#f8fafc",
            }}
          >
            {customers.map((c) => (
              <option key={c.customer_id} value={c.customer_id}>
                #{c.token_no} — {c.full_name} ({c.preferred_lang.split("/")[0].trim()})
              </option>
            ))}
          </select>
        </div>
      </nav>
    </>
  );
};
