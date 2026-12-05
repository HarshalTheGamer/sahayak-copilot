import React, { useCallback, useEffect, useRef, useState } from "react";
import { LiveAudioClient } from "./audio/liveAudioClient";
import { AppTab, HeaderBar } from "./components/HeaderBar";
import { CounterView } from "./components/CounterView";
import { CbsPoliciesView } from "./components/CbsPoliciesView";
import { ManagerApprovalPane } from "./components/ManagerApprovalPane";
import { SystemInsightsView } from "./components/SystemInsightsView";
import {
  ApprovalRequest,
  AuditLogItem,
  BranchInsightItem,
  ClusterSummary,
  CopilotCard,
  CustomerProfile,
  DisputeTicket,
  PolicyMatch,
  RoleType,
  TelemetryState,
  TranscriptLine,
} from "./types";

function nowTime(): string {
  return new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

export const App: React.FC = () => {
  const [activeTab, setActiveTab] = useState<AppTab>("counter");
  const [token, setToken] = useState<string>("");
  const [role, setRole] = useState<RoleType>("teller");
  const [staffName, setStaffName] = useState<string>("Priya Kulkarni (RO)");
  const [connected, setConnected] = useState(false);
  const [micActive, setMicActive] = useState(false);
  const [micLevel, setMicLevel] = useState(0);
  const [noiseLevel, setNoiseLevel] = useState(0);

  const [customers, setCustomers] = useState<CustomerProfile[]>([]);
  const [activeCustomerId, setActiveCustomerId] = useState<string>("CUST-4891");
  const [copilotCard, setCopilotCard] = useState<CopilotCard | null>(null);
  const [policyMatches, setPolicyMatches] = useState<PolicyMatch[]>([]);
  const [policyLatencyMs, setPolicyLatencyMs] = useState<number | null>(null);
  const [tickets, setTickets] = useState<DisputeTicket[]>([]);
  const [approvals, setApprovals] = useState<ApprovalRequest[]>([]);
  const [rbacError, setRbacError] = useState<string | null>(null);
  const [transcripts, setTranscripts] = useState<TranscriptLine[]>([]);

  const [insights, setInsights] = useState<BranchInsightItem[]>([]);
  const [clusters, setClusters] = useState<ClusterSummary[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogItem[]>([]);

  const [telemetry, setTelemetry] = useState<TelemetryState>({
    model: "initializing",
    ai_mode: "sandbox_only",
    ttfb_ms: null,
    silent_turns: 0,
    spoken_turns: 0,
    silent_ratio_pct: 100,
    speak_to_customer: false,
  });

  const audioClientRef = useRef<LiveAudioClient | null>(null);
  const tokenRef = useRef<string>("");
  tokenRef.current = token;

  const authedFetch = useCallback(async (url: string, init?: RequestInit): Promise<Response> => {
    const doReq = async (tok: string) => {
      const headers = new Headers(init?.headers || {});
      if (tok) headers.set("Authorization", `Bearer ${tok}`);
      if (init?.body && !headers.has("Content-Type")) {
        headers.set("Content-Type", "application/json");
      }
      return fetch(url, { ...init, headers });
    };

    let res = await doReq(tokenRef.current);
    // Recover seamlessly if dev server restarted and regenerated ephemeral SESSION_SECRET
    if (res.status === 401) {
      const reissue = await fetch("/api/auth/session", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ role: "teller" }),
      });
      if (reissue.ok) {
        const data = await reissue.json();
        tokenRef.current = data.access_token;
        setToken(data.access_token);
        setRole(data.claims.role);
        setStaffName(data.claims.name);
        res = await doReq(data.access_token);
      }
    }
    return res;
  }, []);

  const refreshCbsData = useCallback(async () => {
    if (!tokenRef.current) return;
    const [custRes, tkRes, aprRes, insRes, audRes] = await Promise.all([
      authedFetch("/api/customers"),
      authedFetch("/api/tickets"),
      authedFetch("/api/approvals"),
      authedFetch("/api/insights"),
      authedFetch("/api/audit?limit=30"),
    ]);
    if (custRes.ok) setCustomers((await custRes.json()).customers || []);
    if (tkRes.ok) setTickets((await tkRes.json()).tickets || []);
    if (aprRes.ok) setApprovals((await aprRes.json()).approvals || []);
    if (insRes.ok) {
      const d = await insRes.json();
      setInsights(d.items || []);
      setClusters(d.clusters || []);
    }
    if (audRes.ok) setAuditLogs((await audRes.json()).logs || []);
  }, [authedFetch]);

  const issueSession = useCallback(
    async (targetRole: RoleType, pin?: string) => {
      const res = await fetch("/api/auth/session", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ role: targetRole, pin }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: "Auth failed" }));
        setRbacError(err.detail || "Role switch failed");
        return false;
      }
      const data = await res.json();
      tokenRef.current = data.access_token;
      setToken(data.access_token);
      setRole(data.claims.role);
      setStaffName(data.claims.name);
      setRbacError(null);
      await refreshCbsData();
      return true;
    },
    [refreshCbsData]
  );

  useEffect(() => {
    void (async () => {
      const cfgRes = await fetch("/api/config").catch(() => null);
      if (cfgRes && cfgRes.ok) {
        const cfg = await cfgRes.json();
        setTelemetry((prev) => ({ ...prev, ai_mode: cfg.ai_mode, model: cfg.model }));
      }
      await issueSession("teller");
    })();
    return () => {
      audioClientRef.current?.stopBranchAmbientNoise();
      audioClientRef.current?.disconnect();
    };
  }, [issueSession]);

  const handleWsMessage = useCallback(
    (msg: Record<string, unknown>) => {
      const mtype = String(msg.type || "");
      if (mtype === "telemetry" || mtype === "session_ready") {
        setTelemetry((prev) => ({
          model: String(msg.model ?? prev.model),
          ai_mode: (msg.ai_mode as TelemetryState["ai_mode"]) ?? prev.ai_mode,
          ttfb_ms: msg.ttfb_ms !== undefined ? (msg.ttfb_ms as number | null) : prev.ttfb_ms,
          silent_turns: typeof msg.silent_turns === "number" ? msg.silent_turns : prev.silent_turns,
          spoken_turns: typeof msg.spoken_turns === "number" ? msg.spoken_turns : prev.spoken_turns,
          silent_ratio_pct:
            typeof msg.silent_ratio_pct === "number" ? msg.silent_ratio_pct : prev.silent_ratio_pct,
          speak_to_customer:
            typeof msg.speak_to_customer === "boolean"
              ? msg.speak_to_customer
              : prev.speak_to_customer,
        }));
      } else if (mtype === "copilot_card") {
        setCopilotCard(msg.card as CopilotCard);
      } else if (mtype === "policy_matches") {
        const res = msg.result as { matches?: PolicyMatch[]; latency_ms?: number };
        setPolicyMatches(res.matches || []);
        if (typeof res.latency_ms === "number") setPolicyLatencyMs(res.latency_ms);
      } else if (mtype === "customer_snapshot" || mtype === "ticket_created" || mtype === "approval_queued") {
        void refreshCbsData();
      } else if (mtype === "interrupted") {
        setTranscripts((prev) => [
          ...prev,
          {
            id: `${Date.now()}-int`,
            speaker: "system",
            text: "Barge-In detected — 24kHz audio playback queue flushed immediately.",
            final: true,
            timestamp: nowTime(),
          },
        ]);
      } else if (mtype === "transcript") {
        const speaker = (msg.speaker as TranscriptLine["speaker"]) || "counter";
        const text = String(msg.text || "");
        const isFinal = Boolean(msg.final);
        setTranscripts((prev) => {
          const last = prev[prev.length - 1];
          if (last && !last.final && last.speaker === speaker) {
            return [...prev.slice(0, -1), { ...last, text, final: isFinal }];
          }
          return [
            ...prev,
            {
              id: `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
              speaker,
              text,
              final: isFinal,
              timestamp: nowTime(),
            },
          ];
        });
      } else if (mtype === "warning" || mtype === "error") {
        setTranscripts((prev) => [
          ...prev,
          {
            id: `${Date.now()}-warn`,
            speaker: "system",
            text: String(msg.message || "Connection notice"),
            final: true,
            timestamp: nowTime(),
          },
        ]);
      }
    },
    [refreshCbsData]
  );

  const connectSession = async (withMic: boolean): Promise<boolean> => {
    if (!tokenRef.current) return false;
    const client = new LiveAudioClient(
      handleWsMessage,
      (rms) => setMicLevel(rms),
      () => {
        setConnected(false);
        setMicActive(false);
      }
    );
    audioClientRef.current = client;

    // Start AudioContext inside user gesture before/with WS handshake so Chrome never blocks playback
    if (withMic) {
      try {
        await client.startAudioEngine();
        setMicActive(true);
      } catch {
        setMicActive(false);
      }
    }

    await client.connect({
      sessionId: `counter-${Date.now()}`,
      token: tokenRef.current,
      mode: "auto",
      customerId: activeCustomerId,
      enableMic: false,
    });
    setConnected(true);
    return true;
  };

  const handleToggleConnect = async () => {
    if (connected) {
      audioClientRef.current?.stopBranchAmbientNoise();
      audioClientRef.current?.disconnect();
      setConnected(false);
      setMicActive(false);
      setNoiseLevel(0);
      return;
    }
    await connectSession(true);
  };

  const handleRunQuickDemo = async () => {
    if (!connected) {
      await connectSession(false);
    }
    const steps = [
      "ramesh_walkin_silent",
      "teller_lookup_active",
      "barge_in_ticket_and_waiver",
    ];
    for (const st of steps) {
      audioClientRef.current?.sendControl({ type: "run_sandbox_step", step_id: st });
      await new Promise((r) => setTimeout(r, 900));
    }
  };

  const handleSelectCustomer = (cust: CustomerProfile) => {
    setActiveCustomerId(cust.customer_id);
    audioClientRef.current?.sendControl({ type: "switch_customer", customer_id: cust.customer_id });
  };

  const handleToggleSpeakMode = () => {
    const next = !telemetry.speak_to_customer;
    setTelemetry((prev) => ({ ...prev, speak_to_customer: next }));
    audioClientRef.current?.sendControl({ type: "set_mode", speak_to_customer: next });
  };

  const handleSwitchRole = async (nextRole: RoleType) => {
    let pin: string | undefined;
    if (nextRole === "branch_manager") {
      const cfgRes = await fetch("/api/config").catch(() => null);
      if (cfgRes && cfgRes.ok) {
        const cfg = await cfgRes.json();
        if (cfg.require_manager_pin) {
          pin = window.prompt("Enter Branch Manager PIN:") || "";
        }
      }
    }
    await issueSession(nextRole, pin);
  };

  const handleDecideApproval = async (
    approvalId: string,
    decision: "APPROVED" | "REJECTED",
    note: string
  ) => {
    const res = await authedFetch(`/api/approvals/${encodeURIComponent(approvalId)}/decide`, {
      method: "POST",
      body: JSON.stringify({ decision, decision_note: note }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: "Forbidden" }));
      setRbacError(`HTTP ${res.status}: ${err.detail}`);
      return;
    }
    setRbacError(null);
    await refreshCbsData();
  };

  const handleManualPolicySearch = async (query: string) => {
    const res = await authedFetch(`/api/policy/search?q=${encodeURIComponent(query)}`);
    if (res.ok) {
      const data = await res.json();
      setPolicyMatches(data.matches || []);
      setPolicyLatencyMs(data.latency_ms ?? null);
    }
  };

  const handleLogSampleInsight = async () => {
    const cust = customers.find((c) => c.customer_id === activeCustomerId);
    const res = await authedFetch("/api/insights/close-session", {
      method: "POST",
      body: JSON.stringify({
        branch: cust?.branch || "Nashik Main (MH)",
        cluster_tag: "UPI_BEFORE_EMI",
        language: cust?.preferred_lang || "Marathi-EN / Hinglish",
        sentiment_peak: copilotCard?.sentiment_score ?? 86,
        summary_text: `Resolved walk-in for ${cust?.full_name || "customer"}: ${cust?.issue_hint || "Counter query resolved."}`,
      }),
    });
    if (res.ok) {
      await refreshCbsData();
    }
  };

  const activeCustomer = customers.find((c) => c.customer_id === activeCustomerId) || null;
  const pendingCount = approvals.filter((a) => a.status === "PENDING").length;

  return (
    <div className="app-shell">
      <HeaderBar
        activeTab={activeTab}
        onSelectTab={(t) => {
          setActiveTab(t);
          if (t === "system" || t === "manager" || t === "cbs") {
            void refreshCbsData();
          }
        }}
        pendingApprovalsCount={pendingCount}
        customers={customers}
        activeCustomerId={activeCustomerId}
        onSelectCustomer={handleSelectCustomer}
        role={role}
        staffName={staffName}
        telemetry={telemetry}
        onSwitchRole={(r) => void handleSwitchRole(r)}
      />

      <main className="workspace">
        {activeTab === "counter" && (
          <CounterView
            connected={connected}
            micActive={micActive}
            micLevel={micLevel}
            telemetry={telemetry}
            activeCustomer={activeCustomer}
            copilotCard={copilotCard}
            policyMatches={policyMatches}
            policyLatencyMs={policyLatencyMs}
            tickets={tickets}
            approvals={approvals}
            transcripts={transcripts}
            onToggleConnect={() => void handleToggleConnect()}
            onToggleSpeakMode={handleToggleSpeakMode}
            onSendText={(text) =>
              audioClientRef.current?.sendControl({ type: "user_text", text })
            }
            onRunQuickDemo={() => void handleRunQuickDemo()}
            onNavigateTab={setActiveTab}
          />
        )}

        {activeTab === "cbs" && (
          <CbsPoliciesView
            customers={customers}
            activeCustomerId={activeCustomerId}
            policyMatches={policyMatches}
            policyLatencyMs={policyLatencyMs}
            tickets={tickets}
            onSelectCustomer={handleSelectCustomer}
            onManualPolicySearch={(q) => void handleManualPolicySearch(q)}
          />
        )}

        {activeTab === "manager" && (
          <div style={{ maxWidth: 820, margin: "0 auto" }}>
            <ManagerApprovalPane
              approvals={approvals}
              role={role}
              rbacError={rbacError}
              onDecide={(id, dec, note) => void handleDecideApproval(id, dec, note)}
              onSwitchToManager={() => void handleSwitchRole("branch_manager")}
            />
          </div>
        )}

        {activeTab === "system" && (
          <SystemInsightsView
            connected={connected}
            noiseLevel={noiseLevel}
            telemetry={telemetry}
            insights={insights}
            clusters={clusters}
            auditLogs={auditLogs}
            onChangeNoiseLevel={(pct) => {
              setNoiseLevel(pct);
              audioClientRef.current?.setBranchAmbientNoise(pct);
            }}
            onRunRehearsalStep={(stepId) => {
              audioClientRef.current?.sendControl({ type: "run_sandbox_step", step_id: stepId });
              setActiveTab("counter");
            }}
            onLogSampleInsight={() => void handleLogSampleInsight()}
            onNavigateTab={setActiveTab}
          />
        )}
      </main>
    </div>
  );
};

export default App;
