/**
 * Shared domain types for the frontend.
 *
 * These mirror the backend SQLModel tables (`backend/db/models.py`) and the
 * product pipeline. JSON columns on the backend (suffixed `_json`) are
 * represented here as parsed, structured objects.
 */

/** Lifecycle stage of a project, mirroring the product flow. */
export type ProjectStatus =
  | "idea"
  | "researching"
  | "analyzing"
  | "writing"
  | "done";

/** Author role for a single idea-chat message. */
export type MessageRole = "user" | "assistant";

/** Lifecycle stage of a script. */
export type ScriptStatus = "draft" | "in_progress" | "final";

/**
 * Scriptwriter pipeline stage for a single script version.
 */
export type ScriptStage =
  | "architect"
  | "writer"
  | "linter"
  | "critic"
  | "final";

/** A single YouTube script project (top-level unit of work). */
export interface Project {
  id: number;
  title: string;
  niche?: string | null;
  status: ProjectStatus;
  notes?: string | null;
  created_at: string;
  updated_at: string;
}

/** A single message in a project's idea-chat transcript. */
export interface IdeaMessage {
  id: number;
  project_id: number;
  role: MessageRole;
  content: string;
  created_at: string;
}

/** A cited source returned alongside research output. */
export interface ResearchSource {
  url: string;
  title?: string | null;
  snippet?: string | null;
}

/**
 * Structured research output for a project. Produced after the Competitor DNA
 * stage so the brief is already grounded in the niche's angle and gaps.
 */
export interface ResearchResult {
  id: number;
  project_id: number;
  query: string;
  provider?: string | null;
  summary: string;
  key_facts: string[];
  angles: string[];
  sources: ResearchSource[];
  created_at: string;
}

/** A single beat/moment surfaced by the niche multimodal analysis. */
export interface NicheMoment {
  /** Timestamp in MM:SS form, as produced by the analysis passes. */
  timestamp: string;
  label: string;
  why_it_works?: string;
}

/**
 * The synthesized competitor / niche DNA, distilled across every analyzed
 * competitor video. This is the upstream input that feeds Research and Script.
 */
export interface NicheProfile {
  hooks_that_work: string[];
  pacing: string[];
  recurring_beats: string[];
  visual_patterns: string[];
  audience_promises: string[];
  gaps_to_exploit: string[];
}

/** A competitor YouTube video analyzed via two-pass Gemini multimodal. */
export interface CompetitorVideo {
  id: number;
  project_id: number;
  url: string;
  title?: string | null;
  duration_s?: number | null;
  created_at: string;
}

/** Competitor stage payload: the synthesized profile + the analyzed videos. */
export interface NicheAnalyzeResult {
  niche_profile: NicheProfile | null;
  videos: CompetitorVideo[];
}

/**
 * Per-axis scoring for a script version. The critic stage emits one of these so
 * every line can be held accountable to "having weight".
 */
export interface ScorecardAxis {
  name: string;
  score: number;
  max: number;
  notes?: string;
}

/** Aggregate quality scorecard attached to a script version. */
export interface Scorecard {
  total: number;
  max: number;
  axes: ScorecardAxis[];
  /** Lines flagged as slop / low-weight by the linter or critic. */
  flagged_lines?: string[];
  verdict?: string;
}

/** A single pipeline-stage version of a script. */
export interface ScriptVersion {
  id: number;
  script_id: number;
  stage: ScriptStage;
  content: string;
  scorecard?: Scorecard | null;
  created_at: string;
}

/** A script belonging to a project; owns one or more versions. */
export interface Script {
  id: number;
  project_id: number;
  title: string;
  status: ScriptStatus;
  versions?: ScriptVersion[];
  scorecard?: Scorecard | null;
  created_at: string;
  updated_at: string;
}

/**
 * The distilled creative DNA for a project's channel/video direction.
 * Filled conversationally by the Idea Director and enriched by competitor
 * analysis, then honored across Research and Script.
 */
export interface ChannelDNA {
  project_id: number;
  niche?: string | null;
  angle?: string | null;
  audience?: string | null;
  tone?: string | null;
  summary?: string | null;
  hooks_that_work: string[];
  gaps_to_exploit: string[];
  audience_promises: string[];
  recurring_beats: string[];
  pacing: string[];
  competitor_titles: string[];
  competitor_handles: string[];
  updated_at?: string | null;
}

/** Result of locking in the idea: auto-filled DNA + advanced project. */
export interface IdeaFinalizeResult {
  dna: ChannelDNA;
  project: Project;
  llm_used: boolean;
  note?: string | null;
}

/** Outbound provider config (API key masked to a boolean). */
export interface ProviderView {
  base_url?: string | null;
  has_key: boolean;
}

/** Inbound provider config (base URL + optional API key). */
export interface ProviderSetting {
  base_url?: string;
  api_key?: string;
}

/** Effective router configuration (API keys masked). */
export interface SettingsView {
  default_provider?: string | null;
  default_model?: string | null;
  roles: Record<string, string>;
  providers: Record<string, ProviderView>;
  available_roles: string[];
}

/** Inbound settings update from the Settings page. */
export interface SettingsPayload {
  default_provider?: string | null;
  default_model?: string | null;
  roles: Record<string, string>;
  providers: Record<string, ProviderSetting>;
}

/** Outcome of a role connectivity probe. */
export interface RoleTestResult {
  ok: boolean;
  role: string;
  model_ref?: string | null;
  provider?: string | null;
  model?: string | null;
  latency_ms?: number | null;
  sample?: string | null;
  error?: string | null;
}

/** A single parsed competitor video title. */
export interface CompetitorTitleItem {
  title: string;
  url?: string | null;
  views?: number | null;
}

/** Parsed titles (or an error) for one competitor channel. */
export interface CompetitorChannelResult {
  handle: string;
  url?: string | null;
  titles: CompetitorTitleItem[];
  error?: string | null;
}

/** Aggregate response for a competitor-titles request. */
export interface CompetitorTitlesResponse {
  channels: CompetitorChannelResult[];
  all_titles: string[];
}
