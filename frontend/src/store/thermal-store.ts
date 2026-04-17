import { create } from "zustand";

export type MaterialKey =
  | "aluminum" | "copper" | "steel" | "fr4" | "silicon" | "abs";

export interface RegionConfig {
  id: string;
  prim_count: number;
  volume: number;
  material: MaterialKey;
  is_heat_source: boolean;
  power_watts: number;
}

export interface SimConfig {
  regions: RegionConfig[];
  h_convection: number;
  t_ambient: number;
}

export type RegionSource =
  | "usd_material" | "json_mapping" | "fallback_single";

export interface RegionBounds {
  t_min: number;
  t_max: number;
  vertex_count: number;
  face_count: number;
}

export interface ResultMeta {
  global_t_min: number;
  global_t_max: number;
  per_region: Record<string, RegionBounds>;
  total_vertex_count: number;
  total_face_count: number;
}

export type JobStatus =
  | "idle" | "uploading" | "meshing" | "setting_up"
  | "solving" | "post_processing" | "done" | "error";

interface UploadedRegion {
  id: string;
  prim_count: number;
  volume: number;
  bbox: [number[], number[]] | null;
}

interface ThermalState {
  // Upload
  fileName: string | null;
  jobId: string | null;
  previewUrl: string | null;
  regionSource: RegionSource | null;
  regionVisibility: Record<string, boolean>;
  regionOpacity: Record<string, number>;

  // Config
  config: SimConfig;

  // Status
  status: JobStatus;
  progress: number;
  message: string;
  error: string | null;

  // Result
  resultUrl: string | null;
  screenshotUrl: string | null;
  resultMeta: ResultMeta | null;

  // Actions
  setUploadResult: (
    jobId: string,
    previewUrl: string,
    fileName: string,
    regions: UploadedRegion[],
    regionSource: RegionSource,
  ) => void;
  updateRegion: (id: string, patch: Partial<RegionConfig>) => void;
  setAmbient: (patch: Partial<Pick<SimConfig, "h_convection" | "t_ambient">>) => void;
  setStatus: (status: JobStatus, progress?: number, message?: string) => void;
  setError: (err: string) => void;
  setResult: (url: string, screenshot: string, meta: ResultMeta) => void;
  setRegionVisibility: (id: string, visible: boolean) => void;
  setRegionOpacity: (id: string, opacity: number) => void;
  reset: () => void;
}

const GUESS_MATERIAL: Array<[RegExp, MaterialKey]> = [
  [/chip|die|silicon/i, "silicon"],
  [/pcb|board|fr4/i, "fr4"],
  [/case|shell|enclosure|aluminum|\balu\b/i, "aluminum"],
  [/heatsink|copper|sink/i, "copper"],
  [/plastic|abs|cover/i, "abs"],
];

function guessMaterial(id: string): MaterialKey {
  for (const [re, key] of GUESS_MATERIAL) if (re.test(id)) return key;
  return "aluminum";
}

function initialRegionConfig(r: UploadedRegion): RegionConfig {
  const material = guessMaterial(r.id);
  const isChip = /chip|die/i.test(r.id);
  return {
    id: r.id,
    prim_count: r.prim_count,
    volume: r.volume,
    material,
    is_heat_source: isChip,
    power_watts: isChip ? 140 : 0,
  };
}

export const useThermalStore = create<ThermalState>((set) => ({
  fileName: null,
  jobId: null,
  previewUrl: null,
  regionSource: null,
  regionVisibility: {},
  regionOpacity: {},

  config: { regions: [], h_convection: 10, t_ambient: 25 },

  status: "idle",
  progress: 0,
  message: "",
  error: null,

  resultUrl: null,
  screenshotUrl: null,
  resultMeta: null,

  setUploadResult: (jobId, previewUrl, fileName, regions, regionSource) =>
    set((s) => ({
      jobId,
      previewUrl,
      fileName,
      regionSource,
      regionVisibility: Object.fromEntries(regions.map((r) => [r.id, true])),
      regionOpacity: Object.fromEntries(regions.map((r) => [r.id, 1])),
      config: {
        ...s.config,
        regions: regions.map(initialRegionConfig),
      },
      status: "idle",
      progress: 0,
      message: `Detected ${regions.length} region(s) via ${regionSource}`,
      error: null,
      resultUrl: null,
      screenshotUrl: null,
      resultMeta: null,
    })),

  updateRegion: (id, patch) =>
    set((s) => ({
      config: {
        ...s.config,
        regions: s.config.regions.map((r) =>
          r.id === id ? { ...r, ...patch } : r,
        ),
      },
    })),

  setAmbient: (patch) =>
    set((s) => ({ config: { ...s.config, ...patch } })),

  setStatus: (status, progress, message) =>
    set({ status, ...(progress !== undefined ? { progress } : {}),
          ...(message !== undefined ? { message } : {}), error: null }),

  setError: (err) => set({ status: "error", error: err, message: err }),

  setResult: (resultUrl, screenshotUrl, resultMeta) =>
    set({ resultUrl, screenshotUrl, resultMeta,
          status: "done", progress: 1, message: "Done" }),

  setRegionVisibility: (id, visible) =>
    set((s) => ({ regionVisibility: { ...s.regionVisibility, [id]: visible } })),

  setRegionOpacity: (id, opacity) =>
    set((s) => ({ regionOpacity: { ...s.regionOpacity, [id]: opacity } })),

  reset: () => set({
    fileName: null, jobId: null, previewUrl: null, regionSource: null,
    regionVisibility: {},
    regionOpacity: {},
    config: { regions: [], h_convection: 10, t_ambient: 25 },
    status: "idle", progress: 0, message: "", error: null,
    resultUrl: null, screenshotUrl: null, resultMeta: null,
  }),
}));
