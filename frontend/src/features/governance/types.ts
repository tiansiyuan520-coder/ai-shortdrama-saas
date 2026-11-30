export type StablePrompt = {
  id: string;
  project_id: string;
  name: string;
  purpose: string;
  target_type: string;
  target_id: string;
  current_version_id: string | null;
  revision: number;
  status: string;
  created_at: string;
  updated_at: string;
};

export type PromptReference = {
  slot_key: string;
  role: string;
  source_type: string;
  source_id: string;
  source_version_id: string | null;
  required: boolean;
  ordinal: number;
  source_content_digest: string;
};

export type PromptConstraint = {
  constraint_type: "NEGATIVE" | "CONTINUITY" | "CONTENT" | "PLATFORM";
  text: string;
  ordinal: number;
};

export type PromptVersion = {
  id: string;
  project_id: string;
  prompt_id: string;
  version_no: number;
  instruction: string;
  negative_prompt: string;
  adapter_key: string;
  adapter_version: number;
  generation_purpose: string;
  generation_task_ref: string | null;
  schema_version: number;
  content_digest: string;
  basis_digest: string;
  created_by: string;
  created_at: string;
  references: PromptReference[];
  constraints: PromptConstraint[];
};

export type ReviewEvidence = {
  source_type: string;
  source_id: string;
  source_version_id: string | null;
  role: string;
  ordinal: number;
  source_content_digest: string;
};

export type ReviewDecision = {
  id: string;
  project_id: string;
  target_type: string;
  target_id: string;
  target_version_id: string;
  target_content_digest: string;
  target_basis_digest: string;
  review_type: string;
  decision: "APPROVED" | "REJECTED" | "CHANGES_REQUESTED";
  reviewer_ref: string;
  reviewer_role: string;
  note: string;
  decided_at: string;
  supersedes_review_id: string | null;
  created_by: string;
  evidence: ReviewEvidence[];
};

export type VersionLock = {
  id: string;
  project_id: string;
  target_type: string;
  target_id: string;
  target_version_id: string;
  target_content_digest: string;
  target_basis_digest: string;
  review_decision_id: string;
  status: "ACTIVE" | "RELEASED";
  locked_by: string;
  lock_reason: string;
  released_by: string | null;
  release_reason: string | null;
  released_at: string | null;
  created_at: string;
};

export type ContinuityIssue = {
  id: string;
  project_id: string;
  episode_id: string | null;
  scene_id: string | null;
  shot_id: string | null;
  asset_id: string | null;
  issue_type: string;
  severity: string;
  description: string;
  status: "OPEN" | "ACKNOWLEDGED" | "RESOLVED" | "WAIVED";
  source_version_type: string | null;
  source_version_id: string | null;
  downstream_version_type: string | null;
  downstream_version_id: string | null;
  resolved_by: string | null;
  resolution_note: string | null;
  resolved_at: string | null;
  created_at: string;
  updated_at: string;
  evidence: ReviewEvidence[];
};

export type ContinuityEvent = {
  id: string;
  issue_id: string;
  seq: number;
  previous_status: string | null;
  status: string;
  actor_ref: string;
  note: string;
  created_at: string;
};

export type ArtifactStable = {
  id: string;
  project_id: string;
  name: string;
  artifact_type: string;
  target_type: string;
  target_id: string;
  current_version_id: string | null;
  revision: number;
  currency_status: "CURRENT" | "STALE" | "BLOCKED" | "MISSING";
  status: string;
  created_at: string;
  updated_at: string;
};

export type ArtifactInput = {
  source_type: string;
  source_id: string;
  source_version_id: string | null;
  role: string;
  ordinal: number;
  source_content_digest: string;
};

export type ArtifactVersion = {
  id: string;
  project_id: string;
  artifact_id: string;
  version_no: number;
  payload_type: string;
  payload: Record<string, unknown>;
  payload_schema_version: number;
  summary: string;
  content_digest: string;
  basis_digest: string;
  created_by: string;
  created_at: string;
  inputs: ArtifactInput[];
  media: Array<{
    media_id: string;
    role: string;
    ordinal: number;
    media_sha256: string;
  }>;
};

export type ArtifactDependency = {
  id: string;
  project_id: string;
  upstream_artifact_version_id: string | null;
  upstream_business_type: string | null;
  upstream_business_id: string | null;
  upstream_business_version_id: string | null;
  downstream_artifact_version_id: string;
  relation_type: string;
  ordinal: number;
  created_at: string;
};
