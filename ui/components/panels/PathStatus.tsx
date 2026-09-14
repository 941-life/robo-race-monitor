"use client";
import { useTopic, useTopicStr, useTopicVal } from "@/lib/store/topics";
function Scalar({ topic, unit }: {topic: string; unit: string}) {
  const value = useTopic<{data: number | null; nonfinite?: string}>(topic);
  return <span>{value?.nonfinite === "inf" ? "INF" : typeof value?.data === "number" ? `${value.data.toFixed(1)} ${unit}` : "--"}</span>;
}
export default function PathStatus() {
  const current = useTopicVal("/highway/current_lane");
  const target = useTopicVal("/highway/target_lane");
  const fsm = useTopicStr("/highway/lane_change_state");
  const diagnostic = useTopicStr("/highway/diagnostics");
  const final = useTopicStr("/lattice/decision");
  const path = useTopic<{n: number; frame_id: string}>("/selected_path");
  return <section className="bg-[#262e38] border border-white/10 shrink-0">
    <h2 className="text-sm font-bold p-3 border-b border-white/10">Lane Change / Path</h2>
    <dl className="p-3 grid grid-cols-2 gap-2 text-xs">
      <dt>Current / Target lane</dt><dd>{current ?? "--"} / {target ?? "--"}</dd>
      <dt>FSM</dt><dd className="break-all">{fsm ?? "--"}</dd>
      <dt>Front gap</dt><dd><Scalar topic="/highway/front_gap" unit="m"/></dd>
      <dt>Rear gap</dt><dd><Scalar topic="/highway/rear_gap" unit="m"/></dd>
      <dt>Front TTC</dt><dd><Scalar topic="/highway/front_ttc" unit="s"/></dd>
      <dt>Rear TTC</dt><dd><Scalar topic="/highway/rear_ttc" unit="s"/></dd>
      <dt>Selected path</dt><dd>{path ? `${path.n} pts / ${path.frame_id}` : "--"}</dd>
    </dl>
    <div className="p-3 border-t border-white/10 text-xs space-y-2">
      <p className="text-gray-400">Final planner</p><p className="break-all max-h-24 overflow-auto">{final ?? "--"}</p>
      <details><summary className="cursor-pointer text-gray-400">ADAS diagnostics</summary><p className="break-all max-h-40 overflow-auto mt-2">{diagnostic ?? "--"}</p></details>
    </div>
  </section>;
}
