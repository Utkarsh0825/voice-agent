import { useEffect, useState, type ReactNode } from "react";
import { Mic } from "lucide-react";
import type { Phase } from "../useConversation";

const PALETTE = ["#0039A6", "#FF6319", "#00933C", "#B933AD", "#EE352E", "#996633", "#6CBE45"];

export function Avatar({ name, initials, level, speaking, size = 120 }: { name: string; initials: string; level: number; speaking: boolean; size?: number }) {
  const c = PALETTE[[...name].reduce((a, ch) => a + ch.charCodeAt(0), 0) % PALETTE.length];
  return (
    <div className="relative grid place-items-center" style={{ width: size * 1.5, height: size * 1.5 }}>
      <div className="orb absolute rounded-full" style={{ width: size, height: size, background: c, opacity: 0.18, transform: `scale(${1 + (speaking ? level * 0.6 : 0)})` }} />
      <div className="orb absolute rounded-full" style={{ width: size, height: size, background: c, opacity: 0.12, transform: `scale(${1 + (speaking ? level * 1.1 : 0)})` }} />
      <div className="relative grid place-items-center rounded-full text-white shadow-lg"
        style={{ width: size, height: size, background: `linear-gradient(145deg, ${c}, ${c}cc)`, fontSize: size * 0.34, fontWeight: 600 }}>{initials}</div>
    </div>
  );
}

const LABEL: Record<Phase, string> = {
  transcribing: "Recognizing your speech…", thinking: "Customer is replying…",
  recording: "Recording your voice", speaking: "Customer is talking",
  listening: "Listening — just speak", ended: "Conversation ended",
};

export function Status({ phase, level, icon, onSend }: {
  phase: Phase; level: number; icon: ReactNode; onSend?: () => void;
}) {
  const on = phase === "listening" || phase === "recording";
  return (
    <div className="panel flex items-center justify-center gap-3 px-3 py-4 text-sm">
      <span className="grid h-9 w-9 shrink-0 place-items-center rounded-full text-white transition" style={{ background: on ? "#d70015" : "var(--muted)",
        boxShadow: on ? `0 0 0 ${3 + level * 16}px rgba(215,0,21,.16)` : undefined }}>{icon}</span>
      <span role="status">{LABEL[phase]}</span>
      {phase === "recording" && onSend && <button type="button" className="btn btn-soft shrink-0" onClick={onSend}>Send now</button>}
    </div>
  );
}

/** Press and hold, like the talk button at a real booth. Space bar works too. */
export function BoothButton({ phase, level, onHold }: { phase: Phase; level: number; onHold: (down: boolean) => void }) {
  const [down, setDown] = useState(false);
  const ready = phase === "listening";
  const set = (v: boolean) => { if (v && !ready) return; setDown(v); onHold(v); };
  useEffect(() => {
    const key = (e: KeyboardEvent) => { if (e.code !== "Space" || e.repeat) return; e.preventDefault(); set(e.type === "keydown"); };
    window.addEventListener("keydown", key); window.addEventListener("keyup", key);
    return () => { window.removeEventListener("keydown", key); window.removeEventListener("keyup", key); };
  });
  useEffect(() => { if (!ready) setDown(false); }, [ready]);
  return (
    <div className="flex flex-col items-center gap-2">
      <button disabled={!ready} title="Hold to talk"
        onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); set(true); }} onPointerUp={() => set(false)} onPointerCancel={() => set(false)}
        onContextMenu={(e) => e.preventDefault()}
        className="grid h-20 w-20 touch-none select-none place-items-center rounded-full text-white shadow-lg transition disabled:opacity-35"
        style={{ background: down ? "#d70015" : "var(--mta)", transform: down ? "scale(.94)" : undefined,
          boxShadow: down ? `0 0 0 ${6 + level * 22}px rgba(215,0,21,.18)` : undefined }}><Mic size={30} /></button>
      <div className="text-sm muted">{ready ? (down ? "On the booth speaker — release to send" : "Press and hold to talk") : LABEL[phase]}</div>
    </div>
  );
}
