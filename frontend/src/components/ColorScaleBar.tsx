"use client";

import { useThermalStore } from "@/store/thermal-store";

export default function ColorScaleBar() {
  const resultMeta = useThermalStore((s) => s.resultMeta);

  if (!resultMeta) return null;

  return (
    <div className="flex items-center gap-3 px-4 py-2 glass">
      <select
        className="bg-bg-secondary border border-border-primary rounded px-2 py-1
                   text-xs text-text-primary outline-none"
        defaultValue="temperature"
      >
        <option value="temperature">Temperature</option>
      </select>

      <select
        className="bg-bg-secondary border border-border-primary rounded px-2 py-1
                   text-xs text-text-primary outline-none"
        defaultValue="celsius"
      >
        <option value="celsius">°C</option>
      </select>

      <span className="text-xs text-text-secondary">
        {resultMeta.global_t_min.toFixed(1)}
      </span>

      <div
        className="flex-1 h-4 rounded"
        style={{
          background:
            "linear-gradient(to right, #0000ff, #00ffff, #00ff00, #ffff00, #ff0000)",
        }}
      />

      <span className="text-xs text-text-secondary">
        {resultMeta.global_t_max.toFixed(1)}
      </span>
    </div>
  );
}
