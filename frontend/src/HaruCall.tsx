import { useEffect, useRef, useState } from "react";
import { Headphones, Phone, PhoneOff } from "lucide-react";
import type { J } from "./api";
import { Avatar } from "./components/Voice";

const PERSONAS = [
  { id: "companion", label: "NYC companion", hint: "Chat about anything" },
  { id: "customer", label: "Live subway customer", hint: "Practice a booth call (not scored)" },
  { id: "haru", label: "Haru original", hint: "The model's own persona" },
];

/** Full-duplex call with Haru-4B: mic streams continuously (24 kHz float32) over a WebSocket,
 *  133 ms voice frames stream back and are scheduled gap-free. Both sides can talk at once. */
export default function HaruCall({ settings, voices }: { settings: J; voices: string[] }) {
  const [persona, setPersona] = useState("companion");
  const [voice, setVoice] = useState<string>(settings.open_voice || "af_heart");
  const [state, setState] = useState<"idle" | "connecting" | "live" | "error">("idle");
  const [status, setStatus] = useState("");
  const [info, setInfo] = useState<J | null>(null);
  const [caption, setCaption] = useState("");
  const [stats, setStats] = useState<J | null>(null);
  const [level, setLevel] = useState(0);
  const [micLevel, setMicLevel] = useState(0);
  const refs = useRef<{ ws?: WebSocket; ctx?: AudioContext; stream?: MediaStream; proc?: ScriptProcessorNode; next: number }>({ next: 0 });

  useEffect(() => () => hangup(), []);

  async function call() {
    setState("connecting"); setCaption(""); setStats(null); setStatus("Opening microphone…");
    try {
      const ctx = new AudioContext({ sampleRate: 24000 });
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
      const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/api/haru/ws`);
      ws.binaryType = "arraybuffer";
      refs.current = { ws, ctx, stream, next: 0 };
      ws.onopen = () => ws.send(JSON.stringify({ persona, voice, name: settings.open_name }));
      ws.onmessage = (ev) => {
        if (typeof ev.data !== "string") return playFrame(new Float32Array(ev.data));
        const d = JSON.parse(ev.data);
        if (d.type === "info") setInfo(d);
        else if (d.type === "status") setStatus(d.message);
        else if (d.type === "ready") { setState("live"); setStatus(""); startMic(); }
        else if (d.type === "text") setCaption((c) => (c + d.text).slice(-600));
        else if (d.type === "stats") setStats(d);
        else if (d.type === "error") { setStatus(d.message); setState("error"); }
      };
      ws.onclose = () => { if (refs.current.ws === ws) { stopAudio(); setState((s) => (s === "error" ? s : "idle")); } };
    } catch (e) { setStatus(String(e)); setState("error"); }
  }

  function startMic() {
    const { ctx, stream, ws } = refs.current;
    if (!ctx || !stream || !ws) return;
    const src = ctx.createMediaStreamSource(stream);
    const proc = ctx.createScriptProcessor(1024, 1, 1);
    proc.onaudioprocess = (e) => {
      const d = e.inputBuffer.getChannelData(0);
      let s = 0; for (let i = 0; i < d.length; i += 4) s += d[i] * d[i];
      setMicLevel(Math.min(1, Math.sqrt(s / (d.length / 4)) * 12));
      if (ws.readyState === 1) ws.send(new Float32Array(d).buffer);
      e.outputBuffer.getChannelData(0).fill(0);
    };
    src.connect(proc); proc.connect(ctx.destination);
    refs.current.proc = proc;
  }

  function playFrame(pcm: Float32Array) {
    const { ctx } = refs.current;
    if (!ctx) return;
    const buf = ctx.createBuffer(1, pcm.length, 24000);
    buf.getChannelData(0).set(pcm);
    const src = ctx.createBufferSource(); src.buffer = buf; src.connect(ctx.destination);
    const now = ctx.currentTime;
    if (refs.current.next < now + 0.06) refs.current.next = now + 0.12;   // small jitter buffer
    src.start(refs.current.next);
    refs.current.next += buf.duration;
    let s = 0; for (let i = 0; i < pcm.length; i += 8) s += pcm[i] * pcm[i];
    const lv = Math.min(1, Math.sqrt(s / (pcm.length / 8)) * 6);
    setTimeout(() => setLevel(lv), Math.max(0, (refs.current.next - buf.duration - now) * 1000));
  }

  function stopAudio() {
    const r = refs.current;
    r.proc?.disconnect(); r.stream?.getTracks().forEach((t) => t.stop()); r.ctx?.close().catch(() => {});
    setLevel(0); setMicLevel(0);
  }

  function hangup() {
    const r = refs.current;
    try { r.ws?.send(JSON.stringify({ type: "stop" })); r.ws?.close(); } catch { /* closed */ }
    refs.current = { next: 0 };
    stopAudio();
    setState("idle");
  }

  const name = info?.title?.split(" · ")[0] || (persona === "haru" ? "Haru" : settings.open_name || "Ava");
  const live = state === "live";
  return (
    <div className="flex flex-col items-center">
      {!live && state !== "connecting" && (
        <div className="mb-6 w-full max-w-xl space-y-3 fade-in">
          <div className="grid grid-cols-3 gap-2">
            {PERSONAS.map((p) => (
              <button key={p.id} onClick={() => setPersona(p.id)} className={`panel card p-3 text-left ${persona === p.id ? "!border-[color:var(--mta-2)]" : ""}`}>
                <div className="text-sm font-semibold">{p.label}</div><div className="text-xs muted">{p.hint}</div>
              </button>))}
          </div>
          <div className="flex items-center gap-3 text-sm">
            <span className="muted">Voice</span>
            <select className="input !w-40 !py-1.5" value={voice} onChange={(e) => setVoice(e.target.value)}>
              {voices.map((v) => <option key={v}>{v}</option>)}</select>
            <span className="flex items-center gap-1 text-xs muted"><Headphones size={13} />Headphones recommended (prevents echo)</span>
          </div>
        </div>
      )}
      <Avatar name={name} initials={name.slice(0, 2).toUpperCase()} level={live ? Math.max(level, micLevel * 0.25) : 0} speaking={live} size={120} />
      <div className="-mt-2 text-lg font-semibold">{info?.title || name}</div>
      <div className="text-xs muted">{info?.subtitle || "Live full-duplex · Haru-4B (8-bit) · talk over each other naturally"}</div>
      {status && <div className="mt-2 text-sm muted">{status}</div>}
      {live && <div className="mt-4 min-h-[72px] w-full max-w-xl rounded-2xl px-4 py-3 text-[15px] leading-relaxed" style={{ background: "var(--panel)", border: "1px solid var(--line)" }}>
        {caption.trim() || <span className="muted">Say hi…</span>}</div>}
      {live && info?.situation && <details className="mt-2 w-full max-w-xl text-xs muted"><summary className="cursor-pointer">Customer's hidden situation</summary>{info.situation}</details>}
      <div className="mt-6">
        {live || state === "connecting"
          ? <button className="btn btn-red !px-6 !py-3" onClick={hangup}><PhoneOff size={18} />End call</button>
          : <button className="btn !px-6 !py-3 text-white" style={{ background: "#34c759" }} onClick={call}><Phone size={18} />Start live call</button>}
      </div>
      {stats && live && <div className="mt-3 text-[11px] muted tabular-nums">{stats.ms_per_frame} ms per 133 ms frame · {stats.dropped_frames} dropped</div>}
      <div className="mt-6 max-w-xl text-center text-[11px] muted">Haru is a research base model: very natural timing and interruptions, but it may drift off-topic or
        state wrong facts. Scored NYCT training uses the guarded Training mode.</div>
    </div>
  );
}
