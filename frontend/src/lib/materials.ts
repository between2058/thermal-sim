import type { MaterialKey } from "@/store/thermal-store";

export interface MaterialOption {
  key: MaterialKey;
  label: string;
  k: number;
}

export const MATERIAL_OPTIONS: MaterialOption[] = [
  { key: "aluminum", label: "Aluminum",     k: 237 },
  { key: "copper",   label: "Copper",       k: 401 },
  { key: "steel",    label: "Steel",        k: 50  },
  { key: "fr4",      label: "FR4 (PCB)",    k: 0.3 },
  { key: "silicon",  label: "Silicon (die)", k: 148 },
  { key: "abs",      label: "ABS",          k: 0.17 },
];
