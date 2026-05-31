"use client";

import { useCallback, useEffect, useState } from "react";
import { Clock, Loader2, Sparkles, Target } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError, api } from "@/lib/api";
import type { CompetitorVideo, NicheMoment, NicheProfile } from "@/lib/types";

interface NicheViewProps {
  projectId: number;
}

export function NicheView({ projectId }: NicheViewProps) {
  const [videos, setVideos] = useState<CompetitorVideo[]>([]);
  const [urls, setUrls] = useState("");
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    (async () => {
      setLoading(true);
      try {
        const data = await api.get<CompetitorVideo[]>(
          `/projects/${projectId}/niche`,
        );
        if (active) setVideos(data ?? []);
      } catch (err) {
        if (!(err instanceof ApiError) || err.status !== 404) {
          if (active)
            setError(
              err instanceof Error ? err.message : "Failed to load analysis.",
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
    const list = urls
      .split(/\s+/)
      .map((u) => u.trim())
      .filter(Boolean);
    if (list.length === 0 || running) return;
    setRunning(true);
    setError(null);
    try {
      const data = await api.post<CompetitorVideo[]>(
        `/projects/${projectId}/niche/analyze`,
        { urls: list },
      );
      setVideos(data ?? []);
      setUrls("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Niche analysis failed.");
    } finally {
      setRunning(false);
    }
  }, [urls, projectId, running]);

  return (
    <div className="grid gap-6 lg:grid-cols-[360px_1fr]">
      <Card className="h-fit">
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-lg">
            <Target className="h-5 w-5 text-clay" />
            Competitor videos
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <Textarea
            value={urls}
            onChange={(e) => setUrls(e.target.value)}
            rows={5}
            placeholder="Paste YouTube URLs, one per line…"
            className="resize-none"
          />
          <p className="text-xs text-ink-muted">
            Two-pass multimodal analysis maps the whole video, then deep-dives
            the hottest moments.
          </p>
          <Button
            onClick={() => void run()}
            disabled={!urls.trim() || running}
            className="w-full"
          >
            {running ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Analyzing…
              </>
            ) : (
              <>
                <Sparkles className="h-4 w-4" />
                Analyze niche
              </>
            )}
          </Button>
          {error && <p className="text-sm text-destructive">{error}</p>}
        </CardContent>
      </Card>

      <div className="space-y-6">
        {loading ? (
          <div className="h-64 w-full animate-pulse rounded-2xl bg-surface-muted" />
        ) : videos.length === 0 ? (
          <EmptyNiche />
        ) : (
          videos.map((video) => <VideoProfile key={video.id} video={video} />)
        )}
      </div>
    </div>
  );
}

function EmptyNiche() {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-border bg-cream px-6 py-20 text-center">
      <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-clay-soft text-clay">
        <Target className="h-6 w-6" />
      </div>
      <h3 className="font-serif text-xl text-ink">No analysis yet</h3>
      <p className="mt-2 max-w-sm text-sm text-ink-muted">
        Add competitor videos to learn what hooks, pacing, and beats make the
        niche work.
      </p>
    </div>
  );
}

function VideoProfile({ video }: { video: CompetitorVideo }) {
  const profile = video.niche_profile;
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-lg">
          {video.title || "Untitled video"}
        </CardTitle>
        <a
          href={video.url}
          target="_blank"
          rel="noreferrer"
          className="truncate text-sm text-clay hover:underline"
        >
          {video.url}
        </a>
      </CardHeader>
      <CardContent>
        {!profile ? (
          <p className="text-sm text-ink-muted">Analysis pending.</p>
        ) : (
          <ProfileBody profile={profile} />
        )}
      </CardContent>
    </Card>
  );
}

function ProfileBody({ profile }: { profile: NicheProfile }) {
  const moments = profile.hot_moments ?? [];
  return (
    <div className="space-y-6">
      {profile.summary && (
        <p className="leading-relaxed text-ink">{profile.summary}</p>
      )}
      <ListSection title="Hooks" items={profile.hooks} />
      <ListSection title="Pacing" items={profile.pacing_notes} />
      <ListSection title="Structure" items={profile.structure} ordered />
      {moments.length > 0 && (
        <div className="space-y-2">
          <h4 className="text-sm font-semibold uppercase tracking-wide text-ink-muted">
            Hot moments
          </h4>
          <ul className="space-y-2">
            {moments.map((moment, i) => (
              <MomentRow key={i} moment={moment} />
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function ListSection({
  title,
  items,
  ordered,
}: {
  title: string;
  items?: string[];
  ordered?: boolean;
}) {
  if (!items || items.length === 0) return null;
  return (
    <div className="space-y-2">
      <h4 className="text-sm font-semibold uppercase tracking-wide text-ink-muted">
        {title}
      </h4>
      <ul className="space-y-2">
        {items.map((item, i) => (
          <li key={i} className="flex gap-3 text-ink">
            <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-clay-soft text-xs font-semibold text-clay">
              {ordered ? i + 1 : "•"}
            </span>
            <span className="leading-relaxed">{item}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function MomentRow({ moment }: { moment: NicheMoment }) {
  return (
    <li className="flex gap-3 rounded-xl border border-border bg-cream px-3 py-2">
      <Badge variant="amber" className="h-fit gap-1 font-mono">
        <Clock className="h-3 w-3" />
        {moment.timestamp}
      </Badge>
      <div className="space-y-0.5">
        <p className="text-sm font-medium text-ink">{moment.label}</p>
        {moment.why_it_works && (
          <p className="text-sm text-ink-muted">{moment.why_it_works}</p>
        )}
      </div>
    </li>
  );
}
