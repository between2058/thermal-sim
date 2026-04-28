"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useThermalStore } from "@/store/thermal-store";
import {
  uploadMesh, uploadByPath, listInputs, startSimulation, pollStatus,
  getResultUrl, getScreenshotUrl, type ServerInput,
} from "@/lib/api";
import RegionTable from "./RegionTable";

function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  if (n < 1024 * 1024 * 1024) return `${(n / 1024 / 1024).toFixed(1)} MB`;
  return `${(n / 1024 / 1024 / 1024).toFixed(2)} GB`;
}

export default function ConfigPanel() {
  const fileRef = useRef<HTMLInputElement>(null);
  const {
    fileName, jobId, regionSource, config, status,
    setUploadResult, setAmbient, setStatus, setError, setResult,
  } = useThermalStore();

  const isRunning = [
    "meshing", "setting_up", "solving", "post_processing",
  ].includes(status);

  const validationError = useMemo(() => {
    if (!jobId) return "Upload a mesh first";
    const heatSources = config.regions.filter((r) => r.is_heat_source);
    if (heatSources.length !== 1)
      return `Select exactly one heat-source region (got ${heatSources.length})`;
    if (heatSources[0].power_watts <= 0)
      return "Heat-source power must be > 0 W";
    if (config.h_convection <= 0) return "h must be > 0";
    return null;
  }, [jobId, config]);

  const handleUpload = useCallback(
    async (file: File) => {
      try {
        setStatus("uploading", 0, "Uploading mesh...");
        const res = await uploadMesh(file);
        setUploadResult(
          res.job_id, res.preview_url, file.name, res.regions, res.region_source,
        );
      } catch (e) {
        setError(e instanceof Error ? e.message : "Upload failed");
      }
    },
    [setUploadResult, setStatus, setError],
  );

  const [serverFiles, setServerFiles] = useState<ServerInput[] | null>(null);
  const [serverFilesError, setServerFilesError] = useState<string | null>(null);

  const refreshServerFiles = useCallback(async () => {
    try {
      const data = await listInputs();
      setServerFiles(data.inputs);
      setServerFilesError(null);
    } catch (e) {
      setServerFilesError(e instanceof Error ? e.message : "Failed to list");
      setServerFiles([]);
    }
  }, []);

  useEffect(() => { refreshServerFiles(); }, [refreshServerFiles]);

  const handleServerPick = useCallback(
    async (path: string) => {
      if (!path) return;
      try {
        setStatus("uploading", 0, `Loading ${path}...`);
        const res = await uploadByPath(path);
        setUploadResult(
          res.job_id, res.preview_url, path, res.regions, res.region_source,
        );
      } catch (e) {
        setError(e instanceof Error ? e.message : "Load failed");
      }
    },
    [setUploadResult, setStatus, setError],
  );

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    const file = e.dataTransfer.files[0];
    if (file) handleUpload(file);
  }, [handleUpload]);

  const handleRun = useCallback(async () => {
    if (!jobId || validationError) return;
    try {
      setStatus("meshing", 0.05, "Starting simulation...");
      await startSimulation(config);

      pollStatus(jobId, (data) => {
        setStatus(data.status as any, data.progress, data.message);
        if (data.status === "done" && data.result_meta) {
          setResult(getResultUrl(jobId), getScreenshotUrl(jobId), data.result_meta);
        }
        if (data.status === "error") {
          setError(data.error || "Simulation failed");
        }
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to start simulation");
    }
  }, [jobId, config, validationError, setStatus, setError, setResult]);

  return (
    <div className="space-y-4">
      <Section title="UPLOAD">
        <div className="space-y-2">
          <div className="flex items-center gap-2">
            <select
              className="flex-1 bg-bg-secondary border border-border-primary
                         rounded-lg px-2 py-1.5 text-xs text-text-primary outline-none
                         focus:border-accent-purple"
              value=""
              onChange={(e) => handleServerPick(e.target.value)}
            >
              <option value="">
                {serverFiles === null
                  ? "Loading server files..."
                  : serverFiles.length === 0
                    ? "No files in input/ — drop one in or upload below"
                    : "Select from server input/..."}
              </option>
              {serverFiles?.map((f) => (
                <option key={f.path} value={f.path}>
                  {f.path} ({formatBytes(f.size_bytes)})
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={refreshServerFiles}
              className="text-xs text-text-muted hover:text-text-primary px-2 py-1
                         border border-border-primary rounded-lg"
              title="Re-scan input/"
            >
              ↻
            </button>
          </div>
          {serverFilesError && (
            <p className="text-[10px] text-accent-orange">{serverFilesError}</p>
          )}
          <div
            className="border-2 border-dashed border-accent-purple/40 rounded-lg p-4
                       text-center cursor-pointer hover:border-accent-purple/70
                       transition-colors"
            onClick={() => fileRef.current?.click()}
            onDragOver={(e) => e.preventDefault()}
            onDrop={handleDrop}
          >
            <input ref={fileRef} type="file"
                   accept=".usd,.usda,.usdc,.glb,.gltf,.stl"
                   className="hidden"
                   onChange={(e) => {
                     const f = e.target.files?.[0];
                     if (f) handleUpload(f);
                   }} />
            {fileName ? (
              <>
                <p className="text-text-primary text-sm truncate">{fileName}</p>
                {regionSource && (
                  <p className="text-text-muted text-xs mt-1">
                    regions via <span className="text-accent-purple">
                      {regionSource}
                    </span>
                  </p>
                )}
              </>
            ) : (
              <p className="text-text-muted text-sm">
                Drop USD/GLB/STL here or click to browse (≤200 MB)
              </p>
            )}
          </div>
        </div>
      </Section>

      <Section title="REGIONS">
        <RegionTable />
      </Section>

      <Section title="AMBIENT">
        <div className="space-y-3">
          <label className="block text-xs text-text-secondary">
            h (W/m²K)
            <input type="number" value={config.h_convection}
                   onChange={(e) => setAmbient({ h_convection: Number(e.target.value) })}
                   className="mt-1 w-full bg-bg-secondary border border-border-primary
                              rounded-lg px-3 py-1.5 text-sm text-text-primary outline-none
                              focus:border-accent-purple" />
          </label>
          <label className="block text-xs text-text-secondary">
            T ambient (°C)
            <input type="number" value={config.t_ambient}
                   onChange={(e) => setAmbient({ t_ambient: Number(e.target.value) })}
                   className="mt-1 w-full bg-bg-secondary border border-border-primary
                              rounded-lg px-3 py-1.5 text-sm text-text-primary outline-none
                              focus:border-accent-purple" />
          </label>
        </div>
      </Section>

      <button
        onClick={handleRun}
        disabled={!!validationError || isRunning}
        title={validationError ?? ""}
        className="w-full py-2 rounded-lg font-medium text-sm transition-colors
                   bg-accent-purple text-white hover:bg-accent-purple/80
                   disabled:bg-bg-tertiary disabled:text-text-muted
                   disabled:cursor-not-allowed"
      >
        {isRunning ? "Simulating..." : "Run Simulation"}
      </button>
      {validationError && !isRunning && (
        <p className="text-xs text-accent-orange">{validationError}</p>
      )}
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <details open className="group">
      <summary className="flex items-center gap-2 cursor-pointer text-xs
                          font-semibold text-text-secondary uppercase tracking-wider
                          select-none">
        <span className="transition-transform group-open:rotate-90">▶</span>
        {title}
      </summary>
      <div className="mt-2">{children}</div>
    </details>
  );
}
