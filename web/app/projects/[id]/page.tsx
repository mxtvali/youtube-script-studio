"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  ArrowLeft,
  Lightbulb,
  PenLine,
  Search,
  Telescope,
  type LucideIcon,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { ChatPanel } from "@/components/idea/ChatPanel";
import { ResearchView } from "@/components/research/ResearchView";
import { NicheView } from "@/components/niche/NicheView";
import { ScriptEditor } from "@/components/script/ScriptEditor";
import { cn } from "@/lib/utils";
import { api } from "@/lib/api";
import type { Project, ProjectStatus } from "@/lib/types";

type StepValue = "idea" | "research" | "niche" | "script";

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
  icon: LucideIcon;
  step: number;
}[] = [
  { value: "idea", label: "Idea", icon: Lightbulb, step: 1 },
  { value: "research", label: "Research", icon: Search, step: 2 },
  { value: "niche", label: "Niche", icon: Telescope, step: 3 },
  { value: "script", label: "Script", icon: PenLine, step: 4 },
];

export default function ProjectWorkspacePage() {
  const params = useParams<{ id: string }>();
  const projectId = Number(params?.id);
  const validId = Number.isFinite(projectId);

  const [project, setProject] = useState<Project | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [active, setActive] = useState<StepValue>("idea");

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

          {validId && (
            <div className="animate-fade-in">
              {active === "idea" && (
                <ChatPanel
                  projectId={projectId}
                  onFinalized={() => {
                    setActive("research");
                    void load();
                  }}
                />
              )}
              {active === "research" && (
                <ResearchView
                  projectId={projectId}
                  seedBrief={project?.title}
                />
              )}
              {active === "niche" && <NicheView projectId={projectId} />}
              {active === "script" && <ScriptEditor projectId={projectId} />}
            </div>
          )}
        </>
      )}
    </div>
  );
}
