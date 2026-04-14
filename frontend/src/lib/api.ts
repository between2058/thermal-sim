export async function uploadMesh(
  file: File
): Promise<{ job_id: string; preview_url: string }> {
  const formData = new FormData();
  formData.append("file", file);

  const res = await fetch("/api/upload", {
    method: "POST",
    body: formData,
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || "Upload failed");
  }

  return res.json();
}

export async function startSimulation(config: {
  material: string;
  power_watts: number;
  h_convection: number;
  t_ambient: number;
}): Promise<{ job_id: string }> {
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
  result_meta?: {
    t_min: number;
    t_max: number;
    vertex_count: number;
    face_count: number;
    groups: Record<string, number>;
  };
}

export function pollStatus(
  jobId: string,
  onUpdate: (data: StatusData) => void,
  intervalMs: number = 2000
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
      } catch {
        // ignore transient errors
      }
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
