"use client";

import { useThermalStore, type JobStatus } from "@/store/thermal-store";

const STEPS: { key: JobStatus; label: string }[] = [
  { key: "uploading",       label: "Upload" },
  { key: "meshing",         label: "Meshing" },
  { key: "setting_up",      label: "Case setup" },
  { key: "solving",         label: "Solve" },
  { key: "post_processing", label: "Postprocess" },
  { key: "done",            label: "Done" },
];

function statusIndex(status: JobStatus): number {
  const i = STEPS.findIndex((s) => s.key === status);
  return i < 0 ? -1 : i;
}

export default function StepsPanel() {
  const status = useThermalStore((s) => s.status);
  const progress = useThermalStore((s) => s.progress);
  const message = useThermalStore((s) => s.message);

  const activeIdx = statusIndex(status);

  return (
    <div className="space-y-1 px-1">
      {STEPS.map((step, idx) => {
        const state =
          status === "error"       ? (idx === activeIdx ? "error" : idx < activeIdx ? "done" : "pending")
          : idx <  activeIdx       ? "done"
          : idx === activeIdx      ? "active"
                                   : "pending";

        const dotClass =
          state === "active" ? "bg-accent-purple animate-pulse"
        : state === "done"   ? "bg-emerald-400"
        : state === "error"  ? "bg-accent-orange"
                             : "bg-border-primary";

        const labelClass =
          state === "active" ? "text-text-primary"
        : state === "done"   ? "text-text-secondary"
        : state === "error"  ? "text-accent-orange"
                             : "text-text-muted";

        return (
          <div key={step.key} className="flex items-center gap-2 px-2 py-1">
            <span className={`h-2 w-2 rounded-full ${dotClass}`} />
            <span className={`text-xs ${labelClass}`}>{step.label}</span>
            {state === "active" && (
              <span className="ml-auto text-[10px] text-text-muted tabular-nums">
                {Math.round(progress * 100)}%
              </span>
            )}
          </div>
        );
      })}
      {message && (
        <p className="text-[10px] text-text-muted italic px-3 pt-1">{message}</p>
      )}
    </div>
  );
}
