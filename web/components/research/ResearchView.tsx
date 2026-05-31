"use client";

import { useCallback, useEffect, useState } from "react";
import { ExternalLink, Loader2, Search, Sparkles } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError, api } from "@/lib/api";
import type { ResearchResult } from "@/lib/types";

interface ResearchViewProps {
  projectId: number;
  seedBrief?: string;
}

export function ResearchView({ projectId, seedBrief }: ResearchViewProps) {
  const [result, setResult] = useState<ResearchResult | null>(null);
  const [brief, setBrief] = useState(seedBrief ?? "");
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    (async () => {
      setLoading(true);
      try {
        const existing = await api.get<ResearchResult | null>(
          `/projects/${projectId}/research`,
        );
        if (active && existing) {
          setResult(existing);
          if (existing.query) setBrief(existing.query);
        }
      } catch (err) {
        // A 404 simply means no research has been run yet.
        if (!(err instanceof ApiError) || err.status !== 404) {
          if (active)
            setError(
              err instanceof Error ? err.message : "Failed to load research.",
            );
        }
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [projectId]);

  const run = useCallback(async () => {
    const trimmed = brief.trim();
    if (!trimmed || running) return;
    setRunning(true);
    setError(null);
    try {
      const res = await api.post<ResearchResult>(
        `/projects/${projectId}/research`,
        { brief: trimmed },
      );
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Research failed.");
    } finally {
      setRunning(false);
    }
  }, [brief, projectId, running]);

  return (
    <div className="grid gap-6 lg:grid-cols-[360px_1fr]">
      <Card className="h-fit">
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-lg">
            <Search className="h-5 w-5 text-clay" />
            Research brief
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <p className="text-xs text-ink-muted">
            Research runs against your Channel DNA: the angle, audience, and the
            gaps competitors leave open are folded into every query.
          </p>
          <Textarea
            value={brief}
            onChange={(e) => setBrief(e.target.value)}
            rows={5}
            placeholder="What should we dig into? Add the angle, audience, and any open questions."
            className="resize-none"
          />
          <Button
            onClick={() => void run()}
            disabled={!brief.trim() || running}
            className="w-full"
          >
            {running ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Researching...
              </>
            ) : (
              <>
                <Sparkles className="h-4 w-4" />
                {result ? "Re-run research" : "Run research"}
              </>
            )}
          </Button>
          {error && <p className="text-sm text-destructive">{error}</p>}
        </CardContent>
      </Card>

      <div className="space-y-6">
        {loading ? (
          <div className="h-64 w-full animate-pulse rounded-2xl bg-surface-muted" />
        ) : !result ? (
          <EmptyResearch />
        ) : (
          <ResearchResultView result={result} />
        )}
      </div>
    </div>
  );
}

function EmptyResearch() {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-border bg-cream px-6 py-20 text-center">
      <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-clay-soft text-clay">
        <Search className="h-6 w-6" />
      </div>
      <h3 className="font-serif text-xl text-ink">No research yet</h3>
      <p className="mt-2 max-w-sm text-sm text-ink-muted">
        Run research to gather source-backed facts and candidate angles before
        you write.
      </p>
    </div>
  );
}

function ResearchResultView({ result }: { result: ResearchResult }) {
  const sources = result.sources ?? [];
  const keyFacts = result.key_facts ?? [];
  const angles = result.angles ?? [];
  return (
    <>
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-lg">
            Findings
            {result.provider && (
              <Badge variant="neutral" className="font-normal">
                {result.provider}
              </Badge>
            )}
          </CardTitle>
        </CardHeader>
        <CardContent>
          <p className="whitespace-pre-wrap leading-relaxed text-ink">
            {result.summary || "No findings returned."}
          </p>
        </CardContent>
      </Card>

      {keyFacts.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-lg">
              Key facts
              <Badge variant="neutral">{keyFacts.length}</Badge>
            </CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="space-y-2">
              {keyFacts.map((fact, i) => (
                <li key={i} className="flex gap-3 text-ink">
                  <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-clay-soft text-xs font-semibold text-clay">
                    {i + 1}
                  </span>
                  <span className="leading-relaxed">{fact}</span>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}

      {angles.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-lg">
              Candidate angles
              <Badge variant="amber">{angles.length}</Badge>
            </CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="space-y-2">
              {angles.map((angle, i) => (
                <li
                  key={i}
                  className="rounded-xl border border-border bg-cream px-3 py-2 text-sm leading-relaxed text-ink"
                >
                  {angle}
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}

      {sources.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-lg">
              Sources
              <Badge variant="neutral">{sources.length}</Badge>
            </CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="space-y-4">
              {sources.map((src, i) => (
                <li key={i} className="space-y-1">
                  <a
                    href={src.url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-2 text-sm font-medium text-clay hover:underline"
                  >
                    <ExternalLink className="h-3.5 w-3.5 shrink-0" />
                    <span className="truncate">{src.title || src.url}</span>
                  </a>
                  {src.snippet && (
                    <p className="text-sm leading-relaxed text-ink-muted">
                      {src.snippet}
                    </p>
                  )}
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}
    </>
  );
}
