"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Lightbulb,
  Search,
  Settings,
  Target,
  PenLine,
  FolderOpen,
  Sparkles,
  type LucideIcon,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { ScrollArea } from "@/components/ui/scroll-area";

interface NavItem {
  label: string;
  href: string;
  icon: LucideIcon;
  /** Optional step number shown for pipeline stages. */
  step?: number;
}

const PROJECT_NAV: NavItem[] = [
  { label: "Projects", href: "/", icon: FolderOpen },
  { label: "Settings", href: "/settings", icon: Settings },
];

const PIPELINE_NAV: NavItem[] = [
  { label: "Idea", href: "/idea", icon: Lightbulb, step: 1 },
  { label: "Competitors", href: "/niche", icon: Target, step: 2 },
  { label: "Research", href: "/research", icon: Search, step: 3 },
  { label: "Script", href: "/script", icon: PenLine, step: 4 },
];

function NavLink({ item }: { item: NavItem }) {
  const pathname = usePathname();
  const active =
    item.href === "/"
      ? pathname === "/"
      : pathname === item.href || pathname.startsWith(`${item.href}/`);
  const Icon = item.icon;

  return (
    <Link
      href={item.href}
      className={cn(
        "group flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors",
        active
          ? "bg-clay-soft text-clay shadow-soft"
          : "text-ink-muted hover:bg-surface-muted hover:text-ink",
      )}
    >
      {item.step ? (
        <span
          className={cn(
            "flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-semibold transition-colors",
            active
              ? "bg-clay text-clay-foreground"
              : "bg-surface-muted text-ink-muted group-hover:bg-cream",
          )}
        >
          {item.step}
        </span>
      ) : (
        <Icon className="h-[18px] w-[18px] shrink-0" aria-hidden />
      )}
      <span className="truncate">{item.label}</span>
    </Link>
  );
}

/**
 * Left navigation rail. Lists the Projects + Settings entries plus the four
 * pipeline steps (Idea -> Competitors -> Research -> Script).
 */
export function Sidebar() {
  return (
    <aside className="flex h-full w-64 shrink-0 flex-col border-r border-border bg-cream/80 backdrop-blur">
      <div className="flex items-center gap-2.5 px-5 py-6">
        <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-clay text-clay-foreground shadow-soft">
          <Sparkles className="h-5 w-5" aria-hidden />
        </span>
        <div className="leading-tight">
          <p className="font-serif text-base font-semibold text-ink">
            Script Studio
          </p>
          <p className="text-xs text-ink-muted">every line has weight</p>
        </div>
      </div>

      <ScrollArea className="flex-1 px-3">
        <nav className="space-y-1 pb-2">
          {PROJECT_NAV.map((item) => (
            <NavLink key={item.href} item={item} />
          ))}
        </nav>

        <p className="px-3 pb-1 pt-5 text-xs font-semibold uppercase tracking-wider text-ink-muted/70">
          Pipeline
        </p>
        <nav className="space-y-1">
          {PIPELINE_NAV.map((item) => (
            <NavLink key={item.href} item={item} />
          ))}
        </nav>
      </ScrollArea>

      <div className="px-5 py-4">
        <p className="text-xs leading-relaxed text-ink-muted">
          Local-first studio for crafting YouTube scripts worth watching.
        </p>
      </div>
    </aside>
  );
}
