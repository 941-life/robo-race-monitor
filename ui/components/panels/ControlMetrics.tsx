"use client";
import { useTopic, useTopicVal } from "@/lib/store/topics";

type MetricCardProps = {
  label: string;
  value: number | undefined;
  unit?: string;
  precision?: number;
  warning?: boolean;
  danger?: boolean;
};

function MetricCard({ label, value, unit = "", precision = 2, warning, danger }: MetricCardProps) {
  const display = value !== undefined && value !== null ? value.toFixed(precision) : "??";
  const valueColor = danger ? "text-[#e22718]" : warning ? "text-[#f4b400]" : "text-white";
  const accentBar = danger
    ? "border-l-[#e22718]"
    : warning
      ? "border-l-[#f4b400]"
      : "border-l-transparent";

  return (
    <div className={`bg-[#1a2129] border border-l-2 border-white/10 p-2.5 flex flex-col gap-1.5 ${accentBar}`}>
      <span className="text-xs font-bold uppercase tracking-[1.5px] text-[#bbbbbb] leading-none">
        {label}
      </span>
      <div className="flex items-baseline gap-1.5">
        <span className={`text-xl font-bold tabular-nums leading-none font-mono ${valueColor}`}>
          {display}
        </span>
        {value !== undefined && unit && (
          <span className="text-sm text-[#6b6b6b] font-normal">{unit}</span>
        )}
      </div>
    </div>
  );
}

export default function ControlMetrics() {
  const cte = useTopicVal("/cross_track_error");
  const steer = useTopicVal("/lqr_debug/steer_cmd_deg");
  const targetVel = useTopicVal("/highway/target_speed_kph");
  const currentVel = useTopicVal("/lqr_debug/ego_speed_kph");
  const curvature = useTopicVal("/lqr_debug/speed_preview_curvature");
  const headingError = useTopicVal("/heading_error");
  const command = useTopic<{accel: number; brake: number}>("/ctrl_cmd");

  const hasData = cte !== undefined || currentVel !== undefined;

  return (
    <div className="bg-[#262e38] border border-white/10 flex flex-col overflow-hidden shrink-0">
      <div className="flex items-center gap-2 px-3 py-2 border-b border-white/10">
        <span className="w-0.5 h-4 bg-[#1c69d4] shrink-0" />
        <span className="text-[13px] font-bold uppercase tracking-[1.5px] text-white">
          Control Metrics
        </span>
      </div>
      {!hasData ? (
        <div className="flex flex-col items-center justify-center p-8 gap-3">
          <div className="w-5 h-5 border-2 border-[#1c69d4]/30 border-t-[#1c69d4] rounded-full animate-spin" />
          <span className="text-sm text-[#6b6b6b]">Waiting for control data</span>
        </div>
      ) : (
        <div className="grid grid-cols-2 gap-px bg-white/5">
          <MetricCard
            label="CTE"
            unit="m"
            value={cte}
            precision={3}
            warning={Math.abs(cte ?? 0) > 0.3}
            danger={Math.abs(cte ?? 0) > 0.6}
          />
          <MetricCard label="Steer" unit="deg" value={steer} precision={1} />
          <MetricCard label="ADAS target" unit="km/h" value={targetVel} precision={1} />
          <MetricCard label="Actual speed" unit="km/h" value={currentVel} precision={1} />
          <MetricCard label="Curvature" unit="1/m" value={curvature} precision={4} />
          <MetricCard
            label="Heading Err"
            unit="deg"
            value={headingError === undefined ? undefined : headingError * 180 / Math.PI}
            precision={2}
            warning={Math.abs(headingError ?? 0) > 5 * Math.PI / 180}
          />
          <MetricCard label="Accel command" value={command?.accel} precision={2} />
          <MetricCard label="Brake command" value={command?.brake} precision={2} />
        </div>
      )}
    </div>
  );
}
