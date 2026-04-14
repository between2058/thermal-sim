"use client";

import { useThermalStore } from "@/store/thermal-store";

export default function MeshPanel() {
  const regions = useThermalStore((s) => s.config.regions);
  const visibility = useThermalStore((s) => s.regionVisibility);
  const setVisibility = useThermalStore((s) => s.setRegionVisibility);
  const resultMeta = useThermalStore((s) => s.resultMeta);

  if (regions.length === 0) {
    return (
      <p className="text-text-muted text-xs italic px-3 py-2">
        No regions — upload a mesh.
      </p>
    );
  }

  return (
    <div className="space-y-1 px-1">
      {regions.map((r) => {
        const stats = resultMeta?.per_region[r.id];
        const visible = visibility[r.id] ?? true;
        return (
          <label
            key={r.id}
            className="flex items-center gap-2 px-2 py-1 rounded-md
                       hover:bg-bg-secondary/50 cursor-pointer"
          >
            <input
              type="checkbox"
              checked={visible}
              onChange={(e) => setVisibility(r.id, e.target.checked)}
              className="accent-accent-purple h-4 w-4"
            />
            <span className="text-xs text-text-primary font-mono flex-1 truncate"
                  title={r.id}>
              {r.id}
            </span>
            {stats && (
              <span className="text-[10px] text-text-muted tabular-nums">
                {stats.t_min.toFixed(1)}–{stats.t_max.toFixed(1)}°C
              </span>
            )}
          </label>
        );
      })}
    </div>
  );
}
