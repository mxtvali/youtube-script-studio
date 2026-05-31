"use client";

import { useCallback, useEffect, useState } from "react";
import { Loader2, Radio, Sparkles, Target } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError, api } from "@/lib/api";
import type {
  CompetitorChannelResult,
  CompetitorTitlesResponse,
  CompetitorVideo,
  NicheAnalyzeResult,
  NicheProfile,
} from "@/lib/types";

interface NicheViewProps {
  projectId: number;
  onAnalyzed?: () => void;
}

export function NicheView({ projectId, onAnalyzed }: NicheViewProps) {
  const [profile, setProfile] = useState<NicheProfile | null>(null);
  const [videos, setVideos] = useState<CompetitorVideo[]>([]);
  const [urls, setUrls] = useState("");
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [handles, setHandles] = useState("");
  const [limit, setLimit] = useState(15);
  const [fetchingTitles, setFetchingTitles] = useState(false);
  const [titleError, setTitleError] = useState<string | null>(null);
  const [channels, setChannels] = useState<CompetitorChannelResult[]>([]);

  useEffect(() => {
    let active = true;
    (async () => {
      setLoading(true);
      try {
        const data = await api.get<NicheAnalyzeResult | null>(
          `/projects/${projectId}/niche`,
        );
        if (active && data) {
          setProfile(data.niche_profile ?? null);
          setVideos(data.videos ?? []);
        }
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
      const data = await api.post<NicheAnalyzeResult>(
        `/projects/${projectId}/niche/analyze`,
        { urls: list },
      );
      setProfile(data.niche_profile ?? null);
      setVideos(data.videos ?? []);
      setUrls("");
      onAnalyzed?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Niche analysis failed.");
    } finally {
      setRunning(false);
    }
  }, [urls, projectId, running, onAnalyzed]);

  const fetchTitles = useCallback(async () => {
    const list = handles
      .split(/[\s,]+/)
      .map((h) => h.trim())
      .filter(Boolean);
    if (list.length === 0 || fetchingTitles) return;
    setFetchingTitles(true);
    setTitleError(null);
    try {
      const res = await api.post<CompetitorTitlesResponse>(
        `/projects/${projectId}/competitors/titles`,
        { handles: list, limit, save_to_dna: true },
      );
      setChannels(res?.channels ?? []);
      onAnalyzed?.();
    } catch (err) {
      setTitleError(
        err instanceof Error ? err.message : "Failed to fetch titles.",
      );
    } finally {
      setFetchingTitles(false);
    }
  }, [handles, limit, projectId, fetchingTitles, onAnalyzed]);

  return (
    <div className="grid gap-6 lg:grid-cols-[360px_1fr]">
      <div className="space-y-6">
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
              placeholder="Paste YouTube URLs, one per line..."
              className="resize-none"
            />
            <p className="text-xs text-ink-muted">
              Two-pass multimodal analysis maps each video, deep-dives its
              hottest moments, then distills one Competitor DNA that feeds the
              rest of the pipeline.
            </p>
            <Button
              onClick={() => void run()}
              disabled={!urls.trim() || running}
              className="w-full"
            >
              {running ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Analyzing...
                </>
              ) : (
                <>
                  <Sparkles className="h-4 w-4" />
                  Analyze competitors
                </>
              )}
            </Button>
            {error && <p className="text-sm text-destructive">{error}</p>}
          </CardContent>
        </Card>

        <Card className="h-fit">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-lg">
              <Radio className="h-5 w-5 text-clay" />
              Competitor titles
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <Textarea
              value={handles}
              onChange={(e) => setHandles(e.target.value)}
              rows={3}
              placeholder="@handle or channel URLs, one per line..."
              className="resize-none"
            />
            <label className="flex items-center justify-between gap-3 text-sm text-ink-muted">
              <span>Titles per channel</span>
              <Input
                type="number"
                min={1}
                max={60}
                value={limit}
                onChange={(e) =>
                  setLimit(
                    Math.max(1, Math.min(60, Number(e.target.value) || 15)),
                  )
                }
                className="w-20"
              />
            </label>
            <p className="text-xs text-ink-muted">
              Pulls recent titles via yt-dlp and merges them into the project
              DNA. Requires yt-dlp in the backend env.
            </p>
            <Button
              variant="secondary"
              onClick={() => void fetchTitles()}
              disabled={!handles.trim() || fetchingTitles}
              className="w-full"
            >
              {fetchingTitles ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Fetching...
                </>
              ) : (
                <>
                  <Radio className="h-4 w-4" />
                  Parse titles
                </>
              )}
            </Button>
            {titleError && (
              <p className="text-sm text-destructive">{titleError}</p>
            )}
            {channels.map((channel) => (
              <div
                key={channel.handle}
                className="space-y-1.5 rounded-xl border border-border bg-cream px-3 py-2"
              >
                <p className="text-sm font-medium text-ink">{channel.handle}</p>
                {channel.error ? (
                  <p className="text-xs text-destructive">{channel.error}</p>
                ) : channel.titles.length === 0 ? (
                  <p className="text-xs text-ink-muted">No titles found.</p>
                ) : (
                  <ul className="space-y-1">
                    {channel.titles.map((title, i) => (
                      <li key={i} className="text-xs leading-relaxed text-ink">
                        {title.url ? (
                          <a
                            href={title.url}
                            target="_blank"
                            rel="noreferrer"
                            className="hover:text-clay hover:underline"
                          >
                            {title.title}
                          </a>
                        ) : (
                          title.title
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            ))}
          </CardContent>
        </Card>
      </div>

      <div className="space-y-6">
        {loading ? (
          <div className="h-64 w-full animate-pulse rounded-2xl bg-surface-muted" />
        ) : !profile && videos.length === 0 ? (
          <EmptyNiche />
        ) : (
          <>
            <CompetitorDna profile={profile} />
            <AnalyzedVideos videos={videos} />
          </>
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
      <h3 className="font-serif text-xl text-ink">No competitor DNA yet</h3>
      <p className="mt-2 max-w-sm text-sm text-ink-muted">
        Add competitor videos to extract the hooks, pacing, beats, and the gaps
        you can exploit. This becomes the starting intel for research and the
        script.
      </p>
    </div>
  );
}

function CompetitorDna({ profile }: { profile: NicheProfile | null }) {
  const sections: { title: string; items: string[]; ordered?: boolean }[] = [
    { title: "Hooks that work", items: profile?.hooks_that_work ?? [] },
    { title: "Pacing", items: profile?.pacing ?? [] },
    { title: "Recurring beats", items: profile?.recurring_beats ?? [], ordered: true },
    { title: "Visual patterns", items: profile?.visual_patterns ?? [] },
    { title: "Audience promises", items: profile?.audience_promises ?? [] },
    { title: "Gaps to exploit", items: profile?.gaps_to_exploit ?? [] },
  ];
  const hasAny = sections.some((s) => s.items.length > 0);
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-lg">
          <Target className="h-5 w-5 text-clay" />
          Competitor DNA
        </CardTitle>
        <p className="text-sm text-ink-muted">
          The synthesized signal across every analyzed video. This is the
          starting intel that grounds research and the script.
        </p>
      </CardHeader>
      <CardContent>
        {!hasAny ? (
          <p className="text-sm text-ink-muted">
            Analysis ran, but no clear patterns came back. Try videos with
            stronger hooks, or add a few more for a richer signal.
          </p>
        ) : (
          <div className="space-y-6">
            {sections.map((section) => (
              <ListSection
                key={section.title}
                title={section.title}
                items={section.items}
                ordered={section.ordered}
              />
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function AnalyzedVideos({ videos }: { videos: CompetitorVideo[] }) {
  if (videos.length === 0) return null;
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-lg">
          Analyzed videos
          <Badge variant="neutral">{videos.length}</Badge>
        </CardTitle>
      </CardHeader>
      <CardContent>
        <ul className="space-y-2">
          {videos.map((video) => (
            <li
              key={video.id}
              className="rounded-xl border border-border bg-cream px-3 py-2"
            >
              <a
                href={video.url}
                target="_blank"
                rel="noreferrer"
                className="truncate text-sm text-clay hover:underline"
              >
                {video.title || video.url}
              </a>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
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
              {ordered ? i + 1 : "\u2022"}
            </span>
            <span className="leading-relaxed">{item}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
