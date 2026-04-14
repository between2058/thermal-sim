import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Phidias Thermal Simulation",
  description: "DGX Spark thermal simulation POC",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className="antialiased">{children}</body>
    </html>
  );
}
