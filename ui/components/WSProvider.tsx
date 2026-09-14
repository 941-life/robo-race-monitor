"use client";
import { useEffect } from "react";
import { initWS } from "@/lib/ws/client";
import { useSettingsStore } from "@/lib/store/settings";

export default function WSProvider({ children }: { children: React.ReactNode }) {
  useEffect(() => {
    useSettingsStore.getState().hydrate();
    return initWS();
  }, []);
  return <>{children}</>;
}
