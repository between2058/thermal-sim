"use client";

import dynamic from "next/dynamic";
import { Camera } from "lucide-react";
import ConfigPanel from "@/components/ConfigPanel";
import MeshPanel from "@/components/MeshPanel";
import StepsPanel from "@/components/StepsPanel";
import ProgressOverlay from "@/components/ProgressOverlay";
import ColorScaleBar from "@/components/ColorScaleBar";
import { useThermalStore } from "@/store/thermal-store";

const ThermalViewport = dynamic(
  () => import("@/components/ThermalViewport"),
  { ssr: false }
);

export default function Home() {
  const jobId = useThermalStore((s) => s.jobId);

  const handleScreenshot = () => {
    const canvas = document.querySelector(
      "#thermal-canvas canvas"
    ) as HTMLCanvasElement | null;
    if (!canvas) return;

    const link = document.createElement("a");
    link.download = "thermal_heatmap.png";
    link.href = canvas.toDataURL("image/png");
    link.click();
  };

  return (
    <div className="h-screen w-screen flex flex-col overflow-hidden">
      <header className="flex items-center justify-between px-4 py-2 border-b border-border-primary">
        <h1 className="text-sm font-semibold text-text-primary tracking-wide">
          Phidias Thermal Simulation
        </h1>
        <button
          onClick={handleScreenshot}
          className="p-1.5 rounded-lg hover:bg-bg-secondary transition-colors text-text-secondary hover:text-text-primary"
          title="Take screenshot"
        >
          <Camera size={18} />
        </button>
      </header>

      <div className="flex flex-1 overflow-hidden">
        <div className="flex-1 relative" id="thermal-canvas">
          <ThermalViewport />
          <ProgressOverlay />
        </div>

        <aside className="w-72 border-l border-border-primary p-4 overflow-y-auto no-scrollbar space-y-4">
          <ConfigPanel />
          <MeshPanel />
          <StepsPanel />
        </aside>
      </div>

      <footer className="border-t border-border-primary">
        <ColorScaleBar />
      </footer>
    </div>
  );
}
