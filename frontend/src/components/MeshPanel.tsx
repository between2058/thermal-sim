"use client";

import { useThermalStore } from "@/store/thermal-store";

const GROUP_COLORS: Record<string, string> = {
  bottom: "#ef4444",
  top: "#3b82f6",
  sides: "#22c55e",
};

export default function MeshPanel() {
  const visibleGroups = useThermalStore((s) => s.visibleGroups);
  const resultMeta = useThermalStore((s) => s.resultMeta);
  const toggleGroup = useThermalStore((s) => s.toggleGroup);

  const groups = resultMeta?.groups ?? {};

  if (Object.keys(groups).length === 0) return null;

  return (
    <details open className="group">
      <summary className="flex items-center gap-2 cursor-pointer text-xs font-semibold text-text-secondary uppercase tracking-wider select-none">
        <span className="transition-transform group-open:rotate-90">▶</span>
        MESH
      </summary>
      <div className="mt-2 space-y-1.5">
        {Object.entries(groups).map(([name, faceCount]) => (
          <label
            key={name}
            className="flex items-center gap-2 text-sm text-text-primary cursor-pointer"
          >
            <span
              className="w-3 h-3 rounded-sm inline-block"
              style={{
                backgroundColor: GROUP_COLORS[name] ?? "#94a3b8",
                opacity: visibleGroups[name] ? 1 : 0.3,
              }}
            />
            <input
              type="checkbox"
              checked={visibleGroups[name] ?? true}
              onChange={() => toggleGroup(name)}
              className="sr-only"
            />
            <span className={visibleGroups[name] ? "" : "text-text-muted"}>
              {name}
            </span>
          </label>
        ))}
      </div>
    </details>
  );
}
