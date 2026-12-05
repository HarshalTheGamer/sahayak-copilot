import React from "react";
import {
  PlayCircle,
  Shield,
  TrendingUp,
  Volume2,
  VolumeX,
  Zap,
  ArrowRight,
} from "lucide-react";
import { AuditLogItem, BranchInsightItem, ClusterSummary, TelemetryState } from "../types";
import { AppTab } from "./HeaderBar";

interface SystemInsightsViewProps {
  connected: boolean;
  noiseLevel: number;
  telemetry: TelemetryState;
  insights: BranchInsightItem[];
  clusters: ClusterSummary[];
  auditLogs: AuditLogItem[];
  onChangeNoiseLevel: (pct: number) => void;
  onRunRehearsalStep: (stepId: string) => void;
  onLogSampleInsight: () => void;
  onNavigateTab: (tab: AppTab) => void;
}

export const SystemInsightsView: React.FC<SystemInsightsViewProps> = ({
  connected,
  noiseLevel,
  telemetry,
  insights,
  clusters,
  auditLogs,
  onChangeNoiseLevel,
  onRunRehearsalStep,
  onLogSampleInsight,
  onNavigateTab,
}) => {
  return (
    <div className="system-grid">
      {/* Left: First-Timer Guide, Scenario Runner & Noise Stress Tester */}
      <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <section className="panel">
          <div className="panel-header">
            <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
              <Zap size={15} color="#00838f" /> First-Timer Guide & Sandbox Scenarios
            </span>
          </div>
          <div className="panel-body">
            <div style={{ fontSize: 12.5, color: "#334155", lineHeight: 1.5 }}>
              <strong>How Sahayak Works:</strong> In real counter calls, Sahayak stays vocally silent
              (~80% of turns) while updating sentiment & RBI cards. Say <em>"Sahayak"</em> (or toggle
              Speak to Customer) to trigger voice responses and CBS actions.
            </div>

            {!connected && (
              <div
                style={{
                  padding: "8px 10px",
                  borderRadius: 8,
                  background: "#fffbeb",
                  border: "1px solid #fcd34d",
                  fontSize: 12,
                  color: "#92400e",
                }}
              >
                Tip: Go to <strong>Counter</strong> and click <strong>Start Listening</strong>{" "}
                first to activate the WebSocket session before running scenarios.
              </div>
            )}

            <div style={{ display: "flex", flexDirection: "column", gap: 7 }}>
              <button
                className="btn"
                disabled={!connected}
                onClick={() => onRunRehearsalStep("ramesh_walkin_silent")}
                style={{ justifyContent: "space-between" }}
              >
                <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
                  <PlayCircle size={14} color="#00838f" /> 1. Ramesh Walk-In (Marathi/Hinglish
                  Silent Triage)
                </span>
                <ArrowRight size={13} />
              </button>

              <button
                className="btn"
                disabled={!connected}
                onClick={() => onRunRehearsalStep("teller_lookup_active")}
                style={{ justifyContent: "space-between" }}
              >
                <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
                  <PlayCircle size={14} color="#2563eb" /> 2. "Sahayak" UTR-433591 Check (Active
                  Voice)
                </span>
                <ArrowRight size={13} />
              </button>

              <button
                className="btn"
                disabled={!connected}
                onClick={() => onRunRehearsalStep("barge_in_ticket_and_waiver")}
                style={{ justifyContent: "space-between" }}
              >
                <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
                  <PlayCircle size={14} color="#dc2626" /> 3. Mid-Sentence Barge-In → Ticket +
                  Manager Waiver
                </span>
                <ArrowRight size={13} />
              </button>

              <button
                className="btn"
                disabled={!connected}
                onClick={() => onRunRehearsalStep("tamil_kyc_silent")}
                style={{ justifyContent: "space-between" }}
              >
                <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
                  <PlayCircle size={14} color="#15803d" /> 4. Tanglish KYC Freeze Scenario
                </span>
                <ArrowRight size={13} />
              </button>

              <button
                className="btn"
                disabled={!connected}
                onClick={() => onRunRehearsalStep("hindi_gold_ltv_silent")}
                style={{ justifyContent: "space-between" }}
              >
                <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
                  <PlayCircle size={14} color="#b45309" /> 5. Hindi Gold Loan 75% LTV Alert
                </span>
                <ArrowRight size={13} />
              </button>
            </div>

            <div style={{ display: "flex", gap: 8 }}>
              <button className="btn btn-primary" onClick={() => onNavigateTab("counter")}>
                Back to Counter
              </button>
              <button className="btn btn-crimson" onClick={() => onNavigateTab("manager")}>
                Inspect Manager Desk
              </button>
            </div>
          </div>
        </section>

        <section className="panel">
          <div className="panel-header">
            <span>Acoustic Stress-Tester & Telemetry</span>
          </div>
          <div className="panel-body">
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: 8,
              }}
            >
              <span style={{ fontSize: 12.5, fontWeight: 600, display: "flex", gap: 6 }}>
                {noiseLevel > 0 ? <Volume2 size={15} color="#d97706" /> : <VolumeX size={15} />}
                Branch Crowd + Ceiling Fan + Token Bell Noise:
              </span>
              <div style={{ display: "flex", gap: 5 }}>
                {[0, 35, 65].map((lvl) => (
                  <button
                    key={lvl}
                    onClick={() => onChangeNoiseLevel(lvl)}
                    className="btn"
                    style={{
                      padding: "4px 10px",
                      fontSize: 11.5,
                      background: noiseLevel === lvl ? "#002553" : "#fff",
                      color: noiseLevel === lvl ? "#fff" : "#334155",
                    }}
                  >
                    {lvl === 0 ? "Off" : `${lvl}%`}
                  </button>
                ))}
              </div>
            </div>

            <div
              style={{
                display: "grid",
                gridTemplateColumns: "1fr 1fr",
                gap: 8,
                fontSize: 12,
                background: "#f8fafc",
                padding: 10,
                borderRadius: 9,
                border: "1px solid #e2e8f0",
              }}
            >
              <div>
                <strong>AI Provider:</strong> {telemetry.ai_mode}
              </div>
              <div>
                <strong>Active Model:</strong> {telemetry.model}
              </div>
              <div>
                <strong>Silent Co-Listener Ratio:</strong> {telemetry.silent_ratio_pct}% (
                {telemetry.silent_turns} silent / {telemetry.spoken_turns} spoken)
              </div>
              <div>
                <strong>Measured TTFB:</strong>{" "}
                {telemetry.ttfb_ms !== null ? `${telemetry.ttfb_ms} ms` : "Awaiting turn"}
              </div>
            </div>
          </div>
        </section>
      </div>

      {/* Right: Regional Insights & DLP-Redacted Audit Trail */}
      <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <section className="panel">
          <div className="panel-header">
            <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
              <TrendingUp size={15} /> Regional Ops Branch Insights (PS 03 Bonus)
            </span>
            <button className="btn btn-teal" style={{ padding: "4px 9px", fontSize: 11 }} onClick={onLogSampleInsight}>
              Log Current Case
            </button>
          </div>
          <div className="panel-body">
            {clusters.map((cl, idx) => (
              <div
                key={idx}
                style={{
                  padding: "9px 11px",
                  borderRadius: 9,
                  background: "#fef3c7",
                  border: "1px solid #f59e0b",
                  fontSize: 12,
                }}
              >
                <strong>
                  [{cl.cluster_tag}] {cl.branch}
                </strong>{" "}
                — <strong>{cl.case_count} cases</strong> (Peak frustration {cl.max_sentiment}%)
              </div>
            ))}
            {insights.slice(0, 4).map((ins) => (
              <div
                key={ins.id}
                style={{
                  padding: "8px 10px",
                  borderRadius: 8,
                  background: "#f8fafc",
                  border: "1px solid #e2e8f0",
                  fontSize: 11.5,
                }}
              >
                <strong>
                  {ins.branch} • {ins.language}
                </strong>
                <div style={{ color: "#334155", marginTop: 2 }}>{ins.summary_text}</div>
              </div>
            ))}
          </div>
        </section>

        <section className="panel">
          <div className="panel-header">
            <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
              <Shield size={15} color="#15803d" /> DLP-Redacted Audit Trail
            </span>
            <span style={{ fontSize: 11, color: "#64748b" }}>Aadhaar/PAN/OTP Masked</span>
          </div>
          <div className="panel-body" style={{ maxHeight: 310, overflowY: "auto" }}>
            {auditLogs.length === 0 ? (
              <div style={{ fontSize: 12, color: "#64748b" }}>No audit events logged yet.</div>
            ) : (
              auditLogs.map((lg) => (
                <div
                  key={lg.id}
                  style={{
                    padding: "7px 10px",
                    borderRadius: 8,
                    background: "#f8fafc",
                    border: "1px solid #e2e8f0",
                    fontSize: 11.5,
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", fontWeight: 700 }}>
                    <span style={{ color: "#002553" }}>{lg.event_type}</span>
                    <span style={{ color: "#64748b" }}>{lg.actor_role}</span>
                  </div>
                  <div style={{ color: "#1e293b", marginTop: 2 }}>{lg.summary_redacted}</div>
                </div>
              ))
            )}
          </div>
        </section>
      </div>
    </div>
  );
};
