"use client";
import { useEffect, useState } from "react";
import { Settings, X } from "lucide-react";
import { useTopicsStore, useTopicStr, useTopic } from "@/lib/store/topics";
import { useSettingsStore } from "@/lib/store/settings";
import { useSessionStore } from "@/lib/store/session";
import { sessionStatus } from "@/lib/api";

export default function TopBar() {
  const status = useTopicsStore((s) => s.status);
  const health = useTopicsStore((s) => s.health);
  const stale = useTopicsStore((s) => s.now-s.lastBatchAt > 3000);
  const region = useTopicStr("/state");
  const command = useTopicStr("/moving_obs");
  const odom = useTopic("/odometry/filtered");
  const path = useTopic("/selected_path");
  const settings = useSettingsStore();
  const [open, setOpen] = useState(false);
  const [base, setBase] = useState("");
  const [token, setToken] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    const poll = () => sessionStatus().then((s) => { if (active) useSessionStore.getState().setStatus(s); }).catch(() => {});
    poll(); const timer = setInterval(poll, 5000);
    return () => { active = false; clearInterval(timer); };
  }, [settings.gatewayUrl, settings.gatewayToken]);
  const connected = status === "connected" && !stale;
  const dataReady = health.ros_ready && odom !== undefined && path !== undefined && command !== undefined;
  const label = !settings.gatewayToken ? "SETUP REQUIRED" : status === "connected" && stale ? "DATA STALE" : !connected ? status.toUpperCase() : !health.ros_ready ? "ROS NOT READY" : dataReady ? "LIVE" : "WAITING FOR DATA";
  function showSettings() {
    setBase(settings.gatewayUrl); setToken(settings.gatewayToken); setError(""); setOpen(true);
  }
  return <header className="shrink-0 border-b border-white/10 bg-[#1a2129]">
    <div className="flex flex-wrap items-center gap-3 px-3 py-2">
      <strong className="text-sm">GADIS Monitor</strong>
      <span className={`text-xs ${connected && dataReady ? "text-green-400" : "text-amber-400"}`}>{label}</span>
      <span className="text-xs break-all">Region: {region ?? "--"}</span>
      <span className="text-xs break-all">Command: {command ?? "--"}</span>
      <button className="ml-auto h-8 w-8 shrink-0 flex items-center justify-center border border-white/20" title="Gateway connection" aria-label="Gateway connection" onClick={showSettings}><Settings size={16}/></button>
    </div>
    {connected && health.ros_error && <p role="alert" className="px-3 pb-2 text-xs text-red-400 break-all">{health.ros_error}</p>}
    {connected && health.recording_error && <p role="alert" className="px-3 pb-2 text-xs text-red-400 break-all">Recording: {health.recording_error}</p>}
    {open && <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4" onKeyDown={(e) => { if(e.key === "Escape") setOpen(false); }}>
      <form role="dialog" aria-modal="true" aria-labelledby="gateway-title" className="w-full max-w-md border border-white/20 bg-[#1a2129] p-4 flex flex-col gap-3 rounded" onSubmit={(e) => {
        e.preventDefault(); try { settings.configure(base, token); setOpen(false); } catch(e) { setError((e as Error).message); }
      }}>
        <div className="flex items-center justify-between"><h2 id="gateway-title">Gateway connection</h2><button type="button" aria-label="Close" title="Close" onClick={() => setOpen(false)}><X size={18}/></button></div>
        <label className="text-sm">HTTPS address<input autoFocus required type="url" value={base} onChange={(e) => setBase(e.target.value)} placeholder="https://car.tailnet.ts.net" className="mt-1 w-full bg-black/30 border border-white/20 p-2"/></label>
        <label className="text-sm">Session token<input required type="password" autoComplete="off" value={token} onChange={(e) => setToken(e.target.value)} className="mt-1 w-full bg-black/30 border border-white/20 p-2"/></label>
        {error && <p role="alert" className="text-sm text-red-400">{error}</p>}
        <button type="submit" className="border border-white/30 p-2">Connect</button>
      </form>
    </div>}
  </header>;
}
