"use client";
import { useTopicStr, useTopicsStore } from "@/lib/store/topics";
export default function FlagGrid() {
  const region = useTopicStr("/highway/region");
  const mode = useTopicStr("/highway/longitudinal_mode");
  const action = useTopicStr("/highway/safety_action");
  const light = useTopicStr("/traffic_light_state");
  const health = useTopicsStore((s) => s.health);
  const connected = useTopicsStore((s) => s.status === "connected" && s.now-s.lastBatchAt <= 3000);
  return <section className="bg-[#262e38] border border-white/10 shrink-0">
    <h2 className="text-sm font-bold p-3 border-b border-white/10">Mission Status</h2>
    <dl className="grid grid-cols-2 gap-2 p-3 text-xs">
      {[["Highway", region], ["Longitudinal", mode], ["Safety", action], ["Traffic light", light]].map(([label,value]) => <div key={label} className="min-w-0"><dt className="text-gray-400">{label}</dt><dd className="mt-1 break-all">{value ?? "--"}</dd></div>)}
    </dl>
    {connected && Object.entries(health.topics ?? {}).filter(([,v]) => v.error).slice(0,2).map(([t,v]) => <p key={t} role="alert" className="px-3 pb-2 text-xs text-amber-400 break-all">{t}: {v.error}</p>)}
  </section>;
}
