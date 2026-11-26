import type { Metadata } from "next";
import "./globals.css";
import Sidebar from "@/components/Sidebar";

export const metadata: Metadata = {
  title: "ClipGenius AI — Viral Video Clipping Studio",
  description:
    "AI-powered viral highlight detection, interactive dual-region crop editor, dynamic tracking, and vertical 9:16 rendering.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-bg text-zinc-100 flex antialiased">
        <Sidebar />
        <main className="flex-1 min-w-0 overflow-x-hidden">{children}</main>
      </body>
    </html>
  );
}
