import { useSettingsStore } from "@/lib/store/settings";
import type { SessionStatus } from "@/lib/store/session";

async function request(path: string, method = "GET", body?: unknown): Promise<SessionStatus> {
  const { gatewayUrl, gatewayToken } = useSettingsStore.getState();
  if (!gatewayUrl || !gatewayToken) throw new Error("Gateway connection is not configured");
  const r = await fetch(`${gatewayUrl}${path}`, {
    method, headers: { "Content-Type": "application/json", "X-Gateway-Token": gatewayToken },
    body: body === undefined ? undefined : JSON.stringify(body), signal: AbortSignal.timeout(5000),
  });
  if (!r.ok) throw new Error(`Gateway HTTP ${r.status}`);
  return r.json();
}
export const sessionStart = (label?: string) => request("/api/session/start", "POST", { label: label ?? null });
export const sessionStop = () => request("/api/session/stop", "POST");
export const sessionStatus = () => request("/api/session/status");
