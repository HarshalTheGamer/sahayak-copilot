export type RoleType = "teller" | "branch_manager";

export interface SessionClaims {
  sub: string;
  name: string;
  role: RoleType;
  branch_id: string;
  iat: number;
  exp: number;
  jti: string;
}

export interface TransactionRecord {
  utr_number: string;
  customer_id: string;
  channel: string;
  amount_inr: number;
  merchant_or_payee: string;
  status: string;
  created_at: string;
  tat_deadline: string;
}

export interface CustomerProfile {
  customer_id: string;
  token_no: string;
  full_name: string;
  phone_masked: string;
  branch: string;
  preferred_lang: string;
  account_masked: string;
  account_type: string;
  balance_inr: number;
  kyc_status: string;
  next_emi_amount: number;
  next_emi_due: string | null;
  gold_loan_id: string | null;
  gold_ltv_pct: number | null;
  issue_hint: string;
  transactions: TransactionRecord[];
}

export interface PolicyMatch {
  clause_id: string;
  title: string;
  circular_ref: string;
  category: string;
  tat: string;
  penalty: string;
  summary_en: string;
  vernacular_cue: string;
  escalation_rule: string;
  relevance_score: number;
}

export interface CopilotCard {
  sentiment: "calm" | "confused" | "anxious" | "frustrated";
  sentiment_score: number;
  detected_intent: string;
  detected_language: string;
  policy_citation: string;
  vernacular_cue: string;
  recommended_action: string;
}

export interface DisputeTicket {
  ticket_id: string;
  customer_id: string;
  customer_name?: string;
  utr_number: string;
  issue_type: string;
  amount_inr: number;
  status: string;
  sla_tat: string;
  created_by_role: string;
  created_at: string;
}

export interface ApprovalRequest {
  approval_id: string;
  customer_id: string;
  customer_name: string;
  ticket_id: string | null;
  utr_number: string | null;
  approval_requested: string;
  amount_inr: number;
  policy_citation: string;
  english_case_summary: string;
  urgency: "medium" | "high";
  status: "PENDING" | "APPROVED" | "REJECTED";
  requested_at: string;
  decided_by: string | null;
  decided_at: string | null;
  decision_note: string | null;
}

export interface AuditLogItem {
  id: number;
  event_type: string;
  actor_role: string;
  actor_name: string;
  customer_id: string | null;
  summary_redacted: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface BranchInsightItem {
  id: number;
  branch: string;
  cluster_tag: string;
  language: string;
  sentiment_peak: number;
  summary_text: string;
  created_at: string;
}

export interface ClusterSummary {
  cluster_tag: string;
  branch: string;
  case_count: number;
  max_sentiment: number;
}

export interface TranscriptLine {
  id: string;
  speaker: "counter" | "teller" | "sahayak" | "system";
  text: string;
  final: boolean;
  timestamp: string;
}

export interface TelemetryState {
  model: string;
  ai_mode: "gemini_api" | "vertexai" | "sandbox_only";
  ttfb_ms: number | null;
  silent_turns: number;
  spoken_turns: number;
  silent_ratio_pct: number;
  speak_to_customer: boolean;
}
