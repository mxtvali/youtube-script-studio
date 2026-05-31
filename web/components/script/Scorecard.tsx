"use client";

import { AlertTriangle, Gauge } from "lucide-react";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import type { Scorecard as ScorecardData, ScorecardAxis } from "@/lib/types";

interface ScorecardProps {
  scorecard: ScorecardData | null;
  className?: string;
}

function ratioOf(value: number, max: number): number {
  if (!max || Number.isNaN(value) || Number.isNaN(max)) return 0;
  return Math.max(0, Math.min(1, value / max));
}

function toneFor(ratio: number): { bar: string; text: string } {
  if (ratio >= 0.75) return { bar: "bg-clay", text: "text-clay" };
  if (ratio >= 0.5) return { bar: "bg-amber", text: "text-amber-foreground" };
  return { bar: "bg-destructive", text: "text-destructive" };
}

function toNumber(value: unknown): number {
  const n = typeof value === "number" ? value : Number(value);
  return Number.isFinite(n) ? n : 0;
}

/**
 * Normalize whatever the model returned into a render-safe scorecard. Models
 * other than Gemini (e.g. DeepSeek via OpenRouter) don't always honor the
 * strict JSON schema, so axes/flagged_lines/total/max may be missing or the
 * wrong type. We coerce defensively rather than trust the shape.
 */
function normalizeAxis(raw: unknown): ScorecardAxis | null {
  if (!raw || typeof raw !== "object") return null;
  const a = raw as Record<string, unknown>;
  const name =
    typeof a.name === "string" && a.name.trim() ? a.name : "Axis";
  return {
    name,
    score: toNumber(a.score),
    max: toNumber(a.max) || 10,
    notes: typeof a.notes === "string" ? a.notes : undefined,
  };
}

export function Scorecard({ scorecard, className }: ScorecardProps) {
  const axes: ScorecardAxis[] = Array.isArray(scorecard?.axes)
    ? (scorecard!.axes
        .map(normalizeAxis)
        .filter(Boolean) as ScorecardAxis[])
    : [];
  const flaggedLines: string[] = Array.isArray(scorecard?.flagged_lines)
    ? scorecard!.flagged_lines!.filter(
        (l): l is string => typeof l === "string" && l.trim().length > 0,
      )
    : [];
  const total = toNumber(scorecard?.total);
  const max =
    toNumber(scorecard?.max) ||
    axes.reduce((sum, axis) => sum + (axis.max || 0), 0);
  const verdict =
    typeof scorecard?.verdict === "string" ? scorecard.verdict : null;
  const hasDetail = axes.length > 0 || flaggedLines.length > 0 || total > 0;

  return (
    <Card className={cn(className)}>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-lg">
          <Gauge className="h-5 w-5 text-clay" />
          Scorecard
        </CardTitle>
      </CardHeader>
      <CardContent>
        {!scorecard ? (
          <p className="text-sm text-ink-muted">
            Run the pipeline to score the script for hook strength, loops,
            pacing, and slop.
          </p>
        ) : !hasDetail && !verdict ? (
          <p className="text-sm text-ink-muted">
            The critic didn&apos;t return a structured score this run. Re-run
            the pipeline, or try a model that follows the JSON format more
            closely for the critic role.
          </p>
        ) : (
          <div className="space-y-6">
            {(total > 0 || max > 0) && (
              <OverallRing total={total} max={max} />
            )}
            {verdict && (
              <p className="rounded-xl bg-surface-muted px-3 py-2 text-sm leading-relaxed text-ink">
                {verdict}
              </p>
            )}
            {axes.length > 0 && (
              <div className="space-y-4">
                {axes.map((axis, i) => (
                  <AxisBar key={`${axis.name}-${i}`} axis={axis} />
                ))}
              </div>
            )}
            {flaggedLines.length > 0 && (
              <div className="space-y-2">
                <h4 className="flex items-center gap-1.5 text-sm font-semibold text-ink">
                  <AlertTriangle className="h-4 w-4 text-destructive" />
                  Flagged lines
                </h4>
                <ul className="space-y-1.5">
                  {flaggedLines.map((line, i) => (
                    <li
                      key={i}
                      className="rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-1.5 text-xs leading-relaxed text-ink"
                    >
                      {line}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function AxisBar({ axis }: { axis: ScorecardAxis }) {
  const ratio = ratioOf(axis.score, axis.max);
  const tone = toneFor(ratio);
  return (
    <div className="space-y-1.5">
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-sm font-medium text-ink">{axis.name}</span>
        <span className={cn("text-sm font-semibold", tone.text)}>
          {axis.score}
          <span className="text-ink-muted">/{axis.max}</span>
        </span>
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-surface-muted">
        <div
          className={cn("h-full rounded-full transition-all", tone.bar)}
          style={{ width: `${Math.round(ratio * 100)}%` }}
        />
      </div>
      {axis.notes && <p className="text-xs text-ink-muted">{axis.notes}</p>}
    </div>
  );
}

function OverallRing({ total, max }: { total: number; max: number }) {
  const ratio = ratioOf(total, max);
  const pct = Math.round(ratio * 100);
  const tone = toneFor(ratio);
  return (
    <div className="flex items-center gap-4">
      <div
        className="flex h-20 w-20 items-center justify-center rounded-full"
        style={{
          background: `conic-gradient(hsl(var(--clay)) ${pct * 3.6}deg, hsl(var(--surface-muted)) 0deg)`,
        }}
      >
        <div className="flex h-[3.5rem] w-[3.5rem] flex-col items-center justify-center rounded-full bg-surface">
          <span className="font-serif text-xl text-ink">{total}</span>
        </div>
      </div>
      <div>
        <p className="font-serif text-base text-ink">Overall</p>
        <p className={cn("text-sm font-medium", tone.text)}>
          {pct}% \u2014 out of {max}
        </p>
      </div>
    </div>
  );
}
