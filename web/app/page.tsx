"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { ArrowRight, Loader2, Plus, Sparkles } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Badge, type BadgeProps } from "@/components/ui/badge";
import { api } from "@/lib/api";
import type { Project, ProjectStatus } from "@/lib/types";

const STATUS_META: Record<
  ProjectStatus,
  { label: string; variant: NonNullable<BadgeProps["variant"]> }
> = {
  idea: { label: "Idea", variant: "neutral" },
  researching: { label: "Researching", variant: "default" },
  analyzing: { label: "Analyzing", variant: "default" },
  writing: { label: "Writing", variant: "amber" },
  done: { label: "Done", variant: "success" },
};

function StatusBadge({ status }: { status: ProjectStatus }) {
  const meta = STATUS_META[status] ?? STATUS_META.idea;
  return <Badge variant={meta.variant}>{meta.label}</Badge>;
}

export default function DashboardPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [creating, setCreating] = useState(false);
  const [title, setTitle] = useState("");
  const [niche, setNiche] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.get<Project[]>("/projects");
      setProjects(data ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load projects.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleCreate = async (event: FormEvent) => {
    event.preventDefault();
    const trimmed = title.trim();
    if (!trimmed || submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      const project = await api.post<Project>("/projects", {
        title: trimmed,
        niche: niche.trim() || null,
      });
      setProjects((prev) => [project, ...prev]);
      setTitle("");
      setNiche("");
      setCreating(false);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not create project.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-8">
      <header className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-2">
          <p className="flex items-center gap-2 text-sm font-medium text-clay">
            <Sparkles className="h-4 w-4" />
            YouTube Script Studio
          </p>
          <h1 className="font-serif text-4xl tracking-tight text-ink">
            Your projects
          </h1>
          <p className="max-w-xl text-ink-muted">
            Every project moves through idea, research, niche analysis, and a
            scriptwriter pipeline that fights AI slop line by line.
          </p>
        </div>
        <Button onClick={() => setCreating((v) => !v)}>
          <Plus className="h-4 w-4" />
          New project
        </Button>
      </header>

      {creating && (
        <Card>
          <form onSubmit={handleCreate}>
            <CardHeader>
              <CardTitle>Start a new project</CardTitle>
              <CardDescription>
                Give it a working title. You can refine the angle in the idea
                chat.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-2">
                <label className="text-sm font-medium text-ink">Title</label>
                <Input
                  autoFocus
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="e.g. Why the QWERTY keyboard won"
                />
              </div>
              <div className="space-y-2">
                <label className="text-sm font-medium text-ink">
                  Niche <span className="text-ink-muted">(optional)</span>
                </label>
                <Input
                  value={niche}
                  onChange={(e) => setNiche(e.target.value)}
                  placeholder="e.g. tech history, video essays"
                />
              </div>
            </CardContent>
            <CardFooter className="justify-end gap-3">
              <Button
                type="button"
                variant="ghost"
                onClick={() => setCreating(false)}
              >
                Cancel
              </Button>
              <Button type="submit" disabled={!title.trim() || submitting}>
                {submitting ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Plus className="h-4 w-4" />
                )}
                Create
              </Button>
            </CardFooter>
          </form>
        </Card>
      )}

      {error && (
        <div className="rounded-xl border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive">
          {error}
        </div>
      )}

      {loading ? (
        <LoadingGrid />
      ) : projects.length === 0 ? (
        <EmptyState onCreate={() => setCreating(true)} />
      ) : (
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {projects.map((project) => (
            <Link
              key={project.id}
              href={`/projects/${project.id}`}
              className="group"
            >
              <Card className="h-full transition-all group-hover:-translate-y-0.5 group-hover:shadow-soft-lg">
                <CardHeader className="space-y-3">
                  <div className="flex items-start justify-between gap-3">
                    <StatusBadge status={project.status} />
                    <ArrowRight className="h-4 w-4 text-ink-muted transition-colors group-hover:text-clay" />
                  </div>
                  <CardTitle className="text-lg">{project.title}</CardTitle>
                </CardHeader>
                <CardContent>
                  <p className="line-clamp-2 text-sm text-ink-muted">
                    {project.notes?.trim() ||
                      project.niche?.trim() ||
                      "No notes yet — open to start the idea chat."}
                  </p>
                </CardContent>
              </Card>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}

function LoadingGrid() {
  return (
    <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
      {Array.from({ length: 6 }).map((_, i) => (
        <div
          key={i}
          className="h-40 animate-pulse rounded-2xl border border-border bg-surface-muted"
        />
      ))}
    </div>
  );
}

function EmptyState({ onCreate }: { onCreate: () => void }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-border bg-cream px-6 py-20 text-center">
      <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-clay-soft text-clay">
        <Sparkles className="h-7 w-7" />
      </div>
      <h2 className="font-serif text-2xl text-ink">No projects yet</h2>
      <p className="mt-2 max-w-sm text-ink-muted">
        Create your first project to start turning a raw idea into a script
        worth watching.
      </p>
      <Button onClick={onCreate} className="mt-6">
        <Plus className="h-4 w-4" />
        New project
      </Button>
    </div>
  );
}
