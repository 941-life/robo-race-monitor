"use client";
import TopBar from "@/components/layout/TopBar";
import DesktopLayout from "@/components/layout/DesktopLayout";
import MobileLayout from "@/components/layout/MobileLayout";
import WSProvider from "@/components/WSProvider";
import { useIsDesktop } from "@/lib/useIsDesktop";

export default function DashboardPage() {
  const isDesktop = useIsDesktop();

  return (
    <WSProvider>
      <div className="h-screen flex flex-col overflow-hidden bg-[#1a2129]">
        <TopBar />
        {/* pt-14 clears the fixed TopBar (h-14) */}
        <main className="flex-1 min-h-0 overflow-hidden">
          {/* Mount one layout only: a CSS-hidden one would still open its own camera WebSocket. */}
          {isDesktop === true && <DesktopLayout />}
          {isDesktop === false && <MobileLayout />}
        </main>
      </div>
    </WSProvider>
  );
}
