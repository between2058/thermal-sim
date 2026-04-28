import type { SimConfig, RegionSource, ResultMeta } from "@/store/thermal-store";

export interface UploadedRegion {
  id: string;
  prim_count: number;
  volume: number;
  bbox: [number[], number[]] | null;
}

export interface UploadResponse {
  job_id: string;
  preview_url: string;
  regions: UploadedRegion[];
  region_source: RegionSource;
}

export async function uploadMesh(
  file: File,
  regionsJson?: File | null,
): Promise<UploadResponse> {
  const formData = new FormData();
  formData.append("file", file);
  if (regionsJson) formData.append("regions_json", regionsJson);

  const res = await fetch("/api/upload", { method: "POST", body: formData });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || "Upload failed");
  }
  return res.json();
}

export interface ServerInput {
  path: string;
  size_bytes: number;
}

export interface ListInputsResponse {
  inputs: ServerInput[];
  input_dir: string;
}

export async function listInputs(): Promise<ListInputsResponse> {
  const res = await fetch("/api/inputs");
  if (!res.ok) throw new Error("Failed to list inputs");
  return res.json();
}

export async function uploadByPath(
  path: string,
  regionsJsonPath?: string | null,
): Promise<UploadResponse> {
  const res = await fetch("/api/upload-path", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ path, regions_json_path: regionsJsonPath ?? null }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || "Upload-by-path failed");
  }
  return res.json();
}

export async function startSimulation(config: SimConfig): Promise<{ job_id: string }> {
  const res = await fetch("/api/simulate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(config),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || "Simulation start failed");
  }
  return res.json();
}

export interface StatusData {
  status: string;
  progress: number;
  message: string;
  error: string | null;
  result_meta?: ResultMeta;
}

export function pollStatus(
  jobId: string,
  onUpdate: (data: StatusData) => void,
  intervalMs: number = 2000,
): { stop: () => void } {
  let running = true;
  const poll = async () => {
    while (running) {
      try {
        const res = await fetch(`/api/poll/${jobId}`);
        if (res.ok) {
          const data: StatusData = await res.json();
          onUpdate(data);
          if (data.status === "done" || data.status === "error") {
            running = false;
            break;
          }
        }
      } catch {}
      await new Promise((r) => setTimeout(r, intervalMs));
    }
  };
  poll();
  return { stop: () => { running = false; } };
}

export function getResultUrl(jobId: string): string {
  return `/api/result/${jobId}`;
}

export function getScreenshotUrl(jobId: string): string {
  return `/api/result/${jobId}/screenshot`;
}
