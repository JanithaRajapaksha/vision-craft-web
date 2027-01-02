"use client";

import { Sparkles } from "lucide-react";
import { IS_DEMO_MODE } from "@/lib/config";

interface SampleCubeButtonProps {
  disabled?: boolean;
  onClick: () => void;
}

/**
 * Development/Demo-only shortcut to load and slice a 20mm sample calibration cube.
 * Automatically hidden when DEMO_MODE is disabled (e.g., production).
 */
export function SampleCubeButton({ disabled, onClick }: SampleCubeButtonProps) {
  if (!IS_DEMO_MODE) {
    return null;
  }

  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      title="Development/Demo sample model (cannot enter production print queue)"
      className="flex items-center space-x-1.5 px-3 py-1.5 text-xs font-semibold text-blue-700 bg-blue-50 hover:bg-blue-100 border border-blue-200 rounded-lg shadow-sm transition-all cursor-pointer shrink-0 disabled:opacity-50"
    >
      <Sparkles className="w-3.5 h-3.5 text-blue-600" />
      <span>Try Sample Model</span>
    </button>
  );
}
