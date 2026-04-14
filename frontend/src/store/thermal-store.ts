import { create } from "zustand";

export interface SimConfig {
  material: string;
  power_watts: number;
  h_convection: number;
  t_ambient: number;
}

export interface ResultMeta {
  t_min: number;
  t_max: number;
  vertex_count: number;
  face_count: number;
  groups: Record<string, number>;
}

export type JobStatus =
  | "idle"
  | "uploading"
  | "meshing"
  | "setting_up"
  | "solving"
  | "post_processing"
  | "done"
  | "error";

interface ThermalState {
  jobId: string | null;
  previewUrl: string | null;
  fileName: string | null;

  config: SimConfig;

  status: JobStatus;
  progress: number;
  message: string;
  error: string | null;

  resultUrl: string | null;
  screenshotUrl: string | null;
  resultMeta: ResultMeta | null;

  visibleGroups: Record<string, boolean>;

  currentStep: number;
  totalSteps: number;

  setUploadResult: (jobId: string, previewUrl: string, fileName: string) => void;
  setConfig: (config: Partial<SimConfig>) => void;
  setStatus: (status: JobStatus, progress: number, message: string) => void;
  setError: (error: string) => void;
  setResult: (resultUrl: string, screenshotUrl: string, meta: ResultMeta) => void;
  toggleGroup: (group: string) => void;
  setStep: (step: number) => void;
  reset: () => void;
}

const DEFAULT_CONFIG: SimConfig = {
  material: "aluminum",
  power_watts: 140,
  h_convection: 10,
  t_ambient: 25,
};

export const useThermalStore = create<ThermalState>((set) => ({
  jobId: null,
  previewUrl: null,
  fileName: null,

  config: { ...DEFAULT_CONFIG },

  status: "idle",
  progress: 0,
  message: "",
  error: null,

  resultUrl: null,
  screenshotUrl: null,
  resultMeta: null,

  visibleGroups: { bottom: true, top: true, sides: true },

  currentStep: 1,
  totalSteps: 1,

  setUploadResult: (jobId, previewUrl, fileName) =>
    set({ jobId, previewUrl, fileName, status: "idle", error: null }),

  setConfig: (partial) =>
    set((state) => ({ config: { ...state.config, ...partial } })),

  setStatus: (status, progress, message) =>
    set({ status, progress, message }),

  setError: (error) =>
    set({ status: "error", error }),

  setResult: (resultUrl, screenshotUrl, meta) =>
    set({
      resultUrl,
      screenshotUrl,
      resultMeta: meta,
      visibleGroups: Object.fromEntries(
        Object.keys(meta.groups).map((k) => [k, true])
      ),
    }),

  toggleGroup: (group) =>
    set((state) => ({
      visibleGroups: {
        ...state.visibleGroups,
        [group]: !state.visibleGroups[group],
      },
    })),

  setStep: (step) => set({ currentStep: step }),

  reset: () =>
    set({
      jobId: null,
      previewUrl: null,
      fileName: null,
      config: { ...DEFAULT_CONFIG },
      status: "idle",
      progress: 0,
      message: "",
      error: null,
      resultUrl: null,
      screenshotUrl: null,
      resultMeta: null,
      visibleGroups: { bottom: true, top: true, sides: true },
      currentStep: 1,
      totalSteps: 1,
    }),
}));
