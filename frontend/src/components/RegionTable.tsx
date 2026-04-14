"use client";

import { useThermalStore, type MaterialKey } from "@/store/thermal-store";
import { MATERIAL_OPTIONS } from "@/lib/materials";

export default function RegionTable() {
  const regions = useThermalStore((s) => s.config.regions);
  const updateRegion = useThermalStore((s) => s.updateRegion);

  if (regions.length === 0) {
    return (
      <p className="text-text-muted text-sm italic">
        Upload a mesh to see regions.
      </p>
    );
  }

  return (
    <div className="space-y-1">
      <div className="grid grid-cols-[1fr_50px_1fr_40px_70px] gap-2
                      text-[10px] uppercase tracking-wider text-text-muted
                      px-1">
        <span>name</span>
        <span className="text-right">prims</span>
        <span>material</span>
        <span className="text-center">heat</span>
        <span className="text-right">W</span>
      </div>
      {regions.map((r) => (
        <div key={r.id}
             className="grid grid-cols-[1fr_50px_1fr_40px_70px] gap-2 items-center
                        text-xs bg-bg-secondary/50 border border-border-primary/40
                        rounded-md px-2 py-1">
          <span className="text-text-primary font-mono truncate" title={r.id}>
            {r.id}
          </span>
          <span className="text-right text-text-secondary tabular-nums">
            {r.prim_count}
          </span>
          <select
            value={r.material}
            onChange={(e) =>
              updateRegion(r.id, { material: e.target.value as MaterialKey })
            }
            className="bg-bg-tertiary border border-border-primary rounded px-1 py-0.5
                       text-text-primary text-xs outline-none
                       focus:border-accent-purple"
          >
            {MATERIAL_OPTIONS.map((m) => (
              <option key={m.key} value={m.key}>
                {m.label} (k={m.k})
              </option>
            ))}
          </select>
          <input
            type="checkbox"
            checked={r.is_heat_source}
            onChange={(e) =>
              updateRegion(r.id, {
                is_heat_source: e.target.checked,
                power_watts: e.target.checked && r.power_watts === 0
                  ? 140 : r.power_watts,
              })
            }
            className="mx-auto accent-accent-orange h-4 w-4"
          />
          <input
            type="number"
            min={0}
            step={10}
            disabled={!r.is_heat_source}
            value={r.is_heat_source ? r.power_watts : 0}
            onChange={(e) =>
              updateRegion(r.id, { power_watts: Number(e.target.value) })
            }
            className="bg-bg-tertiary border border-border-primary rounded px-1 py-0.5
                       text-text-primary text-xs outline-none text-right tabular-nums
                       focus:border-accent-purple disabled:opacity-40"
          />
        </div>
      ))}
    </div>
  );
}
