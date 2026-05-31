"use client";

import { useCallback, useEffect, useState } from "react";
import {
  CheckCircle2,
  Loader2,
  Save,
  Settings as SettingsIcon,
  XCircle,
  Zap,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import { api } from "@/lib/api";
import type { RoleTestResult, SettingsView } from "@/lib/types";

const ROLES = [
  "idea",
  "research",
  "architect",
  "writer",
  "critic",
  "linter",
  "vision",
] as const;
const PROVIDERS = ["local", "openrouter", "openai", "gemini"] as const;
const SUGGESTED_MODEL = "gemini-3.1-pro";

export default function SettingsPage() {
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savedAt, setSavedAt] = useState<string | null>(null);

  const [defaultProvider, setDefaultProvider] = useState("local");
  const [defaultModel, setDefaultModel] = useState("");
  const [roles, setRoles] = useState<Record<string, string>>({});
  const [providerBase, setProviderBase] = useState<Record<string, string>>({});
  const [providerKey, setProviderKey] = useState<Record<string, string>>({});
  const [providerHasKey, setProviderHasKey] = useState<
    Record<string, boolean>
  >({});
  const [tests, setTests] = useState<
    Record<string, RoleTestResult | "pending">
  >({});

  const hydrate = useCallback((data: SettingsView) => {
    setDefaultProvider(data.default_provider ?? "local");
    setDefaultModel(data.default_model ?? "");
    setRoles({ ...(data.roles ?? {}) });
    const base: Record<string, string> = {};
    const has: Record<string, boolean> = {};
    Object.entries(data.providers ?? {}).forEach(([name, p]) => {
      if (p.base_url) base[name] = p.base_url;
      has[name] = p.has_key;
    });
    setProviderBase(base);
    setProviderHasKey(has);
  }, []);

  useEffect(() => {
    let active = true;
    (async () => {
      setLoading(true);
      try {
        const data = await api.get<SettingsView>("/settings");
        if (active) hydrate(data);
      } catch (err) {
        if (active)
          setError(
            err instanceof Error ? err.message : "Failed to load settings.",
          );
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [hydrate]);

  const save = useCallback(async () => {
    setSaving(true);
    setError(null);
    try {
      const providers: Record<
        string,
        { base_url?: string; api_key?: string }
      > = {};
      PROVIDERS.forEach((name) => {
        const entry: { base_url?: string; api_key?: string } = {};
        if (providerBase[name] !== undefined) entry.base_url = providerBase[name];
        if (providerKey[name]) entry.api_key = providerKey[name];
        if (Object.keys(entry).length > 0) providers[name] = entry;
      });
      const payload = {
        default_provider: defaultProvider || null,
        default_model: defaultModel || null,
        roles,
        providers,
      };
      const data = await api.put<SettingsView>("/settings", payload);
      hydrate(data);
      setProviderKey({});
      setSavedAt(new Date().toLocaleTimeString());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save settings.");
    } finally {
      setSaving(false);
    }
  }, [defaultProvider, defaultModel, roles, providerBase, providerKey, hydrate]);

  const testRole = useCallback(async (role: string) => {
    setTests((t) => ({ ...t, [role]: "pending" }));
    try {
      const res = await api.post<RoleTestResult>("/settings/test", { role });
      setTests((t) => ({ ...t, [role]: res }));
    } catch (err) {
      setTests((t) => ({
        ...t,
        [role]: {
          ok: false,
          role,
          error: err instanceof Error ? err.message : "Test failed",
        },
      }));
    }
  }, []);

  return (
    <div className="space-y-8">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-clay-soft text-clay">
            <SettingsIcon className="h-5 w-5" />
          </span>
          <div>
            <h1 className="font-serif text-3xl tracking-tight text-ink">
              Settings
            </h1>
            <p className="text-sm text-ink-muted">
              Point any role at any OpenAI-compatible model. Defaults stay
              local and vendor-neutral.
            </p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          {savedAt && (
            <span className="text-xs text-ink-muted">Saved {savedAt}</span>
          )}
          <Button onClick={() => void save()} disabled={saving || loading}>
            {saving ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Save className="h-4 w-4" />
            )}
            Save
          </Button>
        </div>
      </header>

      {error && (
        <div className="rounded-xl border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive">
          {error}
        </div>
      )}

      {loading ? (
        <div className="h-64 w-full animate-pulse rounded-2xl bg-surface-muted" />
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle className="text-lg">Defaults</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <label className="block space-y-1.5">
                <span className="text-sm font-medium text-ink">
                  Default provider
                </span>
                <Input
                  value={defaultProvider}
                  onChange={(e) => setDefaultProvider(e.target.value)}
                  placeholder="local"
                />
              </label>
              <label className="block space-y-1.5">
                <span className="text-sm font-medium text-ink">
                  Default model
                </span>
                <Input
                  value={defaultModel}
                  onChange={(e) => setDefaultModel(e.target.value)}
                  placeholder={SUGGESTED_MODEL}
                />
              </label>
              <p className="text-xs text-ink-muted">
                For testing, set every role to {SUGGESTED_MODEL}. Leave a role
                blank to use this default.
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-lg">Providers</CardTitle>
            </CardHeader>
            <CardContent className="space-y-5">
              {PROVIDERS.map((name) => (
                <div key={name} className="space-y-2">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-semibold capitalize text-ink">
                      {name}
                    </span>
                    <Badge variant={providerHasKey[name] ? "success" : "neutral"}>
                      {providerHasKey[name] ? "key set" : "no key"}
                    </Badge>
                  </div>
                  <Input
                    value={providerBase[name] ?? ""}
                    onChange={(e) =>
                      setProviderBase((b) => ({ ...b, [name]: e.target.value }))
                    }
                    placeholder="Base URL (OpenAI-compatible)"
                  />
                  <Input
                    type="password"
                    value={providerKey[name] ?? ""}
                    onChange={(e) =>
                      setProviderKey((k) => ({ ...k, [name]: e.target.value }))
                    }
                    placeholder={
                      providerHasKey[name]
                        ? "Leave blank to keep current key"
                        : "API key (optional for local)"
                    }
                  />
                </div>
              ))}
            </CardContent>
          </Card>

          <Card className="lg:col-span-2">
            <CardHeader>
              <CardTitle className="text-lg">Models per role</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              {ROLES.map((role) => {
                const result = tests[role];
                return (
                  <div
                    key={role}
                    className="flex flex-wrap items-center gap-3"
                  >
                    <span className="w-24 shrink-0 text-sm font-medium capitalize text-ink">
                      {role}
                    </span>
                    <Input
                      className="min-w-[220px] flex-1"
                      value={roles[role] ?? ""}
                      onChange={(e) =>
                        setRoles((r) => ({ ...r, [role]: e.target.value }))
                      }
                      placeholder={`provider:model (default ${defaultProvider}:${defaultModel || SUGGESTED_MODEL})`}
                    />
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => void testRole(role)}
                      disabled={result === "pending"}
                    >
                      {result === "pending" ? (
                        <Loader2 className="h-4 w-4 animate-spin" />
                      ) : (
                        <Zap className="h-4 w-4" />
                      )}
                      Test
                    </Button>
                    {result && result !== "pending" && (
                      <span
                        className={cn(
                          "inline-flex items-center gap-1 text-xs",
                          result.ok ? "text-emerald-600" : "text-destructive",
                        )}
                      >
                        {result.ok ? (
                          <CheckCircle2 className="h-4 w-4" />
                        ) : (
                          <XCircle className="h-4 w-4" />
                        )}
                        {result.ok
                          ? `${result.provider}:${result.model} \u00b7 ${result.latency_ms}ms`
                          : result.error}
                      </span>
                    )}
                  </div>
                );
              })}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
