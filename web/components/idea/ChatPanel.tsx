"use client";

import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type KeyboardEvent,
} from "react";
import { Loader2, SendHorizontal, Sparkles } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";
import { api, streamSSE } from "@/lib/api";
import type { IdeaMessage } from "@/lib/types";

interface ChatPanelProps {
  projectId: number;
}

interface PendingMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
}

export function ChatPanel({ projectId }: ChatPanelProps) {
  const [messages, setMessages] = useState<IdeaMessage[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState<PendingMessage | null>(null);

  const scrollRef = useRef<HTMLDivElement | null>(null);

  const refresh = useCallback(async () => {
    const data = await api.get<IdeaMessage[]>(
      `/projects/${projectId}/idea/messages`,
    );
    setMessages(data ?? []);
  }, [projectId]);

  useEffect(() => {
    let active = true;
    (async () => {
      setLoading(true);
      try {
        const data = await api.get<IdeaMessage[]>(
          `/projects/${projectId}/idea/messages`,
        );
        if (active) setMessages(data ?? []);
      } catch (err) {
        if (active)
          setError(err instanceof Error ? err.message : "Failed to load chat.");
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [projectId]);

  useEffect(() => {
    scrollRef.current?.scrollTo({
      top: scrollRef.current.scrollHeight,
      behavior: "smooth",
    });
  }, [messages, draft, pending]);

  const send = useCallback(async () => {
    const content = input.trim();
    if (!content || streaming) return;
    setInput("");
    setError(null);
    setStreaming(true);
    setDraft("");
    setPending({ id: `local-${Date.now()}`, role: "user", content });

    let acc = "";
    try {
      await streamSSE(
        `/projects/${projectId}/idea/message`,
        { content },
        (chunk) => {
          acc += chunk;
          setDraft(acc);
        },
      );
      await refresh();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "The assistant stream failed.",
      );
    } finally {
      setStreaming(false);
      setDraft("");
      setPending(null);
    }
  }, [input, streaming, projectId, refresh]);

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void send();
    }
  };

  const isEmpty = !loading && messages.length === 0 && !pending;

  return (
    <div className="flex h-[calc(100vh-20rem)] min-h-[28rem] flex-col overflow-hidden rounded-2xl border border-border bg-surface shadow-soft">
      <div
        ref={scrollRef}
        className="flex-1 space-y-5 overflow-y-auto px-5 py-6"
      >
        {loading ? (
          <div className="space-y-4">
            <div className="h-16 w-3/4 animate-pulse rounded-2xl bg-surface-muted" />
            <div className="ml-auto h-16 w-2/3 animate-pulse rounded-2xl bg-surface-muted" />
          </div>
        ) : isEmpty ? (
          <div className="flex h-full flex-col items-center justify-center text-center">
            <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-clay-soft text-clay">
              <Sparkles className="h-6 w-6" />
            </div>
            <h3 className="font-serif text-xl text-ink">
              Let&apos;s shape the idea
            </h3>
            <p className="mt-2 max-w-sm text-sm text-ink-muted">
              Describe the video you want to make. We&apos;ll pressure-test the
              angle, the promise, and who it&apos;s for.
            </p>
          </div>
        ) : (
          <>
            {messages.map((message) => (
              <MessageBubble
                key={message.id}
                role={message.role}
                content={message.content}
              />
            ))}
            {pending && <MessageBubble role="user" content={pending.content} />}
            {streaming && (
              <MessageBubble role="assistant" content={draft} streaming />
            )}
          </>
        )}
      </div>

      {error && (
        <div className="border-t border-border bg-destructive/10 px-5 py-2 text-sm text-destructive">
          {error}
        </div>
      )}

      <div className="border-t border-border bg-cream p-3">
        <div className="flex items-end gap-2">
          <Textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={onKeyDown}
            rows={1}
            placeholder="Describe or refine your idea…"
            className="max-h-40 min-h-[44px] flex-1 resize-none"
          />
          <Button
            onClick={() => void send()}
            disabled={!input.trim() || streaming}
            size="icon"
            className="h-11 w-11"
          >
            {streaming ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <SendHorizontal className="h-4 w-4" />
            )}
          </Button>
        </div>
      </div>
    </div>
  );
}

function MessageBubble({
  role,
  content,
  streaming,
}: {
  role: "user" | "assistant";
  content: string;
  streaming?: boolean;
}) {
  const isUser = role === "user";
  return (
    <div className={cn("flex", isUser ? "justify-end" : "justify-start")}>
      <div
        className={cn(
          "max-w-[80%] whitespace-pre-wrap rounded-2xl px-4 py-3 text-sm leading-relaxed",
          isUser
            ? "bg-clay text-clay-foreground"
            : "border border-border bg-surface text-ink",
        )}
      >
        {content}
        {streaming && content && (
          <span className="ml-0.5 inline-block h-4 w-1.5 animate-pulse bg-clay align-middle" />
        )}
        {streaming && !content && (
          <span className="text-ink-muted">Thinking…</span>
        )}
      </div>
    </div>
  );
}
