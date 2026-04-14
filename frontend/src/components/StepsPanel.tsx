"use client";

import { useThermalStore } from "@/store/thermal-store";

export default function StepsPanel() {
  const currentStep = useThermalStore((s) => s.currentStep);
  const totalSteps = useThermalStore((s) => s.totalSteps);
  const resultMeta = useThermalStore((s) => s.resultMeta);

  if (!resultMeta) return null;

  return (
    <details open className="group">
      <summary className="flex items-center gap-2 cursor-pointer text-xs font-semibold text-text-secondary uppercase tracking-wider select-none">
        <span className="transition-transform group-open:rotate-90">▶</span>
        STEPS
      </summary>
      <div className="mt-2 flex items-center gap-2">
        <button
          disabled
          className="px-2 py-0.5 text-xs text-text-muted bg-bg-secondary rounded"
        >
          ←
        </button>
        <button
          disabled
          className="px-2 py-0.5 text-xs text-text-muted bg-bg-secondary rounded"
        >
          →
        </button>
        <input
          type="range"
          min={1}
          max={totalSteps}
          value={currentStep}
          disabled
          className="flex-1 accent-accent-purple"
        />
        <span className="text-xs text-text-secondary w-8 text-right">
          {currentStep}
        </span>
      </div>
    </details>
  );
}
