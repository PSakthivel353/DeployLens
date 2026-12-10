export interface OrganizationSummary {
  id: string;
  name: string;
  slug: string;
  role: string;
  ai_enabled: boolean;
  log_retention_days: number;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  created_at: string;
  organizations: OrganizationSummary[];
}

export interface OrganizationSettings {
  id: string;
  name: string;
  slug: string;
  ai_enabled: boolean;
  log_retention_days: number;
  llm_provider: string;
  mock_mode: boolean;
  ai_data_notice: string;
}

export interface DashboardOverview {
  total_runs: number;
  successful_runs: number;
  failed_runs: number;
  cancelled_runs: number;
  success_rate: number;
  mock_mode: boolean;
  recent_failures: FailureSummaryItem[];
  category_counts: { category: string; label: string; count: number }[];
  recurring_fingerprints: FingerprintSummary[];
  trends: { date: string; success: number; failure: number }[];
}

export interface FailureSummaryItem {
  id: string;
  repository_id: string;
  repository_name: string;
  workflow_name: string;
  job_name: string;
  branch: string;
  commit_sha: string;
  commit_message: string | null;
  category: string;
  category_label: string;
  classification_confidence: number;
  error_summary: string;
  fingerprint_id: string;
  fingerprint_hash: string;
  occurrence_count: number;
  rerun_succeeded: boolean | null;
  created_at: string;
}

export interface FingerprintSummary {
  id: string;
  fingerprint_hash: string;
  category: string;
  category_label: string;
  normalized_signature: string;
  sample_message: string;
  occurrence_count: number;
  affected_repos_count: number;
  first_seen_at: string;
  last_seen_at: string;
}

export interface RepositoryItem {
  id: string;
  github_repo_id: number;
  full_name: string;
  default_branch: string;
  is_active: boolean;
  is_mock: boolean;
  total_runs: number;
  failed_runs: number;
  success_rate: number;
  last_run_at: string | null;
  last_conclusion: string | null;
}

export interface InvestigationData {
  id: string;
  provider_name: string;
  model_name: string;
  status: string;
  summary: string;
  most_likely_cause: string;
  confirmed_facts: string[];
  hypotheses: string[];
  supporting_evidence: { line_number: number; excerpt: string; note?: string }[];
  historical_context: string[];
  recent_changes: string[];
  recommended_steps: string[];
  alternative_causes: string[];
  confidence_level: "low" | "medium" | "high" | string;
  insufficient_evidence: boolean;
  error_message: string | null;
  created_at: string;
}

export interface FailureDetail {
  id: string;
  repository_id: string;
  repository_name: string;
  workflow_run_id: string;
  workflow_name: string;
  run_number: number;
  attempt: number;
  branch: string;
  commit_sha: string;
  commit_message: string | null;
  actor_login: string | null;
  html_url: string | null;
  job_id: string;
  job_name: string;
  runner_name: string | null;
  steps: { name: string; status: string; conclusion: string | null; number: number }[];
  category: string;
  category_label: string;
  classification_confidence: number;
  matched_rule: string;
  error_summary: string;
  evidence_lines: { line_number: number; text: string; pattern?: string }[];
  redacted_log_text: string;
  raw_log_available: boolean;
  redaction_count: number;
  log_truncated: boolean;
  log_fetch_status: string;
  rerun_succeeded: boolean | null;
  created_at: string;
  fingerprint: FingerprintSummary;
  similar_incidents: FailureSummaryItem[];
  investigation: InvestigationData | null;
}

export interface WorkflowRunItem {
  id: string;
  repository_id: string;
  repository_name: string;
  github_run_id: number;
  workflow_name: string;
  run_number: number;
  attempt: number;
  event: string;
  status: string;
  conclusion: string | null;
  branch: string;
  commit_sha: string;
  commit_message: string | null;
  actor_login: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  failure_id: string | null;
  failure_category: string | null;
  failure_category_label: string | null;
  fingerprint_hash: string | null;
}

export interface IncidentReportItem {
  id: string;
  failure_event_id: string;
  investigation_id: string | null;
  title: string;
  report_markdown: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface ProcessingJobItem {
  id: string;
  task_name: string;
  celery_task_id: string | null;
  entity_type: string;
  entity_id: string;
  status: string;
  attempts: number;
  last_error: string | null;
  created_at: string;
  updated_at: string;
}
