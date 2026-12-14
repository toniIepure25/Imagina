"use client";

const API = process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";
const REQUEST_TIMEOUT_MS = 120_000;

export class PlatformApiError extends Error {
  code: string;
  status: number;
  constructor(message: string, code = "request_failed", status = 0) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

function errorMessage(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const first = detail.find(
      (item): item is { loc?: unknown[]; msg: string } =>
        Boolean(item) &&
        typeof item === "object" &&
        typeof (item as { msg?: unknown }).msg === "string",
    );
    if (first) {
      const location = Array.isArray(first.loc)
        ? first.loc.filter((part) => typeof part === "string" && part !== "body").join(".")
        : "";
      return location ? `${location}: ${first.msg}` : first.msg;
    }
  }
  if (detail && typeof detail === "object") {
    const message = (detail as { message?: unknown }).message;
    if (typeof message === "string" && message.trim()) return message;
  }
  return "Request failed";
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  try {
    const response = await fetch(`${API}/api/platform${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
      cache: "no-store",
      signal: init?.signal ?? controller.signal,
    });
    let body: unknown = {};
    try {
      body = await response.json();
    } catch (cause) {
      if (controller.signal.aborted) throw cause;
    }
    if (!response.ok) {
      const detail = (body as { detail?: unknown } | null)?.detail;
      const message = errorMessage(detail);
      const code =
        detail && typeof detail === "object" && !Array.isArray(detail)
          ? (detail as { code?: string }).code ?? "request_failed"
          : "request_failed";
      throw new PlatformApiError(message, code, response.status);
    }
    return body as T;
  } catch (cause) {
    if (controller.signal.aborted) {
      throw new PlatformApiError(
        `Request timed out after ${REQUEST_TIMEOUT_MS} ms`,
        "timeout",
      );
    }
    throw cause;
  } finally {
    clearTimeout(timer);
  }
}

export type SessionPhase =
  | "intake"
  | "baseline"
  | "preparation"
  | "experience"
  | "training"
  | "reflection"
  | "followup"
  | "complete";

export type SessionStatus = "active" | "paused" | "completed" | "cancelled";

export interface Consent {
  local_processing: boolean;
  non_clinical_acknowledgement: boolean;
  stop_control_acknowledgement: boolean;
  optional_sensors: boolean;
}

export interface RetentionTask {
  trial_id: string;
  exercise_id: string;
  dimension: string;
  status: string;
  task: {
    task: string;
    scene: string;
    prompt: string;
    response_format: Record<string, unknown>;
  };
  instructions: string;
  score: number | null;
  form?: number;
  form_count?: number;
}

export interface ParallelFormResult {
  form_scores: Record<string, number>;
  mean: number;
  absolute_difference: number;
  n_forms: number;
  label: string;
  note: string;
}

export interface RetentionAnswerResult {
  trial_id: string;
  score: number;
  correct: boolean;
  feedback: string;
  held_out: boolean;
  form: number;
  early: boolean;
  parallel_form: ParallelFormResult | null;
}

export interface Followup {
  followup_id: string;
  kind: string;
  due_at: string;
  status: string;
  completed_at: string | null;
}

export interface PlatformSession {
  session_id: string;
  user_id: string;
  workflow_id: string;
  workflow_title: string;
  goal: string;
  phase: SessionPhase;
  status: SessionStatus;
  protocol_id: string | null;
  scenario_id: string | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  followups: Followup[];
  trial_count: number;
}

export interface WorkflowPhase {
  phase: SessionPhase;
  engine: "hyperion" | "eidolon" | "hypnos" | "core";
  title: string;
  instructions: string;
  config: Record<string, unknown>;
}

export interface Workflow {
  workflow_id: string;
  title: string;
  summary: string;
  flagship: boolean;
  followup_hours: number;
  goal_dimensions: string[];
  phases: WorkflowPhase[];
}

export interface TrialSummary {
  trial_id: string;
  phase: SessionPhase;
  exercise_id: string;
  dimension: string;
  difficulty: number;
  trial_index: number;
  status: "assigned" | "answered";
  score: number | null;
  confidence: number | null;
  latency_ms: number | null;
  assigned_at: string;
  answered_at: string | null;
}

export interface OpenTrial {
  trial_id: string;
  exercise_id: string;
  dimension: string;
  difficulty: number;
  trial_index: number;
  item: Record<string, unknown>;
  assigned_at: string;
  policy?: {
    version: string;
    rationale: string;
    evidence_count: number;
    uncertainty: number;
    coverage: Record<string, number>;
    binary_coverage: Record<string, number>;
  };
}

export interface ReplayStep {
  seq: number;
  at: string;
  type: string;
  phase: string;
  summary: string;
}

export interface SessionReplay {
  session_id: string;
  session_status: string;
  event_count: number;
  contiguous: boolean;
  digest_sha256: string;
  digest_note: string;
  steps: ReplayStep[];
  unrecognized_types: string[];
  deterministic: boolean;
  replay_note: string;
}

export interface AuthoredWorldProp {
  object_id?: string;
  kind: string;
  label: string;
  x: number;
  y: number;
  z: number;
  rotation_deg: number;
  scale: number;
  interaction: string;
}

export interface SavedWorld {
  world_id: string;
  user_id: string;
  name: string;
  template_id: string;
  seed: number;
  time_of_day: string;
  weather: string;
  parent_world_id: string | null;
  world: World;
  created_at: string;
  updated_at: string;
}

export interface WorldRevision {
  revision: number;
  name: string;
  time_of_day: string;
  weather: string;
  source: string;
  content_digest: string;
  authored_props: number;
  created_at: string;
}

export interface WorldRevisionHistory {
  world_id: string;
  current: { name: string; time_of_day: string; weather: string };
  revisions: WorldRevision[];
}

export interface WorldObjectSummary {
  object_id: string;
  kind: string | null;
  label: string | null;
  position: number[] | null;
  rotation_deg?: number;
  scale?: number;
  interaction?: string;
  authored: boolean;
}

export interface WorldComparison {
  from: {
    world_id: string;
    revision: number;
    name: string;
    time_of_day: string;
    weather: string;
    source: string;
    content_digest: string;
  };
  to: {
    world_id: string;
    revision: number;
    name: string;
    time_of_day: string;
    weather: string;
    source: string;
    content_digest: string;
  };
  diff: {
    changed: boolean;
    added: WorldObjectSummary[];
    removed: WorldObjectSummary[];
    modified: (WorldObjectSummary & {
      changes: { field: string; before: unknown; after: unknown }[];
    })[];
    ordering_changed: string[];
    metadata_changes: { field: string; before: unknown; after: unknown }[];
    unchanged_objects: number;
    before_object_count: number;
    after_object_count: number;
    note: string;
  };
  cross_world: boolean;
}
export interface WorldBundle {
  schema_version: "imagina-world-bundle-v1";
  exported_at?: string;
  world: {
    name: string;
    template_id: string;
    seed: number;
    time_of_day: string;
    weather: string;
    authored_props?: AuthoredWorldProp[];
  };
  provenance?: {
    generator?: string;
    source?: string;
    note?: string;
  };
}

export interface WorldLibraryItem {
  session_id: string;
  workflow_id: string;
  goal: string;
  created_at: string;
  world: World;
}

export interface WorldObject {
  object_id: string;
  kind: string;
  label: string;
  position: [number, number, number];
  scale: number;
  rotation_deg?: number;
  interaction?: string;
  interactive: boolean;
}

export interface World {
  world_id: string;
  template_id: string;
  name: string;
  summary: string;
  seed: number;
  provider: string;
  generation_status: string;
  time_of_day: string;
  weather: string;
  palette: string[];
  objects: WorldObject[];
  audio: { ambience: string; spatial: boolean; status: string };
  provenance: Record<string, unknown>;
}

export interface CharacterAlternative {
  option: string;
  character_id: string;
  character_name: string;
  line: string;
}

export interface CharacterTurn {
  stage_id: string;
  decision: string;
  character_id: string;
  character_name: string;
  line: string;
  alternatives?: CharacterAlternative[];
  at: string;
}

export interface ScenarioStage {
  stage_id: string;
  title: string;
  objective: string;
  prompt: string;
  duration_seconds: number;
  decision_points: {
    decision_id: string;
    prompt: string;
    options: string[];
    reactions?: Record<string, { character_id: string; line: string }>;
  }[];
}

export interface Scenario {
  scenario_id: string;
  title: string;
  summary: string;
  default_world: string;
  simulation_disclosure: string;
  stages: ScenarioStage[];
  characters: {
    character_id: string;
    name: string;
    role: string;
    objective?: string;
    kind: string;
    lines: string[];
  }[];
  interaction_mode: string;
}

export interface ProtocolStep {
  index: number;
  kind: string;
  title: string;
  narration: string;
  duration_seconds: number;
}

export interface Protocol {
  protocol_id: string;
  title: string;
  content_class: string;
  authorization: string;
  purpose: string;
  duration_seconds: number;
  limitations: string;
  steps: ProtocolStep[];
  controls: string[];
  stop_instruction: string;
  claims: string;
}

export interface SessionSnapshot {
  session: PlatformSession;
  workflow: Workflow;
  current_phase: {
    phase: SessionPhase;
    engine: string;
    title: string;
    instructions: string;
    config: Record<string, unknown>;
  } | null;
  trials: TrialSummary[];
  open_trial: OpenTrial | null;
  experience: {
    world: World | null;
    scenario: Scenario | null;
    completed_stages: string[];
    character_turns: CharacterTurn[];
    rehearsal_difficulty?: "guided" | "standard" | "challenging";
    scaffolding?: {
      label: string;
      objective_visible: boolean;
      support_note: string;
    };
  };
  preparation: { protocol: Protocol; completed_steps: number[] } | null;
  policy: {
    version: string;
    composite: boolean;
    goal_dimensions: string[];
    selected_goal_dimensions?: string[];
    difficulty_cap?: number | null;
  };
  claims: { operating_ceiling: string; statement: string };
  observations?: { observation_id: string; source: string; value: Record<string, unknown> }[];
}

export interface Capabilities {
  operating_ceiling: string;
  claim_statement: string;
  prohibited_claims: string[];
  engines: {
    hyperion: { status: string; description: string; dimensions: string[]; composite_score: boolean };
    eidolon: { status: string; description: string; providers: GenerationProvider[] };
    hypnos: { status: string; description: string; protocols: ProtocolSummary[] };
  };
  neural: { status: string; description: string };
  scientific_notes: string[];
}

export interface GenerationProvider {
  provider_id: string;
  kind: string;
  status: string;
  description: string;
  sends_data_off_device: boolean;
}

export interface ProtocolSummary {
  protocol_id: string;
  title: string;
  content_class: string;
  authorization: string;
  enabled: boolean;
  duration_seconds: number;
  purpose: string;
  limitations: string;
}

export interface Catalog {
  exercises: { exercise_id: string; dimension: string; title: string; instructions: string }[];
  workflows: Workflow[];
  worlds: { template_id: string; title: string; summary: string }[];
  scenarios: Scenario[];
  protocols: ProtocolSummary[];
  generation_providers: GenerationProvider[];
}

export interface AnswerResult {
  trial: TrialSummary;
  feedback: string;
  score: number;
  correct: boolean;
  confidence: number;
  next_difficulty: number;
  next_trial: OpenTrial | null;
  phase_complete: boolean;
}

export interface ProgressDimension {
  dimension: string;
  observations: number;
  binary_observations: number;
  mean_score: number | null;
  posterior_mean: number;
  interval_95: [number, number];
  interval_method: string;
  uncertainty: number;
  trend_recent_minus_early: number | null;
  brier: number | null;
  brier_observations: number;
  chance_level: number | null;
  chance_level_note?: string | null;
  status: string;
}

export interface PracticePlanDimension {
  dimension: string;
  goal_selected: boolean;
  answered: number;
  last_practised_at: string | null;
  days_since: number | null;
  interval_days: number | null;
  next_due_at: string | null;
  status: "new" | "due" | "upcoming" | "practised_today";
  exercise_id: string | null;
  exercise_title: string | null;
  suggested_difficulty: number;
}

export interface PracticePlan {
  policy_version: string;
  generated_at: string;
  goal_dimensions: string[];
  dimensions: PracticePlanDimension[];
  next_practice: {
    dimension: string;
    exercise_id: string | null;
    exercise_title: string | null;
    suggested_difficulty: number;
    status: string;
    next_due_at: string | null;
    goal_selected: boolean;
  };
  rest_suggested: boolean;
  rest_note: string;
  note: string;
  total_answered: number;
}

export interface ProgressReport {
  user_id: string;
  composite: null;
  composite_note: string;
  claim_ceiling: string;
  dimensions: ProgressDimension[];
  total_observations: number;
  sessions: SessionListItem[];
  followups_due: { followup_id: string; session_id: string; due_at: string; goal: string }[];
  practice_plan: PracticePlan;
  phase_contrast?: PhaseContrast;
  retention: {
    followup_id: string;
    session_id: string;
    goal: string;
    workflow_id: string;
    due_at: string;
    completed_at: string | null;
    early: boolean;
    reflection: { vividness: number; control: number; comfort: number; agency: number; note: string; objective_score?: number; objective_exercise?: string; objective_dimension?: string; parallel_form?: ParallelFormResult };
  }[];
  interpretation: string;
}

export interface PhaseSummaryRow {
  phase: string;
  answered_trials: number;
  sessions: number;
  mean_score: number;
  accuracy: number | null;
  mean_confidence: number | null;
  mean_latency_ms: number | null;
  status: "insufficient_data" | "descriptive_only";
}

export interface PhaseContrast {
  phase_summary: { phases: PhaseSummaryRow[]; warnings: string[]; note: string };
  baseline_vs_training: {
    phase_a: string;
    phase_b: string;
    paired_sessions: number;
    mean_difference: number | null;
    minimum_difference: number | null;
    maximum_difference: number | null;
    positive_sessions: number | null;
    negative_sessions: number | null;
    sessions: {
      session_id: string;
      phase_a_mean: number;
      phase_b_mean: number;
      difference_b_minus_a: number;
      phase_a_n: number;
      phase_b_n: number;
    }[];
    status: "insufficient_data" | "descriptive_only";
    note: string;
    warnings: string[];
  };
  minimum_pairs: number;
}
export interface SessionListItem {
  session_id: string;
  workflow_id: string;
  goal: string;
  phase: SessionPhase;
  status: SessionStatus;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface CustomScenarioStageInput {
  title: string;
  objective: string;
  prompt: string;
  decision_prompt?: string;
  options?: string[];
  reaction_one?: string;
  reaction_two?: string;
}

export interface ScenarioSummary {
  scenario_id: string;
  title: string;
  summary: string;
  default_world: string;
  simulation_disclosure: string;
  stages: { stage_id: string; title: string; objective: string; prompt: string }[];
  characters: { character_id: string; name: string; role: string }[];
  interaction_mode: string;
  source?: string;
}

export interface ScenarioList {
  builtin: ScenarioSummary[];
  custom: ScenarioSummary[];
}

export interface PreparationProtocolSummary {
  protocol_id: string;
  title: string;
  content_class: string;
  authorization: string;
  enabled: boolean;
  duration_seconds: number;
  purpose: string;
  limitations: string;
  protocol_digest: string;
  review_count: number;
  review_status: "none_recorded" | "recorded_pending_authorization";
  last_reviewed_at: string | null;
  requires_expert_authorization?: boolean;
  authorization_state?:
    | "authorized"
    | "denied"
    | "revoked"
    | "not_decided"
    | "invalid_signature"
    | "evidence_missing";
  authored?: boolean;
  source?: "built_in" | "authored";
}

export interface PreparationHistoryEntry {
  session_id: string;
  goal: string;
  phase: string;
  status: string;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  protocol: {
    protocol_id: string;
    title: string;
    content_class: string;
    duration_seconds: number;
    step_count: number;
    protocol_digest: string;
  } | null;
  completed_step_count: number;
  completed_steps: number[];
  comfort_checks: {
    phase: string;
    comfort: number | null;
    timing: string | null;
    recorded_at: string;
  }[];
  comfort_before: number | null;
  comfort_after: number | null;
  comfort_change: number | null;
  reflection: Record<string, unknown> | null;
  stopped: boolean;
  skipped: boolean;
}

export interface PreparationHistory {
  user_id: string;
  count: number;
  sessions: PreparationHistoryEntry[];
  interpretation: string;
}

export interface SigningKeyInfo {
  exists: boolean;
  key_id: string | null;
  public_key: string | null;
  algorithm: "Ed25519";
  note: string;
  created?: boolean;
  replaced?: boolean;
}

export interface SignedApitManifest {
  schema_version: string;
  generated_at: string;
  export_digest: string;
  signature: {
    algorithm: "Ed25519";
    key_id: string;
    public_key: string;
    signed_digest: string;
    signature: string;
    scope: string;
    note: string;
  };
}

export interface AuthoredPreparationPayload {
  title: string;
  purpose: string;
  eligibility: string;
  limitations: string;
  content_class: "general_relaxation" | "guided_imagery" | "mental_rehearsal";
  steps: { title: string; narration: string; duration_seconds: number }[];
}

export interface AuthoredPreparationResult {
  protocol: {
    protocol_id: string;
    title: string;
    content_class: string;
    authorization: string;
    duration_seconds: number;
    steps: { index: number; title: string; narration: string; duration_seconds: number }[];
  };
  protocol_digest: string;
  created: boolean;
  note: string;
}

export interface ProtocolContrast {
  contrast: string;
  label: string;
  arm_a: string;
  arm_b: string;
  note: string;
}

export interface ProtocolTemplates {
  contrasts: ProtocolContrast[];
  dimensions: string[];
  sessions_per_arm_range: [number, number];
  retention_days_range: [number, number];
  analysis_plan: string;
  stopping_rule: string;
  boundary: string;
}

export interface ProtocolSession {
  session_index: number;
  arm: "A" | "B";
  arm_label: string;
  planned_interval_hours: number;
}

export interface Nof1Plan {
  design: string;
  contrast: string;
  contrast_label: string;
  arms: Record<"A" | "B", string>;
  primary_dimension: string;
  sessions_per_arm: number;
  total_sessions: number;
  retention_days: number;
  schedule: ProtocolSession[];
  analysis_plan: string;
  stopping_rule: string;
  blinding: string;
  minimum_pairs_for_description: number;
  limitations: string[];
}

export interface ProtocolRegistration {
  registration_id: string;
  user_id: string;
  title: string;
  contrast: string;
  primary_dimension: string;
  sessions_per_arm: number;
  retention_days: number;
  seed: number;
  plan: Nof1Plan;
  content_digest: string;
  status: string;
  created_at: string;
  boundary: string;
  attached_sessions?: number;
  next_slot?: number | null;
}

export interface ProtocolSessionLink {
  registration_id: string;
  user_id: string;
  slot_index: number;
  arm: "A" | "B";
  session_id: string;
  dimension: string;
  score: number;
  target_trials: number;
  linked_at: string;
}

export interface ProtocolPair {
  pair_index: number;
  slot_a: number;
  slot_b: number;
  session_a: string | null;
  session_b: string | null;
  score_a: number | null;
  score_b: number | null;
  difference: number | null;
  complete: boolean;
}

export interface ProtocolAnalysis {
  primary_dimension: string;
  contrast: string;
  planned_sessions: number;
  attached_sessions: number;
  complete_pairs: number;
  minimum_pairs_for_description: number;
  pairs: ProtocolPair[];
  median_difference: number | null;
  mean_difference: number | null;
  bootstrap_interval: [number, number] | null;
  bootstrap_resamples: number;
  status: "insufficient_pairs" | "descriptive_only";
  warnings: string[];
  boundary: string;
}

export interface ProtocolEligibleSession {
  session_id: string;
  goal: string;
  completed_at: string | null;
  score: number;
  target_trials: number;
}

export interface ProtocolDetail extends ProtocolRegistration {
  attached_sessions: number;
  next_slot: number | null;
  attachments: ProtocolSessionLink[];
  eligible_sessions: ProtocolEligibleSession[];
  analysis: ProtocolAnalysis;
}

export interface DataSummary {
  storage: string;
  network_sync: boolean;
  telemetry: boolean;
  counts: Record<string, number>;
  claim_ceiling: string;
}

export interface TrialCsvExport {
  content: string;
  rowCount: number;
}

export interface DataIntegrityIssue {
  code: string;
  label: string;
  count: number;
  sample_ids: string[];
}

export interface DataIntegrity {
  ok: boolean;
  checked_at: string;
  counts: Record<string, number>;
  foreign_key_violations: { table: string; rowid: number; parent: string; fkid: number }[];
  issues: DataIntegrityIssue[];
  note: string;
}

export interface LocalExport {
  schema_version: string;
  exported_at: string;
  claim_ceiling: string;
  storage: string;
  scope: string;
  counts: Record<string, number>;
  sessions: SessionExport[];
  custom_scenarios?: ScenarioSummary[];
  apit: Record<string, unknown>;
  integrity: {
    algorithm: string;
    digest: string;
    scope: string;
    verification: string;
    note: string;
  };
}

export interface SessionAudit {
  session_id: string;
  session_status: string;
  event_count: number;
  first_seq: number | null;
  last_seq: number | null;
  contiguous: boolean;
  digest_sha256: string;
  digest_note: string;
  events: {
    seq: number;
    type: string;
    phase: string;
    payload: Record<string, unknown>;
    created_at: string;
  }[];
}

export interface SessionExport {
  schema_version: string;
  exported_at: string;
  claim_ceiling: string;
  claim_statement: string;
  prohibited_claims: string[];
  session: PlatformSession;
  workflow: Record<string, unknown>;
  events: { seq: number; type: string; phase: string; payload: Record<string, unknown>; created_at: string }[];
  trials: Record<string, unknown>[];
  phase_analysis: Record<string, unknown>;
  observations: Record<string, unknown>[];
  followups: Followup[];
  export_notes: string;
}
export interface SignedSessionExport extends SessionExport {
  signature: SignedApitManifest["signature"];
}
export interface SessionPhaseCsvExport {
  content: string;
  rowCount: number;
  note: string | null;
}

export interface ApitAnalysisArm {
  condition_id: string;
  label: string;
  enrolled: number;
  complete: number;
  baseline_n: number;
  baseline_mean: number | null;
  expectancy_n: number;
  expectancy_mean: number | null;
  transfer_n: number;
  transfer_mean: number | null;
  retention_n: number;
  retention_mean: number | null;
  baseline_transfer_change?: {
    n: number;
    mean_change: number | null;
    ci95: number[] | null;
    interval_method?: string;
    interval_note?: string;
    reason: string | null;
  };
}

export interface ApitAnalysis {
  schema_version: string;
  generated_at: string;
  minimum_complete_per_arm: number;
  eligible: boolean;
  eligibility_reason: string;
  primary_contrast: string;
  effect_estimate: {
    contrast: string;
    metric: string;
    difference: number;
    ci95: number[] | null;
    interval_method: string;
    interval_note?: string;
    n_adaptive: number;
    n_control: number;
    interpretation: string;
    maturity?: string;
    maturity_note?: string;
  } | null;
  baseline_adjusted_note?: string | null;
  baseline_adjusted_contrast?: {
    method: string;
    difference: number;
    baseline_coefficient: number;
    ci95: number[] | null;
    interval_method: string;
    interval_note?: string;
    n_adaptive: number;
    n_control: number;
    interpretation: string;
  } | null;
  arms: ApitAnalysisArm[];
  data_quality: {
    enrolled: number;
    with_baseline: number;
    with_transfer: number;
    with_retention: number;
    assessment_origins?: Record<string, number>;
    stage_prerequisite_violations?: number;
    stage_prerequisite_note?: string;
    expectancy_recorded: number;
    expectancy_missing: number;
    withdrawn?: number;
    withdrawal_note?: string;
    missing_stage_counts: Record<string, number>;
    protocol_versions?: string[];
    mixed_protocol_versions?: boolean;
    allocation_methods?: string[];
    mixed_allocation_methods?: boolean;
  };
  notes: string[];
  filtered_protocol_version?: string | null;
  analysis_registration?: {
    registered: boolean;
    registration_id?: string;
    plan_digest?: string;
    protocol_digest?: string;
    created_at?: string;
    first_data_at?: string | null;
    registered_before_data?: boolean;
    timing_warning?: string | null;
    planned_sample_per_arm?: number | null;
    interim_looks?: number[];
    note?: string;
  };
  sample_monitoring?: {
    status: "planned" | "no_planned_sample";
    planned_sample_per_arm: number | null;
    interim_looks: number[];
    complete_per_arm: Record<string, number>;
    minimum_complete_primary_arm?: number;
    next_look: number | null;
    looks_crossed: number[];
    maturity: "unplanned" | "pre_interim" | "interim" | "planned_final_reached";
    note: string;
  };
}

export interface ApitAnalysisPlan {
  primary_contrast: string;
  primary_stage: string;
  secondary_outcomes: string[];
  missing_data: string;
  multiplicity: string;
  exclusions: string;
  planned_sample_per_arm?: number | null;
  interim_looks?: number[];
}

export interface ApitAnalysisRegistration {
  registration_id: string;
  experiment_id: string;
  protocol_version: string;
  protocol_digest: string;
  plan_version: string;
  plan_json: string;
  plan_digest: string;
  note: string;
  created_at: string;
}

export interface ApitProtocol {
  experiment_id: string;
  protocol_version: string;
  title: string;
  design: string;
  protocol_digest?: string;
  retention_policy?: {
    minimum_delay_hours: number;
    anchor_stage: string;
    enforcement: string;
  };
  stages: {
    stage: string;
    title: string;
    purpose: string;
    seed_strategy: string;
    held_out: boolean;
  }[];
  conditions: {
    condition_id: string;
    label: string;
    scaffold: string;
    adaptive: boolean;
    practice_exercise_id: string;
  }[];
  transfer_exercise_id: string;
  condition_delivery?: {
    implemented: string[];
    not_offered: Record<string, string>;
  };
  outcome_dimensions: string[];
  randomization: Record<string, unknown>;
  limitations: string;
  prohibited_claims: string[];
}

export interface ApitEnrollment {
  enrollment: {
    participant_id: string;
    experiment_id: string;
    condition: string;
    block_index: number;
    block_position: number;
    expectancy: number;
    expectancy_prompt_version: string;
  };
  assignment: {
    condition_id: string;
    label: string;
    scaffold: string;
    adaptive: boolean;
    practice_exercise_id: string;
  };
  protocol_version: string;
  note: string;
}

export interface ApitTrial {
  trial_id: string;
  stage: string;
  exercise_id: string;
  trial_index: number;
  trials_per_stage: number;
  condition?: string;
  difficulty?: number;
  scaffold_visible?: boolean;
  session_id?: string | null;
  item: {
    task: string;
    scene?: string;
    sequence?: string[];
    moves?: string[];
    grid?: number[];
    start?: number[];
    facing?: string;
    scaffold_visible?: boolean;
    prompt?: string;
    response_format?: Record<string, string[]>;
  };
  resumed: boolean;
}

export interface ApitTrialResult {
  trial_id: string;
  stage: string;
  score: number;
  correct: boolean;
  feedback: string;
  remaining: number;
  ready_to_record: boolean;
}

export const platformApi = {
  capabilities: () => request<Capabilities>("/capabilities"),
  catalog: () => request<Catalog>("/catalog"),
  createSession: (payload: {
    user_id: string;
    workflow_id: string;
    goal: string;
    consent: Consent;
    experience?: Record<string, unknown>;
    goal_dimensions?: string[];
  difficulty_cap?: number;
    seed?: number;
  }) => request<SessionSnapshot>("/sessions", { method: "POST", body: JSON.stringify(payload) }),
  getSession: (sessionId: string) => request<SessionSnapshot>(`/sessions/${sessionId}`),
  sessionAudit: (sessionId: string) => request<SessionAudit>(`/sessions/${sessionId}/audit`),
  exportSession: (sessionId: string) => request<SessionExport>(`/sessions/${sessionId}/export`),
  exportSignedSession: (sessionId: string) =>
    request<SignedSessionExport>(`/sessions/${sessionId}/export/signed`),
  exportSessionPhasesCsv: async (sessionId: string): Promise<SessionPhaseCsvExport> => {
    const response = await fetch(
      `${API}/api/platform/sessions/${sessionId}/export/phases.csv`,
      { cache: "no-store" },
    );
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      const detail = body?.detail;
      throw new PlatformApiError(
        typeof detail === "string" ? detail : detail?.message ?? "Could not export phases",
        typeof detail === "object" && detail ? detail?.code ?? "request_failed" : "request_failed",
        response.status,
      );
    }
    return {
      content: await response.text(),
      rowCount: Number(response.headers.get("X-Row-Count") ?? 0),
      note: response.headers.get("X-Export-Note"),
    };
  },
  dataSummary: () => request<DataSummary>("/data/summary"),
  dataIntegrity: () => request<DataIntegrity>("/data/integrity"),
  exportTrialsCsv: async (userId: string): Promise<TrialCsvExport> => {
    const response = await fetch(
      `${API}/api/platform/data/export/trials.csv?user_id=${encodeURIComponent(userId)}`,
      { cache: "no-store" },
    );
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      const detail = body?.detail;
      throw new PlatformApiError(
        typeof detail === "string" ? detail : detail?.message ?? "Could not export trials",
        typeof detail === "object" && detail ? detail?.code ?? "request_failed" : "request_failed",
        response.status,
      );
    }
    return {
      content: await response.text(),
      rowCount: Number(response.headers.get("X-Row-Count") ?? 0),
    };
  },
  preparationProtocols: () =>
    request<{ protocols: PreparationProtocolSummary[] }>("/preparation/protocols"),
  createPreparationProtocol: (payload: AuthoredPreparationPayload) =>
    request<AuthoredPreparationResult>("/preparation/protocols", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  preparationHistory: (userId: string, limit = 20) =>
    request<PreparationHistory>(
      `/preparation/history?user_id=${encodeURIComponent(userId)}&limit=${limit}`,
    ),
  scenarios: (userId?: string) =>
    request<ScenarioList>(`/scenarios${userId ? `?user_id=${encodeURIComponent(userId)}` : ""}`),
  createCustomScenario: (payload: {
    user_id: string;
    title: string;
    summary: string;
    default_world: string;
    character_name?: string;
    stages: CustomScenarioStageInput[];
  }) =>
    request<ScenarioSummary>("/scenarios/custom", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteCustomScenario: (scenarioId: string, userId: string) =>
    request<void>(
      `/scenarios/custom/${encodeURIComponent(scenarioId)}?user_id=${encodeURIComponent(userId)}`,
      { method: "DELETE" },
    ),
  exportAllData: () => request<LocalExport>("/data/export"),
  deleteAllData: (confirmation: string) =>
    request<{ deleted: boolean; counts: Record<string, number>; scope: string }>(
      `/data?confirmation=${encodeURIComponent(confirmation)}`,
      { method: "DELETE" },
    ),
  deleteUserData: (userId: string, confirmation: string) =>
    request<{ deleted: boolean; user_id: string; counts: Record<string, number>; scope: string }>(
      `/data/users/${encodeURIComponent(userId)}?confirmation=${encodeURIComponent(confirmation)}`,
      { method: "DELETE" },
    ),
  deleteSession: async (sessionId: string) => {
    const response = await fetch(`${API}/api/platform/sessions/${sessionId}`, {
      method: "DELETE",
      cache: "no-store",
    });
    if (response.status !== 204) {
      const body = await response.json().catch(() => ({}));
      const detail = body?.detail;
      throw new PlatformApiError(
        typeof detail === "string" ? detail : detail?.message ?? "Could not delete the session",
        typeof detail === "object" && detail ? detail.code ?? "request_failed" : "request_failed",
        response.status,
      );
    }
  },
  previewWorld: (payload: {
    template_id: string;
    seed: number;
    time_of_day?: string;
    weather?: string;
  }) => request<World>("/worlds/preview", { method: "POST", body: JSON.stringify(payload) }),
  worldLibrary: (userId: string) =>
    request<{ user_id: string; worlds: WorldLibraryItem[] }>(
      `/worlds/library?user_id=${encodeURIComponent(userId)}`,
    ),
  savedWorlds: (userId: string) =>
    request<{ user_id: string; worlds: SavedWorld[] }>(
      `/worlds/saved?user_id=${encodeURIComponent(userId)}`,
    ),
  saveWorld: (payload: {
    user_id: string;
    name: string;
    template_id: string;
    seed: number;
    time_of_day: string;
    weather: string;
    authored_props?: AuthoredWorldProp[];
  }) => request<SavedWorld>("/worlds/saved", { method: "POST", body: JSON.stringify(payload) }),
  exportWorld: (worldId: string, userId: string) =>
    request<WorldBundle>(
      `/worlds/saved/${worldId}/export?user_id=${encodeURIComponent(userId)}`,
    ),
  importWorld: (userId: string, bundle: WorldBundle) =>
    request<SavedWorld>("/worlds/import", {
      method: "POST",
      body: JSON.stringify({ user_id: userId, bundle }),
    }),
  branchWorld: (
    worldId: string,
    payload: { user_id: string; name: string; time_of_day: string; weather: string },
  ) =>
    request<SavedWorld>(`/worlds/saved/${worldId}/branch`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateWorldAtmosphere: (
    worldId: string,
    payload: {
      user_id: string;
      time_of_day: string;
      weather: string;
      expected_updated_at?: string;
    },
  ) =>
    request<SavedWorld>(`/worlds/saved/${worldId}/atmosphere`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateWorldProps: (
    worldId: string,
    payload: {
      user_id: string;
      authored_props: AuthoredWorldProp[];
      expected_updated_at?: string;
    },
  ) =>
    request<SavedWorld>(`/worlds/saved/${worldId}/props`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  renameWorld: (
    worldId: string,
    userId: string,
    name: string,
    expectedUpdatedAt?: string,
  ) =>
    request<SavedWorld>(`/worlds/saved/${worldId}?user_id=${encodeURIComponent(userId)}`, {
      method: "PATCH",
      body: JSON.stringify({ name, expected_updated_at: expectedUpdatedAt }),
    }),
  deleteWorld: (worldId: string, userId: string) =>
    request<void>(`/worlds/saved/${worldId}?user_id=${encodeURIComponent(userId)}`, {
      method: "DELETE",
    }),
  worldRevisions: (worldId: string, userId: string) =>
    request<WorldRevisionHistory>(
      `/worlds/saved/${worldId}/revisions?user_id=${encodeURIComponent(userId)}`,
    ),
  restoreWorldRevision: (
    worldId: string,
    userId: string,
    revision: number,
    expectedUpdatedAt?: string,
  ) =>
    request<{ world: SavedWorld; restored_from_revision: number }>(
      `/worlds/saved/${worldId}/restore`,
      {
        method: "POST",
        body: JSON.stringify({
          user_id: userId,
          revision,
          expected_updated_at: expectedUpdatedAt,
        }),
      },
    ),
  compareWorldRevisions: (
    userId: string,
    fromWorldId: string,
    fromRevision: number,
    toWorldId: string,
    toRevision: number,
  ) =>
    request<WorldComparison>(
      `/worlds/saved/compare?user_id=${encodeURIComponent(userId)}&from_world_id=${encodeURIComponent(fromWorldId)}&from_revision=${fromRevision}&to_world_id=${encodeURIComponent(toWorldId)}&to_revision=${toRevision}`,
    ),  protocolTemplates: () => request<ProtocolTemplates>("/research/protocols/templates"),
  protocols: (userId: string) =>
    request<{ user_id: string; registrations: ProtocolRegistration[] }>(
      `/research/protocols?user_id=${encodeURIComponent(userId)}`,
    ),
  registerProtocol: (payload: {
    user_id: string;
    contrast: string;
    primary_dimension: string;
    sessions_per_arm: number;
    retention_days: number;
    seed: number;
  }) =>
    request<ProtocolRegistration>("/research/protocols", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  attachProtocolSession: (
    registrationId: string,
    payload: { user_id: string; session_id: string },
  ) =>
    request<ProtocolDetail>(`/research/protocols/${registrationId}/sessions`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  detachProtocolSession: (registrationId: string, userId: string) =>
    request<ProtocolDetail>(
      `/research/protocols/${registrationId}/sessions/latest?user_id=${encodeURIComponent(userId)}`,
      { method: "DELETE" },
    ),
  protocolAnalysis: (registrationId: string, userId: string) =>
    request<ProtocolDetail>(
      `/research/protocols/${registrationId}/analysis?user_id=${encodeURIComponent(userId)}`,
    ),
  withdrawProtocol: (registrationId: string, userId: string) =>
    request<{ withdrawn: boolean; registration_id: string }>(
      `/research/protocols/${registrationId}?user_id=${encodeURIComponent(userId)}`,
      { method: "DELETE" },
    ),
  listSessions: (userId: string, limit = 12) =>
    request<{ user_id: string; sessions: SessionListItem[]; followups_due: unknown[] }>(
      `/sessions?user_id=${encodeURIComponent(userId)}&limit=${limit}`,
    ),
  advance: (
    sessionId: string,
    payload: { notes?: string; payload?: Record<string, unknown>; from_phase?: string } = {},
  ) =>
    request<SessionSnapshot>(`/sessions/${sessionId}/advance`, {
      method: "POST",
      body: JSON.stringify({
        notes: payload.notes ?? "",
        payload: payload.payload ?? {},
        ...(payload.from_phase ? { from_phase: payload.from_phase } : {}),
      }),
    }),
  answer: (
    sessionId: string,
    payload: { trial_id: string; answer: Record<string, unknown>; confidence: number; latency_ms: number },
  ) =>
    request<AnswerResult>(`/sessions/${sessionId}/trials/answer`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  nextTrial: (sessionId: string) =>
    request<OpenTrial>(`/sessions/${sessionId}/trials/next`, { method: "POST" }),
  reflection: (
    sessionId: string,
    payload: { vividness: number; control: number; comfort: number; agency: number; note: string },
  ) =>
    request<{ observation: unknown }>(`/sessions/${sessionId}/reflection`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  completeStage: (
    sessionId: string,
    stageId: string,
    decision: string | null,
    elapsedSeconds: number | null = null,
    note = "",
  ) =>
    request<{ complete: boolean; next_stage: string | null }>(`/sessions/${sessionId}/experience/stages`, {
      method: "POST",
      body: JSON.stringify({
        stage_id: stageId,
        decision,
        note,
        elapsed_seconds: elapsedSeconds,
      }),
    }),
  completeStep: (sessionId: string, stepIndex: number, comfort: number | null) =>
    request<{ complete: boolean; next_step: number | null; completed_steps: number[] }>(
      `/sessions/${sessionId}/preparation/steps`,
      { method: "POST", body: JSON.stringify({ step_index: stepIndex, comfort }) },
    ),
  pause: (sessionId: string) => request<SessionSnapshot>(`/sessions/${sessionId}/pause`, { method: "POST" }),
  resume: (sessionId: string) => request<SessionSnapshot>(`/sessions/${sessionId}/resume`, { method: "POST" }),
  cancel: (sessionId: string) => request<SessionSnapshot>(`/sessions/${sessionId}/cancel`, { method: "POST" }),
  retentionTask: (sessionId: string, followupId: string, form = 1) =>
    request<RetentionTask>(
      `/sessions/${sessionId}/followups/${followupId}/task?form=${form}`,
    ),
  answerRetention: (
    sessionId: string,
    followupId: string,
    trialId: string,
    answer: Record<string, unknown>,
    confidence: number,
    latencyMs: number,
  ) =>
    request<RetentionAnswerResult>(
      `/sessions/${sessionId}/followups/${followupId}/answer`,
      {
        method: "POST",
        body: JSON.stringify({
          trial_id: trialId,
          answer,
          confidence,
          latency_ms: latencyMs,
        }),
      },
    ),
  completeFollowup: (
    sessionId: string,
    followupId: string,
    payload: { vividness: number; control: number; comfort: number; agency: number; note: string },
  ) =>
    request<SessionSnapshot>(`/sessions/${sessionId}/followups/${followupId}/complete`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  sessionReplay: (sessionId: string) =>
    request<SessionReplay>(`/sessions/${sessionId}/replay`),
  progress: (userId: string) => request<ProgressReport>(`/progress/${encodeURIComponent(userId)}`),
  apitProtocol: () => request<ApitProtocol>("/apit/protocol"),
  apitRegistrations: () => request<ApitAnalysisRegistration[]>("/apit/registrations"),
  apitRegisterAnalysis: (payload: {
    protocol_version: string;
    protocol_digest: string;
    analysis_plan: ApitAnalysisPlan;
    note?: string;
  }) =>
    request<{ registration: ApitAnalysisRegistration; analysis_plan: ApitAnalysisPlan; note: string }>(
      "/apit/registrations",
      { method: "POST", body: JSON.stringify(payload) },
    ),
  apitAnalysis: (protocolVersion?: string) =>
    request<ApitAnalysis>(
      protocolVersion
        ? `/apit/analysis?protocol_version=${encodeURIComponent(protocolVersion)}`
        : "/apit/analysis",
    ),
  sessionObservations: (sessionId: string) =>
    request<{
      session_id: string;
      count: number;
      observations: Array<{
        observation_id: string;
        phase: string;
        kind: string;
        modality: string;
        source: string;
        quality: number;
        authorization: string;
        uncertainty: number | null;
        value: Record<string, unknown>;
        provenance: Record<string, unknown>;
        recorded_at: string;
      }>;
      note: string;
    }>(`/sessions/${encodeURIComponent(sessionId)}/observations`),
  recordSensorReplay: (
    sessionId: string,
    payload: {
      schema_version: "imagina-sensor-replay-v1";
      modality: string;
      source: string;
      authorization: string;
      sample_rate_hz: number;
      units: string;
      uncertainty?: number;
      provenance?: Record<string, unknown>;
      windows: Array<{
        start_s: number;
        end_s: number;
        quality?: number;
        features: Record<string, number>;
      }>;
    },
  ) =>
    request<{
      session_id: string;
      recorded: number;
      kind: string;
      modality: string;
      authorization: string;
      mean_quality: number;
      window_start_s: number;
      window_end_s: number;
      quality_report: {
        schema_version: string;
        windows: number;
        features: Record<
          string,
          {
            windows: number;
            mean: number;
            sd: number;
            min: number;
            max: number;
            robust_outliers: number;
            flat: boolean;
          }
        >;
        mean_quality: number;
        min_quality: number;
        usable_fraction: number;
        outlier_windows: number;
        mean_window_seconds: number;
        flags: string[];
        note: string;
      };
      note: string;
    }>(`/sessions/${encodeURIComponent(sessionId)}/observations/replay`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  apitWithdraw: (participantId: string, confirmation: string) =>
    request<{ participant_id: string; withdrawn_at: string; deleted: Record<string, number>; note: string }>(
      `/apit/participants/${encodeURIComponent(participantId)}?confirmation=${encodeURIComponent(confirmation)}`,
      { method: "DELETE" },
    ),
  apitEnroll: (
    participantId: string,
    consent: {
      voluntary_participation: boolean;
      local_data_processing: boolean;
      withdrawal_acknowledged: boolean;
    },
    expectation: number,
  ) =>
    request<ApitEnrollment>("/apit/enroll", {
      method: "POST",
      body: JSON.stringify({ participant_id: participantId, consent, expectation }),
    }),
  apitExport: () => request<Record<string, unknown>>("/apit/export"),
  apitTrialCsv: async () => {
    const response = await fetch(`${API}/api/platform/apit/export/trials.csv`, {
      cache: "no-store",
    });
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      const detail = body?.detail;
      throw new PlatformApiError(
        typeof detail === "string" ? detail : detail?.message ?? "Request failed",
        typeof detail === "object" && detail ? detail.code ?? "request_failed" : "request_failed",
        response.status,
      );
    }
    return {
      content: await response.text(),
      rowCount: Number(response.headers.get("X-Row-Count") ?? "0"),
    };
  },
  apitExportManifest: () =>
    request<{
      schema_version: string;
      export_digest: string;
      protocol_digest: string;
      protocol_version: string;
      counts: { enrollments: number; assessments: number; registrations: number };
      verification: string;
    }>("/apit/export/manifest"),
  signingKey: () => request<SigningKeyInfo>("/signing/key"),
  createSigningKey: (replaceExisting = false) =>
    request<SigningKeyInfo>("/signing/key", {
      method: "POST",
      body: JSON.stringify({ replace_existing: replaceExisting }),
    }),
  apitSignedManifest: () => request<SignedApitManifest>("/apit/export/manifest/signed"),
  apitModelRecovery: (effect = 0.0, nPerArm = 8, replicates = 50) =>
    request<{
      schema_version: string;
      simulated: boolean;
      assumptions: string;
      seed: number;
      replicates: number;
      n_per_arm: number;
      interval_method: string;
      true_effect: number;
      estimable: number;
      estimable_rate: number;
      ci_estimable: number;
      degenerate_intervals: number;
      mean_estimate: number | null;
      bias: number | null;
      ci_covers_zero_rate: number | null;
      ci_excludes_zero_rate: number | null;
      ci_covers_zero_ci95: [number, number] | null;
      ci_excludes_zero_ci95: [number, number] | null;
      mean_ci_width: number | null;
      adjusted_estimable: number;
      adjusted_estimable_rate: number;
      adjusted_ci_estimable: number;
      adjusted_degenerate_intervals: number;
      adjusted_mean_estimate: number | null;
      adjusted_bias: number | null;
      adjusted_ci_covers_zero_rate: number | null;
      adjusted_ci_excludes_zero_rate: number | null;
      adjusted_ci_covers_zero_ci95: [number, number] | null;
      adjusted_ci_excludes_zero_ci95: [number, number] | null;
      adjusted_mean_ci_width: number | null;
      warning: string;
    }>(
      `/apit/model-recovery?effect=${effect}&n_per_arm=${nPerArm}&replicates=${replicates}`,
    ),
  apitStartTrial: (participantId: string, stage: string, sessionId?: string) =>
    request<ApitTrial>(`/apit/participants/${encodeURIComponent(participantId)}/trials`, {
      method: "POST",
      body: JSON.stringify({
        stage,
        ...(sessionId?.trim() ? { session_id: sessionId.trim() } : {}),
      }),
    }),
  apitAnswerTrial: (
    participantId: string,
    trialId: string,
    response: Record<string, unknown>,
    confidence: number | null,
  ) =>
    request<ApitTrialResult>(
      `/apit/participants/${encodeURIComponent(participantId)}/trials/${encodeURIComponent(trialId)}/answer`,
      { method: "POST", body: JSON.stringify({ response, confidence }) },
    ),
  apitCompleteStage: (participantId: string, stage: string) =>
    request<Record<string, unknown>>(
      `/apit/participants/${encodeURIComponent(participantId)}/stages/${encodeURIComponent(stage)}/complete`,
      { method: "POST" },
    ),
};

export function getLocalUserId(): string {
  if (typeof window === "undefined") return "local-user";
  const key = "imagina.platform.user";
  const existing = window.localStorage.getItem(key);
  if (existing) return existing;
  const generated = `local-${Math.random().toString(36).slice(2, 10)}`;
  window.localStorage.setItem(key, generated);
  return generated;
}
