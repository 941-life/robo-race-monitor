import { useTopicsStore, type Batch } from "@/lib/store/topics";
import { useSettingsStore } from "@/lib/store/settings";

export function initWS() {
  let ws: WebSocket | null = null;
  let retry: ReturnType<typeof setTimeout> | undefined;
  let stopped = false, generation = 0, delay = 1000, lastReceive = Date.now();
  const schedule = () => {
    if (stopped || retry) return;
    retry = setTimeout(() => { retry = undefined; connect(); }, delay + Math.random()*300);
    delay = Math.min(delay*2, 10000);
  };
  const connect = () => {
    const { wsUrl, gatewayToken } = useSettingsStore.getState();
    if (stopped || !wsUrl || !gatewayToken) { useTopicsStore.getState().setStatus("idle"); return; }
    const current = ++generation;
    useTopicsStore.getState().setStatus("connecting");
    lastReceive = Date.now();
    let socket: WebSocket;
    try { socket = new WebSocket(wsUrl, [`auth.${gatewayToken}`]); }
    catch { useTopicsStore.getState().setStatus("disconnected"); schedule(); return; }
    ws = socket;
    const ping = () => { if(socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify({type:"ping",sent_ms:Date.now()})); };
    socket.onopen = () => { if (current === generation) { lastReceive = Date.now(); ping(); } };
    socket.onmessage = (e) => {
      if (current !== generation) return;
      try {
        const batch = JSON.parse(e.data) as Batch;
        if (batch.type !== "batch" || !Array.isArray(batch.topics) || !batch.ages || !batch.health) return;
        ping();
        // Echo measures round-trip delay without assuming synchronized vehicle/browser clocks.
        if (typeof batch.echo_ms !== "number") return;
        const latency = Date.now()-batch.echo_ms;
        if (latency < 0 || latency > 3000) { socket.close(); return; }
        for (const topic of Object.keys(batch.ages)) batch.ages[topic] += latency/1000;
        lastReceive = Date.now(); delay = 1000;
        useTopicsStore.getState().setStatus("connected");
        useTopicsStore.getState().ingestBatch(batch);
      } catch { /* Invalid frames never count as a heartbeat. */ }
    };
    socket.onclose = () => {
      if (current !== generation) return;
      ws = null; useTopicsStore.getState().setStatus("disconnected"); schedule();
    };
    socket.onerror = () => socket.close();
  };
  const restart = () => {
    generation++; ws?.close(); ws = null;
    clearTimeout(retry); retry = undefined; delay = 1000; connect();
  };
  const unsubscribe = useSettingsStore.subscribe((s, prev) => {
    if (s.wsUrl !== prev.wsUrl || s.gatewayToken !== prev.gatewayToken) restart();
  });
  const tick = setInterval(() => {
    useTopicsStore.getState().tick();
    if (ws && Date.now()-lastReceive > 8000) restart();
  }, 500);
  window.addEventListener("online", restart);
  connect();
  return () => {
    stopped = true; generation++; clearTimeout(retry); clearInterval(tick);
    unsubscribe(); window.removeEventListener("online", restart); ws?.close();
  };
}
