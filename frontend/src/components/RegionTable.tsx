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
    <div className="space-y-1.5 max-h-[45vh] overflow-y-auto pr-1">
      {regions.map((r) => (
        <div key={r.id}
             className="bg-bg-secondary/50 border border-border-primary/40
                        rounded-md px-2 py-1.5 space-y-1">
          <div className="flex items-baseline gap-2">
            <span className="text-xs text-text-primary font-mono break-all flex-1"
                  title={r.id}>
              {r.id}
            </span>
            <span className="text-[10px] text-text-muted tabular-nums shrink-0">
              {r.prim_count} prim{r.prim_count === 1 ? "" : "s"}
            </span>
          </div>
          <div className="grid grid-cols-[1fr_auto_70px] gap-2 items-center">
            <select
              value={r.material}
              onChange={(e) =>
                updateRegion(r.id, { material: e.target.value as MaterialKey })
              }
              className="bg-bg-tertiary border border-border-primary rounded px-1 py-0.5
                         text-text-primary text-xs outline-none
                         focus:border-accent-purple min-w-0"
            >
              {MATERIAL_OPTIONS.map((m) => (
                <option key={m.key} value={m.key}>
                  {m.label} (k={m.k})
                </option>
              ))}
            </select>
            <label className="flex items-center gap-1 text-[10px] text-text-muted
                              cursor-pointer select-none">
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
                className="accent-accent-orange h-3.5 w-3.5"
              />
              heat
            </label>
            <input
              type="number"
              min={0}
              step={10}
              disabled={!r.is_heat_source}
              value={r.is_heat_source ? r.power_watts : 0}
              onChange={(e) =>
                updateRegion(r.id, { power_watts: Number(e.target.value) })
              }
              placeholder="W"
              className="bg-bg-tertiary border border-border-primary rounded px-1 py-0.5
                         text-text-primary text-xs outline-none text-right tabular-nums
                         focus:border-accent-purple disabled:opacity-40"
            />
          </div>
        </div>
      ))}
    </div>
  );
}
