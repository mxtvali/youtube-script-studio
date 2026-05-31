"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Check, Loader2, Play, Save, Sparkles } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Scorecard } from "@/components/script/Scorecard";
import { cn } from "@/lib/utils";
import { ApiError, api, streamSSEEvents } from "@/lib/api";
import type {
  Scorecard as ScorecardData,
  Script,
  ScriptStage,
  ScriptVersion,
} from "@/lib/types";

interface ScriptEditorProps {
  projectId: number;
}

const PIPELINE: { stage: ScriptStage; label: string; role: string }[] = [
  { stage: "architect", label: "Architect", role: "\u0410\u0440\u0445\u0438\u0442\u0435\u043a\u0442\u043e\u0440" },
  { stage: "writer", label: "Writer", role: "\u0421\u0446\u0435\u043d\u0430\u0440\u0438\u0441\u0442" },
  { stage: "linter", label: "Linter", role: "\u041b\u0438\u043d\u0442\u0435\u0440" },
  { stage: "critic", label: "Critic", role: "\u041a\u0440\u0438\u0442\u0438\u043a" },
];

const STAGE_ORDER: ScriptStage[] = [
  "architect",
  "writer",
  "linter",
  "critic",
  "final",
];

export function ScriptEditor({ projectId }: ScriptEditorProps) {
  const [script, setScript] = useState<Script | null>(null);
  const [draft, setDraft] = useState("");
  const [dirty, setDirty] = useState(false);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activeStage, setActiveStage] = useState<ScriptStage | null>(null);
  const [transcript, setTranscript] = useState("");

  const transcriptRef = useRef<HTMLDivElement | null>(null);

  const finalVersion = useMemo<ScriptVersion | null>(() => {
    const versions = script?.versions ?? [];
    return (
      versions.find((v) => v.stage === "final") ??
      versions[versions.length - 1] ??
      null
    );
  }, [script]);

  const scorecard = useMemo<ScorecardData | null>(() => {
    const versions = script?.versions ?? [];
    for (const stage of [...STAGE_ORDER].reverse()) {
      const match = versions.find((v) => v.stage === stage && v.scorecard);
      if (match?.scorecard) return match.scorecard;
    }
    return script?.scorecard ?? null;
  }, [script]);

  const applyScript = useCallback((next: Script | null) => {
    setScript(next);
    const versions = next?.versions ?? [];
    const final =
      versions.find((v) => v.stage === "final") ??
      versions[versions.length - 1] ??
      null;
    setDraft(final?.content ?? "");
    setDirty(false);
  }, []);

  useEffect(() => {
    let active = true;
    (async () => {
      setLoading(true);
      try {
        const data = await api.get<Script | null>(
          `/projects/${projectId}/script`,
        );
        if (active) applyScript(data ?? null);
      } catch (err) {
        if (!(err instanceof ApiError) || err.status !== 404) {
          if (active)
            setError(
              err instanceof Error ? err.message : "Failed to load script.",
            );
        }
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [projectId, applyScript]);

  useEffect(() => {
    transcriptRef.current?.scrollTo({
      top: transcriptRef.current.scrollHeight,
      behavior: "smooth",
    });
  }, [transcript]);

  const run = useCallback(async () => {
    if (running) return;
    setRunning(true);
    setError(null);
    setTranscript("");
    setActiveStage("architect");
    let streamError: string | null = null;
    try {
      await streamSSEEvents(
        `/projects/${projectId}/script/run`,
        {},
        (ev) => {
          if (ev.event === "done") return;
          let payload: Record<string, unknown> | null = null;
          try {
            payload = ev.data ? JSON.parse(ev.data) : null;
          } catch {
            payload = null;
          }
          if (ev.event === "error" || (payload && payload.error)) {
            streamError =
              (payload?.error as string) ?? "The pipeline failed.";
            return;
          }
          if (ev.event === "start") {
            setActiveStage("architect");
            return;
          }
          if (ev.event === "stage" && payload) {
            const stage = payload.stage as ScriptStage | undefined;
            if (stage && (STAGE_ORDER as string[]).includes(stage)) {
              setActiveStage(stage);
            }
            if (typeof payload.content === "string") {
              const header = stage
                ? `\n\n=== ${stage.toUpperCase()} ===\n`
                : "\n";
              setTranscript((prev) => prev + header + payload!.content);
            }
          }
        },
      );
      if (streamError) {
        setError(streamError);
      } else {
        const refreshed = await api.get<Script | null>(
          `/projects/${projectId}/script`,
        );
        applyScript(refreshed ?? null);
        setActiveStage("final");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "The pipeline failed.");
    } finally {
      setRunning(false);
    }
  }, [projectId, running, applyScript]);

  const save = useCallback(async () => {
    if (saving || !dirty) return;
    setSaving(true);
    setError(null);
    try {
      const updated = await api.patch<Script>(`/projects/${projectId}/script`, {
        content: draft,
      });
      applyScript(updated);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not save the script.",
      );
    } finally {
      setSaving(false);
    }
  }, [saving, dirty, projectId, draft, applyScript]);

  const stageIndex = activeStage ? STAGE_ORDER.indexOf(activeStage) : -1;

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_320px]">
      <div className="space-y-6">
        <Card>
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <CardTitle className="text-lg">Scriptwriter pipeline</CardTitle>
            <Button onClick={() => void run()} disabled={running}>
              {running ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Running...
                </>
              ) : (
                <>
                  <Play className="h-4 w-4" />
                  {finalVersion ? "Re-run" : "Run pipeline"}
                </>
              )}
            </Button>
          </CardHeader>
          <CardContent className="space-y-4">
            <p className="text-xs text-ink-muted">
              Architect to Writer to Linter to Critic. Each stage inherits your
              Channel DNA, the competitor signal, and the research findings.
            </p>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {PIPELINE.map((step) => {
                const idx = STAGE_ORDER.indexOf(step.stage);
                const done = stageIndex > idx || activeStage === "final";
                const current = activeStage === step.stage;
                return (
                  <div
                    key={step.stage}
                    className={cn(
                      "rounded-xl border px-3 py-2.5 transition-colors",
                      current
                        ? "border-clay bg-clay-soft"
                        : done
                          ? "border-border bg-surface-muted"
                          : "border-border bg-surface",
                    )}
                  >
                    <div className="flex items-center gap-2">
                      <span
                        className={cn(
                          "flex h-5 w-5 items-center justify-center rounded-full text-xs font-semibold",
                          done || current
                            ? "bg-clay text-clay-foreground"
                            : "bg-surface-muted text-ink-muted",
                        )}
                      >
                        {done ? <Check className="h-3 w-3" /> : idx + 1}
                      </span>
                      {current && (
                        <Loader2 className="h-3.5 w-3.5 animate-spin text-clay" />
                      )}
                    </div>
                    <p className="mt-2 text-sm font-medium text-ink">
                      {step.label}
                    </p>
                    <p className="text-xs text-ink-muted">{step.role}</p>
                  </div>
                );
              })}
            </div>

            {(running || transcript) && (
              <div
                ref={transcriptRef}
                className="max-h-56 overflow-y-auto whitespace-pre-wrap rounded-xl border border-border bg-cream px-4 py-3 font-mono text-xs leading-relaxed text-ink-muted"
              >
                {transcript || "Waiting for the first stage..."}
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <CardTitle className="text-lg">Final script</CardTitle>
            <Button
              variant="secondary"
              onClick={() => void save()}
              disabled={!dirty || saving}
            >
              {saving ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Save className="h-4 w-4" />
              )}
              Save
            </Button>
          </CardHeader>
          <CardContent>
            {loading ? (
              <div className="h-80 w-full animate-pulse rounded-xl bg-surface-muted" />
            ) : draft || finalVersion ? (
              <Textarea
                value={draft}
                onChange={(e) => {
                  setDraft(e.target.value);
                  setDirty(true);
                }}
                className="min-h-[28rem] resize-y font-mono text-sm leading-relaxed"
                placeholder="Your polished script will appear here."
              />
            ) : (
              <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-border bg-cream px-6 py-16 text-center">
                <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-clay-soft text-clay">
                  <Sparkles className="h-6 w-6" />
                </div>
                <h3 className="font-serif text-xl text-ink">No script yet</h3>
                <p className="mt-2 max-w-sm text-sm text-ink-muted">
                  Run the pipeline to draft a script where every line has to
                  earn its weight.
                </p>
              </div>
            )}
            {error && <p className="mt-3 text-sm text-destructive">{error}</p>}
          </CardContent>
        </Card>
      </div>

      <div className="lg:sticky lg:top-6 lg:self-start">
        <Scorecard scorecard={scorecard} />
      </div>
    </div>
  );
}
