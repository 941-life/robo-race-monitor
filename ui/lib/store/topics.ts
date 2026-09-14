"use client";
import { create } from "zustand";
import { useTimeSeriesStore } from "./timeseries";

export type WsStatus = "idle" | "connecting" | "connected" | "disconnected";
export type Envelope = { topic: string; category: string; stamp: number; ttl: number | null; data: unknown };
export type Health = {
  ros_ready?: boolean; ros_error?: string; ros_worker_alive?: boolean;
  topics?: Record<string, { age_sec: number | null; error: string | null }>;
  camera_age_sec?: number | null; camera_error?: string | null;
  recording_error?: string | null;
};
export type Batch = { type: "batch"; topics: Envelope[]; ages: Record<string, number>; health: Health; echo_ms?: number | null };
const SERIES = new Set(["/cross_track_error", "/lqr_debug/steer_cmd_deg", "/highway/target_speed_kph", "/lqr_debug/ego_speed_kph"]);
type State = {
  status: WsStatus; latest: Record<string, Envelope>; ages: Record<string, number>;
  health: Health; now: number; lastBatchAt: number;
  setStatus: (s: WsStatus) => void; ingestBatch: (b: Batch) => void; tick: () => void;
};
export const useTopicsStore = create<State>((set) => ({
  status: "idle", latest: {}, ages: {}, health: {}, now: 0, lastBatchAt: 0,
  setStatus: (status) => set(status === "connected" ? { status } : { status, latest: {}, ages: {} }),
  tick: () => set({ now: Date.now() }),
  ingestBatch: (batch) => {
    const time = Date.now();
    set((s) => {
      const latest = { ...s.latest };
      for (const key of Object.keys(latest)) if (!(key in batch.ages)) delete latest[key];
      for (const env of batch.topics) latest[env.topic] = env;
      return { latest, ages: batch.ages, health: batch.health, now: time, lastBatchAt: time };
    });
    for (const env of batch.topics) {
      const value = (env.data as { data?: number })?.data;
      if (SERIES.has(env.topic) && typeof value === "number" && Number.isFinite(value) &&
          (env.ttl === null || batch.ages[env.topic] <= env.ttl))
        useTimeSeriesStore.getState().push(env.topic, env.stamp, value);
    }
  },
}));

function fresh(s: State, topic: string) {
  const env = s.latest[topic];
  if (!env || s.status !== "connected" || s.now-s.lastBatchAt > 3000) return undefined;
  const age = (s.ages[topic] ?? Infinity) + Math.max(0, s.now-s.lastBatchAt)/1000;
  return env.ttl === null || age <= env.ttl ? env.data : undefined;
}
export function useTopic<T = unknown>(topic: string): T | undefined {
  return useTopicsStore((s) => fresh(s, topic) as T | undefined);
}
export function useTopicVal(topic: string) {
  const v = useTopic<{data: number | null}>(topic)?.data;
  return typeof v === "number" && Number.isFinite(v) ? v : undefined;
}
export function useTopicStr(topic: string) { return useTopic<{data: string}>(topic)?.data; }
export function useTopicBool(topic: string) { return useTopic<{data: boolean}>(topic)?.data; }
export function useIsStale(topic: string) { return useTopic(topic) === undefined; }
