"use client";

import { useThermalStore } from "@/store/thermal-store";

export default function MeshPanel() {
  const regions = useThermalStore((s) => s.config.regions);
  const visibility = useThermalStore((s) => s.regionVisibility);
  const setVisibility = useThermalStore((s) => s.setRegionVisibility);
  const opacity = useThermalStore((s) => s.regionOpacity);
  const setOpacity = useThermalStore((s) => s.setRegionOpacity);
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
        const op = opacity[r.id] ?? 1;
        const isGhost = op < 1;
        return (
          <div
            key={r.id}
            className="flex items-center gap-1.5 px-2 py-1 rounded-md
                       hover:bg-bg-secondary/50"
          >
            <input
              type="checkbox"
              checked={visible}
              onChange={(e) => setVisibility(r.id, e.target.checked)}
              className="accent-accent-purple h-4 w-4 cursor-pointer"
              title="Show/hide"
            />
            <button
              type="button"
              onClick={() => setOpacity(r.id, isGhost ? 1 : 0.15)}
              className={`px-1 text-[10px] font-mono rounded border leading-tight
                ${isGhost
                  ? "bg-accent-purple/20 border-accent-purple/70 text-accent-purple"
                  : "bg-bg-tertiary border-border-primary text-text-muted hover:text-text-primary"}`}
              title="Toggle see-through (ghost) mode"
            >
              ghost
            </button>
            <span className="text-xs text-text-primary font-mono flex-1 truncate"
                  title={r.id}>
              {r.id}
            </span>
            {stats && (
              <span className="text-[10px] text-text-muted tabular-nums">
                {stats.t_min.toFixed(1)}–{stats.t_max.toFixed(1)}°C
              </span>
            )}
          </div>
        );
      })}
    </div>
  );
}
