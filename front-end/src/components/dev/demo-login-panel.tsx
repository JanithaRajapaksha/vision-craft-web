"use client";

import { ShieldCheck, User } from "lucide-react";
import { IS_DEMO_MODE } from "@/lib/config";

interface DemoAccount {
  name: string;
  email: string;
  pass: string;
}

const DEMO_FOUNDER_ACCOUNTS: DemoAccount[] = [
  { name: "Janitha", email: "JanithaR", pass: "Janitha123" },
  { name: "Lalitha", email: "LalithaR", pass: "Lalitha123" },
  { name: "Thakshila", email: "ThakshilaK", pass: "Thakshila123" },
  { name: "Melanka", email: "MelankaW", pass: "Melanka123" },
];

const DEMO_CUSTOMER_ACCOUNT: DemoAccount = {
  name: "Demo Customer",
  email: "demo@visioncraft.lk",
  pass: "Password123!",
};

interface DemoLoginPanelProps {
  onSelectCredentials: (username: string, password: string) => void;
}

/**
 * Development/Demo-only quick login shortcuts.
 * Automatically hidden when DEMO_MODE is disabled (e.g., production).
 */
export function DemoLoginPanel({ onSelectCredentials }: DemoLoginPanelProps) {
  if (!IS_DEMO_MODE) {
    return null;
  }

  return (
    <div className="mt-6 pt-4 border-t border-slate-800/60">
      <div className="flex items-center justify-center gap-2 mb-2">
        <span className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider text-center">
          Quick Co-Founder Demo Access
        </span>
        <span className="px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wider rounded bg-amber-500/20 text-amber-300 border border-amber-500/30">
          Dev/Demo
        </span>
      </div>

      <div className="grid grid-cols-2 gap-2">
        {DEMO_FOUNDER_ACCOUNTS.map((f) => (
          <button
            key={f.email}
            type="button"
            onClick={() => onSelectCredentials(f.email, f.pass)}
            className="py-1 px-2.5 bg-slate-800/70 hover:bg-slate-700/80 border border-slate-700/60 rounded-md text-[11px] text-slate-300 hover:text-white transition text-left flex items-center space-x-1.5 cursor-pointer"
          >
            <ShieldCheck className="w-3 h-3 text-blue-400 shrink-0" />
            <span className="truncate">{f.name} (Founder)</span>
          </button>
        ))}
      </div>

      <button
        type="button"
        onClick={() =>
          onSelectCredentials(DEMO_CUSTOMER_ACCOUNT.email, DEMO_CUSTOMER_ACCOUNT.pass)
        }
        className="mt-2 w-full py-1.5 px-2.5 bg-emerald-950/50 hover:bg-emerald-900/60 border border-emerald-700/50 rounded-md text-[11px] text-emerald-300 hover:text-white transition flex items-center justify-center space-x-1.5 cursor-pointer"
      >
        <User className="w-3 h-3 text-emerald-400 shrink-0" />
        <span>
          {DEMO_CUSTOMER_ACCOUNT.name} ({DEMO_CUSTOMER_ACCOUNT.email})
        </span>
      </button>
    </div>
  );
}
