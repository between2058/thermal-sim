"use client";

import { useCallback, useRef } from "react";
import { useThermalStore } from "@/store/thermal-store";
import {
  uploadMesh,
  startSimulation,
  pollStatus,
  getResultUrl,
  getScreenshotUrl,
} from "@/lib/api";

export default function ConfigPanel() {
  const fileRef = useRef<HTMLInputElement>(null);
  const {
    fileName,
    config,
    status,
    jobId,
    setUploadResult,
    setConfig,
    setStatus,
    setError,
    setResult,
  } = useThermalStore();

  const isRunning = ["meshing", "setting_up", "solving", "post_processing"].includes(status);

  const handleUpload = useCallback(
    async (file: File) => {
      try {
        setStatus("uploading", 0, "Uploading mesh...");
        const res = await uploadMesh(file);
        setUploadResult(res.job_id, res.preview_url, file.name);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Upload failed");
      }
    },
    [setUploadResult, setStatus, setError]
  );

  const handleDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      const file = e.dataTransfer.files[0];
      if (file) handleUpload(file);
    },
    [handleUpload]
  );

  const handleRunSim = useCallback(async () => {
    if (!jobId) return;
    try {
      setStatus("meshing", 0.05, "Starting simulation...");
      await startSimulation(config);

      pollStatus(jobId, (data) => {
        setStatus(
          data.status as any,
          data.progress,
          data.message
        );

        if (data.status === "done" && data.result_meta) {
          setResult(
            getResultUrl(jobId),
            getScreenshotUrl(jobId),
            data.result_meta
          );
        }

        if (data.status === "error") {
          setError(data.error || "Simulation failed");
        }
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to start simulation");
    }
  }, [jobId, config, setStatus, setError, setResult]);

  return (
    <div className="space-y-4">
      <Section title="UPLOAD">
        <div
          className="border-2 border-dashed border-accent-purple/40 rounded-lg p-4 text-center
                     cursor-pointer hover:border-accent-purple/70 transition-colors"
          onClick={() => fileRef.current?.click()}
          onDragOver={(e) => e.preventDefault()}
          onDrop={handleDrop}
        >
          <input
            ref={fileRef}
            type="file"
            accept=".usd,.usda,.usdc,.glb,.gltf,.stl"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) handleUpload(file);
            }}
          />
          {fileName ? (
            <p className="text-text-primary text-sm truncate">{fileName}</p>
          ) : (
            <p className="text-text-muted text-sm">
              Drop USD/GLB/STL here or click to browse
            </p>
          )}
        </div>
      </Section>

      <Section title="CONFIG">
        <div className="space-y-3">
          <label className="block text-xs text-text-secondary">
            Material
            <select
              value={config.material}
              onChange={(e) => setConfig({ material: e.target.value })}
              className="mt-1 w-full bg-bg-secondary border border-border-primary rounded-lg
                         px-3 py-1.5 text-sm text-text-primary outline-none
                         focus:border-accent-purple"
            >
              <option value="aluminum">Aluminum (k=237)</option>
              <option value="copper">Copper (k=401)</option>
              <option value="steel">Steel (k=50)</option>
            </select>
          </label>

          <label className="block text-xs text-text-secondary">
            Power (W): {config.power_watts}
            <input
              type="range"
              min={50}
              max={240}
              step={10}
              value={config.power_watts}
              onChange={(e) =>
                setConfig({ power_watts: Number(e.target.value) })
              }
              className="mt-1 w-full accent-accent-purple"
            />
          </label>

          <label className="block text-xs text-text-secondary">
            h (W/m²K)
            <input
              type="number"
              value={config.h_convection}
              onChange={(e) =>
                setConfig({ h_convection: Number(e.target.value) })
              }
              className="mt-1 w-full bg-bg-secondary border border-border-primary rounded-lg
                         px-3 py-1.5 text-sm text-text-primary outline-none
                         focus:border-accent-purple"
            />
          </label>

          <label className="block text-xs text-text-secondary">
            T ambient (°C)
            <input
              type="number"
              value={config.t_ambient}
              onChange={(e) =>
                setConfig({ t_ambient: Number(e.target.value) })
              }
              className="mt-1 w-full bg-bg-secondary border border-border-primary rounded-lg
                         px-3 py-1.5 text-sm text-text-primary outline-none
                         focus:border-accent-purple"
            />
          </label>

          <button
            onClick={handleRunSim}
            disabled={!jobId || isRunning}
            className="w-full py-2 rounded-lg font-medium text-sm transition-colors
                       bg-accent-purple text-white hover:bg-accent-purple/80
                       disabled:bg-bg-tertiary disabled:text-text-muted disabled:cursor-not-allowed"
          >
            {isRunning ? "Simulating..." : "Run Simulation"}
          </button>
        </div>
      </Section>
    </div>
  );
}

function Section({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <details open className="group">
      <summary className="flex items-center gap-2 cursor-pointer text-xs font-semibold text-text-secondary uppercase tracking-wider select-none">
        <span className="transition-transform group-open:rotate-90">▶</span>
        {title}
      </summary>
      <div className="mt-2">{children}</div>
    </details>
  );
}
