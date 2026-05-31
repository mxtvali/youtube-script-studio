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

export function Scorecard({ scorecard, className }: ScorecardProps) {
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
        ) : (
          <div className="space-y-6">
            <OverallRing total={scorecard.total} max={scorecard.max} />
            {scorecard.verdict && (
              <p className="rounded-xl bg-surface-muted px-3 py-2 text-sm leading-relaxed text-ink">
                {scorecard.verdict}
              </p>
            )}
            <div className="space-y-4">
              {scorecard.axes.map((axis) => (
                <AxisBar key={axis.name} axis={axis} />
              ))}
            </div>
            {scorecard.flagged_lines && scorecard.flagged_lines.length > 0 && (
              <div className="space-y-2">
                <h4 className="flex items-center gap-1.5 text-sm font-semibold text-ink">
                  <AlertTriangle className="h-4 w-4 text-destructive" />
                  Flagged lines
                </h4>
                <ul className="space-y-1.5">
                  {scorecard.flagged_lines.map((line, i) => (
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
          {pct}% — out of {max}
        </p>
      </div>
    </div>
  );
}
