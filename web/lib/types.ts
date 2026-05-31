/**
 * Shared domain types for the frontend.
 *
 * These mirror the backend SQLModel tables (`backend/db/models.py`) and the
 * product pipeline described in `SHARED_SPEC.md`. JSON columns on the backend
 * (suffixed `_json`) are represented here as parsed, structured objects.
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
 * Mirrors the pipeline: Архитектор → Сценарист → Линтер → Критик, plus final.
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
  title?: string;
  url: string;
  snippet?: string;
}

/** Flexible research output (Gemini / Perplexity / etc.) for a project. */
export interface ResearchResult {
  id: number;
  project_id: number;
  query: string;
  provider?: string | null;
  content: string;
  sources?: ResearchSource[];
  created_at: string;
}

/** A single beat/moment surfaced by the niche multimodal analysis. */
export interface NicheMoment {
  /** Timestamp in MM:SS form, as produced by the analysis passes. */
  timestamp: string;
  label: string;
  why_it_works?: string;
}

/** Distilled, reusable profile of what makes a niche's videos work. */
export interface NicheProfile {
  id?: number;
  project_id?: number;
  summary: string;
  hooks: string[];
  pacing_notes: string[];
  structure: string[];
  hot_moments: NicheMoment[];
}

/** A competitor YouTube video analyzed via two-pass Gemini multimodal. */
export interface CompetitorVideo {
  id: number;
  project_id: number;
  url: string;
  title?: string | null;
  duration_s?: number | null;
  niche_profile?: NicheProfile | null;
  created_at: string;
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
  created_at: string;
  updated_at: string;
}
