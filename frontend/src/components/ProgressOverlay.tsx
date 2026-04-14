"use client";

import { useThermalStore } from "@/store/thermal-store";

export default function ProgressOverlay() {
  const status = useThermalStore((s) => s.status);
  const progress = useThermalStore((s) => s.progress);
  const message = useThermalStore((s) => s.message);
  const error = useThermalStore((s) => s.error);

  const isActive = [
    "uploading",
    "meshing",
    "setting_up",
    "solving",
    "post_processing",
  ].includes(status);

  if (!isActive && status !== "error") return null;

  return (
    <div className="absolute inset-0 flex items-center justify-center bg-bg-primary/60 backdrop-blur-sm z-10">
      <div className="glass p-6 max-w-sm w-full mx-4 text-center space-y-3">
        {status === "error" ? (
          <>
            <p className="text-red-400 font-medium">Simulation Error</p>
            <p className="text-sm text-text-secondary">{error}</p>
          </>
        ) : (
          <>
            <p className="text-text-primary font-medium">{message}</p>
            <div className="w-full bg-bg-secondary rounded-full h-2 overflow-hidden">
              <div
                className="h-full bg-accent-purple rounded-full transition-all duration-300"
                style={{ width: `${Math.round(progress * 100)}%` }}
              />
            </div>
            <p className="text-xs text-text-muted">
              {Math.round(progress * 100)}%
            </p>
          </>
        )}
      </div>
    </div>
  );
}
