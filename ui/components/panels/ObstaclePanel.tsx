"use client";
import { useTopic } from "@/lib/store/topics";
export type Objects = {frame_id: string; total: number; sensor_healthy: boolean; sensor_stale_s: number | null;
  objects: {id: number; class_name: string; x: number; y: number; predicted: boolean}[]};
export default function ObstaclePanel() {
  const data = useTopic<Objects>("/objects");
  return <section className="bg-[#262e38] border border-white/10 shrink-0">
    <div className="p-3 flex items-center justify-between border-b border-white/10"><h2 className="text-sm font-bold">Perception</h2><span className="text-xs text-gray-400">{data ? `${data.total} objects` : "--"}</span></div>
    <div className="px-3 py-2 text-xs">Sensor: <span className={data?.sensor_healthy === false ? "text-red-400" : ""}>{data ? data.sensor_healthy ? "Healthy" : "Unhealthy" : "--"}</span> / Frame: {data?.frame_id ?? "--"}</div>
    <div className="max-h-32 overflow-auto"><table className="w-full text-xs text-left"><thead><tr><th className="px-3 py-1">Detection ID</th><th>Class</th><th>Predicted</th></tr></thead><tbody>{data?.objects.slice(0,12).map((o,i) => <tr key={`${o.id}-${i}`}><td className="px-3 py-1">{o.id}</td><td>{o.class_name}</td><td>{o.predicted ? "Yes" : "No"}</td></tr>)}</tbody></table></div>
  </section>;
}
