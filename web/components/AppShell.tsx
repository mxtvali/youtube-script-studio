import * as React from "react";
import { Sidebar } from "@/components/Sidebar";

/**
 * Top-level application chrome: a fixed warm sidebar on the left and a scrollable
 * content column on the right. Desktop-app feel for a single power user.
 */
export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex h-screen w-full overflow-hidden bg-background text-ink">
      <Sidebar />
      <main className="relative flex-1 overflow-y-auto">
        <div className="mx-auto w-full max-w-5xl animate-fade-in px-8 py-10">
          {children}
        </div>
      </main>
    </div>
  );
}
