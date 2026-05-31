"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  ArrowLeft,
  Lightbulb,
  PenLine,
  Search,
  Target,
  type LucideIcon,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { ChatPanel } from "@/components/idea/ChatPanel";
import { ResearchView } from "@/components/research/ResearchView";
import { NicheView } from "@/components/niche/NicheView";
import { ScriptEditor } from "@/components/script/ScriptEditor";
import { cn } from "@/lib/utils";
import { ApiError, api } from "@/lib/api";
import type { ChannelDNA, Project, ProjectStatus } from "@/lib/types";

type StepValue = "idea" | "niche" | "research" | "script";

const STATUS_LABEL: Record<ProjectStatus, string> = {
  idea: "Idea",
  researching: "Researching",
  analyzing: "Analyzing",
  writing: "Writing",
  done: "Done",
};

const STEPS: {
  value: StepValue;
  label: string;
  hint: string;
  icon: LucideIcon;
  step: number;
}[] = [
  {
    value: "idea",
    label: "Idea",
    hint: "Lock the angle and Channel DNA with the Idea Director.",
    icon: Lightbulb,
    step: 1,
  },
  {
    value: "niche",
    label: "Competitors",
    hint: "Extract Competitor DNA \u2014 the starting intel for everything after.",
    icon: Target,
    step: 2,
  },
  {
    value: "research",
    label: "Research",
    hint: "Gather facts and angles, grounded in your DNA and the niche gaps.",
    icon: Search,
    step: 3,
  },
  {
    value: "script",
    label: "Script",
    hint: "Draft a script where every line has to earn its weight.",
    icon: PenLine,
    step: 4,
  },
];

export default function ProjectWorkspacePage() {
  const params = useParams<{ id: string }>();
  const projectId = Number(params?.id);
  const validId = Number.isFinite(projectId);

  const [project, setProject] = useState<Project | null>(null);
  const [dna, setDna] = useState<ChannelDNA | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [active, setActive] = useState<StepValue>("idea");

  const loadDna = useCallback(async () => {
    if (!validId) return;
    try {
      const data = await api.get<ChannelDNA | null>(`/projects/${projectId}/dna`);
      setDna(data ?? null);
    } catch (err) {
      if (!(err instanceof ApiError) || err.status !== 404) {
        // DNA is best-effort context; ignore load failures here.
      }
      setDna(null);
    }
  }, [projectId, validId]);

  const load = useCallback(async () => {
    if (!validId) {
      setError("Invalid project.");
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const data = await api.get<Project>(`/projects/${projectId}`);
      setProject(data);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load project.");
    } finally {
      setLoading(false);
    }
  }, [projectId, validId]);

  useEffect(() => {
    void load();
  }, [load]);

  // Refresh the DNA context strip whenever the user switches stages, since
  // earlier stages (Idea, Competitors) enrich it.
  useEffect(() => {
    void loadDna();
  }, [loadDna, active]);

  const activeHint = STEPS.find((s) => s.value === active)?.hint;

  return (
    <div className="space-y-8">
      <Link
        href="/"
        className="inline-flex items-center gap-2 text-sm font-medium text-ink-muted transition-colors hover:text-clay"
      >
        <ArrowLeft className="h-4 w-4" />
        All projects
      </Link>

      <header>
        {loading ? (
          <div className="h-10 w-72 animate-pulse rounded-lg bg-surface-muted" />
        ) : error ? (
          <div className="rounded-xl border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive">
            {error}
          </div>
        ) : (
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="font-serif text-3xl tracking-tight text-ink">
              {project?.title}
            </h1>
            {project && (
              <Badge variant="neutral">
                {STATUS_LABEL[project.status] ?? project.status}
              </Badge>
            )}
            {project?.niche && (
              <span className="text-sm text-ink-muted">{project.niche}</span>
            )}
          </div>
        )}
      </header>

      {!error && <DnaStrip dna={dna} />}

      {!error && (
        <>
          <nav className="inline-flex flex-wrap gap-1 rounded-2xl border border-border bg-cream p-1">
            {STEPS.map((s) => {
              const isActive = active === s.value;
              const Icon = s.icon;
              return (
                <button
                  key={s.value}
                  type="button"
                  onClick={() => setActive(s.value)}
                  className={cn(
                    "inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-medium transition-colors",
                    isActive
                      ? "bg-surface text-clay shadow-soft"
                      : "text-ink-muted hover:text-ink",
                  )}
                >
                  <span
                    className={cn(
                      "flex h-5 w-5 items-center justify-center rounded-full text-xs font-semibold",
                      isActive
                        ? "bg-clay text-clay-foreground"
                        : "bg-surface-muted text-ink-muted",
                    )}
                  >
                    {s.step}
                  </span>
                  <Icon className="h-4 w-4" />
                  {s.label}
                </button>
              );
            })}
          </nav>

          {activeHint && (
            <p className="-mt-4 text-sm text-ink-muted">{activeHint}</p>
          )}

          {validId && (
            <div className="animate-fade-in">
              {active === "idea" && (
                <ChatPanel
                  projectId={projectId}
                  onFinalized={() => {
                    setActive("niche");
                    void load();
                    void loadDna();
                  }}
                />
              )}
              {active === "niche" && (
                <NicheView projectId={projectId} onAnalyzed={() => void loadDna()} />
              )}
              {active === "research" && (
                <ResearchView projectId={projectId} seedBrief={project?.title} />
              )}
              {active === "script" && <ScriptEditor projectId={projectId} />}
            </div>
          )}
        </>
      )}
    </div>
  );
}

function DnaStrip({ dna }: { dna: ChannelDNA | null }) {
  const chips: { label: string; value: string }[] = [];
  if (dna?.niche) chips.push({ label: "Niche", value: dna.niche });
  if (dna?.angle) chips.push({ label: "Angle", value: dna.angle });
  if (dna?.audience) chips.push({ label: "Audience", value: dna.audience });
  if (dna?.tone) chips.push({ label: "Tone", value: dna.tone });
  const competitors = dna?.competitor_titles?.length ?? 0;

  if (chips.length === 0 && competitors === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-border bg-cream px-4 py-3 text-sm text-ink-muted">
        Channel DNA fills in after the Idea stage and grows as you analyze
        competitors. It is the through-line every stage builds on.
      </div>
    );
  }

  return (
    <div className="rounded-2xl border border-border bg-cream px-4 py-3">
      <div className="mb-2 flex items-center gap-2">
        <Target className="h-4 w-4 text-clay" />
        <span className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
          Channel DNA
        </span>
        {competitors > 0 && (
          <Badge variant="amber" className="font-normal">
            {competitors} competitor titles
          </Badge>
        )}
      </div>
      <div className="flex flex-wrap gap-2">
        {chips.length === 0 ? (
          <span className="text-sm text-ink-muted">
            DNA captured \u2014 analyze competitors to enrich it.
          </span>
        ) : (
          chips.map((chip) => (
            <span
              key={chip.label}
              className="inline-flex items-center gap-1.5 rounded-full border border-border bg-surface px-3 py-1 text-sm"
            >
              <span className="text-xs font-semibold uppercase tracking-wide text-ink-muted">
                {chip.label}
              </span>
              <span className="text-ink">{chip.value}</span>
            </span>
          ))
        )}
      </div>
    </div>
  );
}
