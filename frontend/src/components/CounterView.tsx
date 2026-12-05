import React, { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  Mic,
  MicOff,
  Play,
  Send,
  Sparkles,
  Volume2,
  CheckCircle2,
  ShieldAlert,
} from "lucide-react";
import {
  ApprovalRequest,
  CopilotCard,
  CustomerProfile,
  DisputeTicket,
  PolicyMatch,
  TelemetryState,
  TranscriptLine,
} from "../types";
import { AppTab } from "./HeaderBar";

interface CounterViewProps {
  connected: boolean;
  micActive: boolean;
  micLevel: number;
  telemetry: TelemetryState;
  activeCustomer: CustomerProfile | null;
  copilotCard: CopilotCard | null;
  policyMatches: PolicyMatch[];
  policyLatencyMs: number | null;
  tickets: DisputeTicket[];
  approvals: ApprovalRequest[];
  transcripts: TranscriptLine[];
  onToggleConnect: () => void;
  onToggleSpeakMode: () => void;
  onSendText: (text: string) => void;
  onRunQuickDemo: () => void;
  onNavigateTab: (tab: AppTab) => void;
}

export const CounterView: React.FC<CounterViewProps> = ({
  connected,
  micActive,
  micLevel,
  telemetry,
  activeCustomer,
  copilotCard,
  policyMatches,
  policyLatencyMs,
  tickets,
  approvals,
  transcripts,
  onToggleConnect,
  onToggleSpeakMode,
  onSendText,
  onRunQuickDemo,
  onNavigateTab,
}) => {
  const [draft, setDraft] = useState("");
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [transcripts]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!draft.trim() || !connected) return;
    onSendText(draft.trim());
    setDraft("");
  };

  const score = copilotCard?.sentiment_score ?? 20;
  const sentiment = copilotCard?.sentiment ?? "calm";
  const toneColors =
    sentiment === "frustrated" || score >= 75
      ? { bg: "#fef2f2", border: "#ef4444", text: "#b91c1c", bar: "#dc2626" }
      : sentiment === "anxious" || score >= 55
      ? { bg: "#fffbeb", border: "#f59e0b", text: "#b45309", bar: "#d97706" }
      : { bg: "#f0fdf4", border: "#22c55e", text: "#15803d", bar: "#16a34a" };

  const pendingApprovals = approvals.filter((a) => a.status === "PENDING");
  const topPolicy = policyMatches[0] || null;
  const barMultipliers = [0.4, 0.85, 1.0, 0.7, 0.9, 0.5];

  return (
    <div className="counter-grid">
      {/* LEFT STAGE: Simple Voice Control & Conversation */}
      <section className="panel">
        <div className="panel-header">
          <span>Live Counter Conversation</span>
          <span
            style={{
              fontSize: 11,
              fontWeight: 700,
              padding: "2px 8px",
              borderRadius: 99,
              background: telemetry.speak_to_customer ? "#fef3c7" : "#e0f2fe",
              color: telemetry.speak_to_customer ? "#92400e" : "#0369a1",
            }}
          >
            {telemetry.speak_to_customer
              ? "Active Voice Mode"
              : `Silent Co-Listener (${telemetry.silent_ratio_pct}% Silent)`}
          </span>
        </div>

        <div className="panel-body">
          {/* Primary Action Bar */}
          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 10,
              padding: "10px 12px",
              borderRadius: 10,
              background: "#f8fafc",
              border: "1px solid #e2e8f0",
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <button
                className="btn"
                onClick={onToggleConnect}
                style={{
                  background: connected ? "#dc2626" : "#15803d",
                  borderColor: "transparent",
                  color: "#fff",
                  padding: "8px 14px",
                }}
              >
                {connected ? <MicOff size={15} /> : <Mic size={15} />}
                {connected ? "Stop Counter" : "Start Listening"}
              </button>

              <button
                className="btn"
                onClick={onToggleSpeakMode}
                disabled={!connected}
                style={{
                  background: telemetry.speak_to_customer ? "#f59e0b" : "#fff",
                  color: telemetry.speak_to_customer ? "#111827" : "#0f172a",
                }}
              >
                <Volume2 size={14} />
                {telemetry.speak_to_customer ? "Speaking ON" : "Speak to Customer"}
              </button>
            </div>

            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <div
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: 6,
                  background: "#0f172a",
                  padding: "5px 10px",
                  borderRadius: 8,
                }}
              >
                <div className="waveform-bars">
                  {barMultipliers.map((m, idx) => {
                    const h = micActive
                      ? Math.max(4, Math.min(18, Math.round(4 + micLevel * 120 * m)))
                      : 4;
                    return <span key={idx} className="waveform-bar" style={{ height: h }} />;
                  })}
                </div>
                <span style={{ fontSize: 11, color: micActive ? "#38bdf8" : "#94a3b8", fontWeight: 600 }}>
                  {micActive ? "Mic Live" : connected ? "Text Ready" : "Idle"}
                </span>
              </div>
            </div>
          </div>

          {/* Gentle Onboarding Banner for First-Timers when Transcript is Empty */}
          {transcripts.length === 0 && (
            <div
              style={{
                padding: "14px 16px",
                borderRadius: 10,
                background: "#eff6ff",
                border: "1px solid #bfdbfe",
                display: "flex",
                flexDirection: "column",
                gap: 8,
              }}
            >
              <div style={{ fontWeight: 700, fontSize: 13.5, color: "#002553" }}>
                Welcome to Sahayak Counter Copilot
              </div>
              <div style={{ fontSize: 12.5, color: "#334155", lineHeight: 1.5 }}>
                1. Click <strong>Start Listening</strong> and speak naturally in Marathi, Hindi,
                Tamil, or English. Sahayak stays vocally silent until you call{" "}
                <em>"Sahayak..."</em>.
                <br />
                2. Want to see the end-to-end UPI + Manager escalation flow right away?
              </div>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginTop: 2 }}>
                <button className="btn btn-primary" onClick={onRunQuickDemo}>
                  <Play size={13} /> Run 1-Click Counter Walkthrough
                </button>
                <button className="btn" onClick={() => onNavigateTab("system")}>
                  Open Full Guide & Acoustic Tester <ArrowRight size={13} />
                </button>
              </div>
            </div>
          )}

          {/* Auto-scrolling Transcript Feed */}
          <div
            style={{
              minHeight: 280,
              maxHeight: 420,
              overflowY: "auto",
              display: "flex",
              flexDirection: "column",
              gap: 8,
              paddingRight: 4,
            }}
          >
            {transcripts.map((t) => {
              const style =
                t.speaker === "sahayak"
                  ? { bg: "#ecfeff", border: "#06b6d4", label: "SAHAYAK", lc: "#0e7490" }
                  : t.speaker === "teller"
                  ? { bg: "#eff6ff", border: "#3b82f6", label: "TELLER", lc: "#1d4ed8" }
                  : t.speaker === "system"
                  ? { bg: "#fef2f2", border: "#fca5a5", label: "EVENT", lc: "#b91c1c" }
                  : { bg: "#f8fafc", border: "#cbd5e1", label: "CUSTOMER / COUNTER", lc: "#475569" };
              return (
                <div
                  key={t.id}
                  style={{
                    padding: "9px 12px",
                    borderRadius: 10,
                    background: style.bg,
                    border: `1px solid ${style.border}`,
                  }}
                >
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      fontSize: 10.5,
                      fontWeight: 700,
                      color: style.lc,
                      marginBottom: 3,
                    }}
                  >
                    <span>{style.label}</span>
                    <span style={{ color: "#64748b", fontWeight: 500 }}>{t.timestamp}</span>
                  </div>
                  <div style={{ fontSize: 13, color: "#0f172a", lineHeight: 1.45 }}>{t.text}</div>
                </div>
              );
            })}
            <div ref={endRef} />
          </div>

          {/* Text Input */}
          <form onSubmit={handleSubmit} style={{ display: "flex", gap: 8 }}>
            <input
              type="text"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              disabled={!connected}
              placeholder={
                connected
                  ? "Type counter speech or ask 'Sahayak, Ramesh ka UPI check karo...'"
                  : "Click 'Start Listening' above to connect..."
              }
              style={{
                flex: 1,
                padding: "9px 12px",
                borderRadius: 9,
                border: "1px solid #cbd5e1",
                fontSize: 13,
              }}
            />
            <button type="submit" className="btn btn-primary" disabled={!connected || !draft.trim()}>
              <Send size={14} /> Send
            </button>
          </form>
        </div>
      </section>

      {/* RIGHT STAGE: Progressive Silent Guidance */}
      <section className="panel">
        <div className="panel-header">
          <span>Sahayak Silent Guidance</span>
          <span style={{ fontSize: 11, color: "#64748b", fontWeight: 600 }}>
            {activeCustomer ? `Token #${activeCustomer.token_no}` : ""}
          </span>
        </div>

        <div className="panel-body">
          {/* Compact Customer Snapshot Pill */}
          {activeCustomer && (
            <div
              style={{
                padding: "10px 12px",
                borderRadius: 10,
                background: "#f8fafc",
                border: "1px solid #e2e8f0",
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: 8,
              }}
            >
              <div>
                <div style={{ fontWeight: 700, fontSize: 13, color: "#002553" }}>
                  {activeCustomer.full_name} ({activeCustomer.account_masked})
                </div>
                <div style={{ fontSize: 11.5, color: "#475569", marginTop: 2 }}>
                  Bal: ₹{activeCustomer.balance_inr.toLocaleString("en-IN")}
                  {activeCustomer.next_emi_amount > 0
                    ? ` • Next EMI: ₹${activeCustomer.next_emi_amount.toLocaleString("en-IN")} (${activeCustomer.next_emi_due})`
                    : ` • KYC: ${activeCustomer.kyc_status}`}
                </div>
              </div>
              <button
                className="btn"
                onClick={() => onNavigateTab("cbs")}
                style={{ fontSize: 11.5, padding: "5px 9px" }}
              >
                CBS Details
              </button>
            </div>
          )}

          {/* Sentiment Gauge */}
          <div
            style={{
              padding: "11px 13px",
              borderRadius: 10,
              background: toneColors.bg,
              border: `1px solid ${toneColors.border}`,
            }}
          >
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                marginBottom: 6,
              }}
            >
              <span
                style={{
                  fontWeight: 700,
                  fontSize: 12,
                  color: toneColors.text,
                  textTransform: "uppercase",
                }}
              >
                Customer Tone: {sentiment}
              </span>
              <span style={{ fontWeight: 800, fontSize: 16, color: toneColors.text }}>{score}%</span>
            </div>
            <div
              style={{
                height: 8,
                borderRadius: 99,
                background: "rgba(15, 23, 42, 0.1)",
                overflow: "hidden",
              }}
            >
              <div
                style={{
                  width: `${score}%`,
                  height: "100%",
                  background: toneColors.bar,
                  transition: "width 250ms ease",
                }}
              />
            </div>
            <div style={{ marginTop: 6, fontSize: 12, color: "#334155" }}>
              {copilotCard?.detected_intent
                ? `Detected Intent: ${copilotCard.detected_intent}`
                : "Listening quietly for tone shifts, UPI/KYC issues, and policy triggers..."}
            </div>
          </div>

          {/* Suggested Vernacular Cue */}
          {copilotCard?.vernacular_cue && (
            <div
              style={{
                padding: "11px 13px",
                borderRadius: 10,
                background: "#fef3c7",
                border: "1px solid #f59e0b",
              }}
            >
              <div
                style={{
                  fontSize: 11,
                  fontWeight: 700,
                  color: "#92400e",
                  display: "flex",
                  alignItems: "center",
                  gap: 5,
                  marginBottom: 4,
                }}
              >
                <Sparkles size={13} /> WHAT TO SAY NEXT
              </div>
              <div style={{ fontSize: 12.5, color: "#0f172a", lineHeight: 1.45 }}>
                {copilotCard.vernacular_cue}
              </div>
            </div>
          )}

          {/* Top Grounded RBI Rule */}
          {topPolicy && (
            <div
              style={{
                padding: "11px 13px",
                borderRadius: 10,
                background: "#eff6ff",
                border: "1px solid #93c5fd",
              }}
            >
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  marginBottom: 5,
                }}
              >
                <span
                  style={{
                    fontSize: 10.5,
                    fontWeight: 700,
                    background: "#002553",
                    color: "#fff",
                    padding: "2px 7px",
                    borderRadius: 5,
                  }}
                >
                  {topPolicy.circular_ref}
                </span>
                <span style={{ fontSize: 11, fontWeight: 700, color: "#15803d" }}>
                  {policyLatencyMs !== null ? `${policyLatencyMs} ms` : "<15 ms"}
                </span>
              </div>
              <div style={{ fontWeight: 700, fontSize: 13, color: "#0f172a", marginBottom: 4 }}>
                {topPolicy.title}
              </div>
              <div style={{ fontSize: 12, color: "#1e293b", lineHeight: 1.45 }}>
                <strong>TAT:</strong> {topPolicy.tat}
                <br />
                <strong>Rule:</strong> {topPolicy.penalty}
              </div>
              <button
                onClick={() => onNavigateTab("cbs")}
                style={{
                  marginTop: 7,
                  background: "none",
                  border: "none",
                  padding: 0,
                  color: "#2563eb",
                  fontSize: 12,
                  fontWeight: 600,
                  cursor: "pointer",
                }}
              >
                Explore all RBI rules & CBS ledger →
              </button>
            </div>
          )}

          {/* Contextual Action Notifications (only appear when created!) */}
          {tickets.length > 0 && (
            <div
              style={{
                padding: "9px 12px",
                borderRadius: 9,
                background: "#f0fdf4",
                border: "1px solid #86efac",
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                fontSize: 12,
              }}
            >
              <span style={{ display: "flex", alignItems: "center", gap: 6, color: "#15803d", fontWeight: 600 }}>
                <CheckCircle2 size={14} /> Latest Ticket: #{tickets[0].ticket_id} ({tickets[0].utr_number})
              </span>
              <button
                className="btn"
                style={{ padding: "3px 8px", fontSize: 11 }}
                onClick={() => onNavigateTab("cbs")}
              >
                View
              </button>
            </div>
          )}

          {pendingApprovals.length > 0 && (
            <div
              style={{
                padding: "9px 12px",
                borderRadius: 9,
                background: "#fef2f2",
                border: "1px solid #fca5a5",
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                fontSize: 12,
              }}
            >
              <span style={{ display: "flex", alignItems: "center", gap: 6, color: "#b91c1c", fontWeight: 600 }}>
                <ShieldAlert size={14} /> {pendingApprovals.length} waiver awaiting Manager sign-off
              </span>
              <button
                className="btn btn-crimson"
                style={{ padding: "4px 9px", fontSize: 11 }}
                onClick={() => onNavigateTab("manager")}
              >
                Open Manager Desk
              </button>
            </div>
          )}
        </div>
      </section>
    </div>
  );
};
