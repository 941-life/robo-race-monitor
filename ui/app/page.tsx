"use client";
import TopBar from "@/components/layout/TopBar";
import DesktopLayout from "@/components/layout/DesktopLayout";
import MobileLayout from "@/components/layout/MobileLayout";
import WSProvider from "@/components/WSProvider";
import { useEffect, useState } from "react";

export default function DashboardPage() {
  const [desktop,setDesktop] = useState<boolean | null>(null);
  useEffect(() => {
    const media=window.matchMedia("(min-width: 1024px)");
    const update=() => setDesktop(media.matches);
    update(); media.addEventListener("change",update);
    return () => media.removeEventListener("change",update);
  },[]);
  return (
    <WSProvider>
      <div className="h-screen flex flex-col overflow-hidden bg-[#1a2129]">
        <TopBar />
        {/* pt-14 clears the fixed TopBar (h-14) */}
        <main className="flex-1 min-h-0 overflow-hidden">
          {desktop !== null && (desktop ? <DesktopLayout/> : <MobileLayout/>)}
        </main>
      </div>
    </WSProvider>
  );
}
