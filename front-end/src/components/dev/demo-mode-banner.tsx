"use client";

import { FlaskConical } from "lucide-react";
import { appConfig, IS_DEMO_MODE } from "@/lib/config";

/**
 * Subtle indicator rendered only when Demo Mode is active.
 */
export function DemoModeBanner({ label }: { label?: string }) {
  if (!IS_DEMO_MODE) {
    return null;
  }

  return (
    <div className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-md bg-amber-500/15 border border-amber-500/30 text-amber-700 dark:text-amber-300 text-[10px] font-bold uppercase tracking-wider">
      <FlaskConical className="w-3 h-3 shrink-0" />
      <span>{label || `${appConfig.environment} • Demo Mode`}</span>
    </div>
  );
}
