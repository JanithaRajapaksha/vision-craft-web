"use client";

import { Sparkles } from "lucide-react";
import { IS_DEMO_MODE } from "@/lib/config";

interface SampleBoardButtonProps {
  disabled?: boolean;
  onClick: () => void;
}

/**
 * Development/Demo-only shortcut to load a 50x50mm benchmark PCB board.
 * Automatically hidden when DEMO_MODE is disabled (e.g., production).
 */
export function SampleBoardButton({ disabled, onClick }: SampleBoardButtonProps) {
  if (!IS_DEMO_MODE) {
    return null;
  }

  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      title="Development/Demo sample board (cannot enter production print queue)"
      className="flex items-center space-x-1 px-2.5 py-1 bg-emerald-50 hover:bg-emerald-100 text-emerald-700 border border-emerald-200 rounded-lg text-[11px] font-bold transition-all cursor-pointer disabled:opacity-50"
    >
      <Sparkles className="w-3 h-3 text-emerald-600" />
      <span>Try Sample Board</span>
    </button>
  );
}
