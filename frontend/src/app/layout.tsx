import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "DeployLens — Deployment Failure Intelligence",
  description:
    "Investigate GitHub Actions workflow and deployment failures with deterministic classification, error fingerprinting, and evidence-grounded AI diagnostics.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
