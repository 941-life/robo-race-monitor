"use client";
import { create } from "zustand";
import { config } from "@/lib/config";

function urls(base: string) {
  const wsBase = base.replace(/^http/, "ws");
  return { wsUrl: base ? `${wsBase}/ws` : "", camUrl: base ? `${wsBase}/ws/camera` : "" };
}

export const useSettingsStore = create<{
  gatewayUrl: string; gatewayToken: string; wsUrl: string; camUrl: string;
  hydrate: () => void;
  configure: (base: string, token: string) => void;
}>((set) => ({
  gatewayUrl: "", gatewayToken: "", wsUrl: "", camUrl: "",
  hydrate: () => {
    const base = localStorage.getItem("monitor.gateway") ?? config.apiUrl;
    set({ gatewayUrl: base, gatewayToken: sessionStorage.getItem("monitor.token") ?? "", ...urls(base) });
  },
  configure: (base, token) => {
    const u = new URL(base.trim());
    if (!["http:", "https:"].includes(u.protocol) || u.username || u.password || u.search || u.hash || u.pathname !== "/")
      throw new Error("Enter a gateway origin, such as https://car.tailnet.ts.net");
    if (window.location.protocol === "https:" && u.protocol !== "https:")
      throw new Error("This HTTPS dashboard requires an HTTPS gateway.");
    if (!/^[A-Za-z0-9_-]{24,}$/.test(token.trim()))
      throw new Error("Enter the gateway token generated on the vehicle.");
    localStorage.setItem("monitor.gateway", u.origin);
    sessionStorage.setItem("monitor.token", token.trim());
    set({ gatewayUrl: u.origin, gatewayToken: token.trim(), ...urls(u.origin) });
  },
}));
