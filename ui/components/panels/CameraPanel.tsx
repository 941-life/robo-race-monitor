"use client";
import { useEffect, useRef, useState } from "react";
import { Video, VideoOff } from "lucide-react";
import { useSettingsStore } from "@/lib/store/settings";
export default function CameraPanel() {
  const canvas = useRef<HTMLCanvasElement>(null);
  const { camUrl, gatewayToken } = useSettingsStore();
  const [enabled,setEnabled] = useState(true);
  const [live,setLive] = useState(false);
  const [fps,setFps] = useState(0);
  useEffect(() => {
    if (!enabled || !camUrl || !gatewayToken) return;
    let active=true, ws: WebSocket | undefined, retry: ReturnType<typeof setTimeout> | undefined;
    let decoding=false, lastFrame=0, count=0, opened=Date.now(), generation=0;
    const connect = () => {
      if (!active || document.hidden) return;
      const current=++generation;
      opened=Date.now(); lastFrame=0;
      try { ws=new WebSocket(camUrl,[`auth.${gatewayToken}`]); } catch { retry=setTimeout(connect,3000); return; }
      ws.binaryType="blob";
      ws.onmessage=async (e) => {
        if (!active || decoding || current!==generation) return;
        decoding=true;
        try {
          const image=await createImageBitmap(e.data);
          if (active && current===generation && canvas.current) {
            const c=canvas.current; c.width=image.width; c.height=image.height;
            c.getContext("2d")?.drawImage(image,0,0); lastFrame=Date.now(); count++;
          }
          image.close();
        } catch { /* A corrupt frame is discarded, not replayed. */ }
        finally { decoding=false; }
      };
      ws.onclose=() => { if(active && current===generation) {setLive(false); retry=setTimeout(connect,3000);} };
      ws.onerror=() => ws?.close();
    };
    const visibility=() => { generation++; clearTimeout(retry); ws?.close(); setLive(false); if(!document.hidden)connect(); };
    document.addEventListener("visibilitychange",visibility); connect();
    const timer=setInterval(() => {
      setLive(Date.now()-lastFrame<2000); setFps(count); count=0;
      if (ws && !document.hidden && Date.now()-Math.max(opened,lastFrame)>8000) ws.close();
    },1000);
    return () => {active=false;generation++;clearTimeout(retry);clearInterval(timer);document.removeEventListener("visibilitychange",visibility);ws?.close();};
  },[camUrl,gatewayToken,enabled]);
  return <section className="h-full min-h-[180px] flex flex-col bg-[#262e38] border border-white/10 overflow-hidden">
    <div className="flex justify-between items-center px-3 py-2 border-b border-white/10"><h2 className="text-sm font-bold">Camera</h2><div className="flex items-center gap-2"><span className="text-xs text-gray-400">{live && enabled ? `${fps} fps` : "NO SIGNAL"}</span><button className="h-7 w-7 flex items-center justify-center" title={enabled ? "Disable video" : "Enable video"} aria-label={enabled ? "Disable video" : "Enable video"} aria-pressed={enabled} onClick={() => {setEnabled(!enabled);setLive(false);}}>{enabled ? <Video size={16}/> : <VideoOff size={16}/>}</button></div></div>
    <div className="relative flex-1 min-h-0 flex items-center justify-center bg-black"><canvas ref={canvas} className="max-w-full max-h-full object-contain"/>{(!live || !enabled) && <div className="absolute inset-0 bg-black/85 flex items-center justify-center text-xs text-gray-400">{enabled ? "No fresh camera frame" : "Video off"}</div>}</div>
  </section>;
}
