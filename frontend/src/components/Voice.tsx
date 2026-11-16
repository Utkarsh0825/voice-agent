import { Loader2, Mic, MicOff, Send } from "lucide-react";
import { useState } from "react";
import type { Phase } from "../useConversation";

const PALETTE = ["#0039A6", "#FF6319", "#00933C", "#B933AD", "#EE352E", "#996633", "#6CBE45"];

export function Avatar({ name, initials, level, speaking, size = 120 }: { name: string; initials: string; level: number; speaking: boolean; size?: number }) {
  const c = PALETTE[[...name].reduce((a, ch) => a + ch.charCodeAt(0), 0) % PALETTE.length];
  return (
    <div className="relative grid place-items-center" style={{ width: size * 1.5, height: size * 1.5 }}>
      <div className="orb absolute rounded-full" style={{ width: size, height: size, background: c, opacity: 0.18,
        transform: `scale(${1 + (speaking ? level * 0.6 : 0)})` }} />
      <div className="orb absolute rounded-full" style={{ width: size, height: size, background: c, opacity: 0.12,
        transform: `scale(${1 + (speaking ? level * 1.1 : 0)})` }} />
      <div className="relative grid place-items-center rounded-full text-white shadow-lg"
        style={{ width: size, height: size, background: `linear-gradient(145deg, ${c}, ${c}cc)`, fontSize: size * 0.34, fontWeight: 600 }}>{initials}</div>
    </div>
  );
}

const LABEL: Record<Phase, string> = { idle: "Tap the mic or type to respond", thinking: "Customer is thinking…", speaking: "Customer is talking",
  listening: "Listening… speak naturally", transcribing: "Got it…", ended: "Conversation ended" };

export function Composer({ phase, micLevel, onMic, onSend, handsFree, disabled, labels }: {
  phase: Phase; micLevel: number; onMic: () => void; onSend: (t: string) => void; handsFree: boolean; disabled?: boolean; labels?: Partial<Record<Phase, string>> }) {
  const [text, setText] = useState("");
  const listening = phase === "listening";
  const busy = phase === "thinking" || phase === "transcribing";
  const go = () => { if (text.trim()) { onSend(text); setText(""); } };
  return (
    <div className="w-full">
      <div className="mb-3 flex items-center justify-center gap-2 text-sm muted h-5">
        {busy && <Loader2 size={14} className="animate-spin" />}
        {{ ...LABEL, ...labels }[phase]}{listening && handsFree && <span className="text-xs">(pauses end your turn)</span>}
      </div>
      <div className="flex items-center gap-3">
        <button disabled={disabled || phase === "ended"} onClick={onMic} title={listening ? "Finish speaking" : "Speak"}
          className="relative grid h-14 w-14 shrink-0 place-items-center rounded-full text-white shadow-md transition disabled:opacity-40"
          style={{ background: listening ? "#d70015" : "var(--mta)", boxShadow: listening ? `0 0 0 ${4 + micLevel * 18}px rgba(215,0,21,.18)` : undefined }}>
          {listening ? <MicOff size={22} /> : <Mic size={22} />}
        </button>
        <div className="flex flex-1 items-center gap-2 rounded-full pl-4 pr-1.5 py-1.5" style={{ background: "var(--panel-2)" }}>
          <input className="flex-1 bg-transparent py-2 text-[15px] outline-none" placeholder="…or type your reply"
            value={text} disabled={disabled || phase === "ended"} onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter") go(); }} />
          <button className="btn btn-blue !p-2.5" disabled={!text.trim() || busy} onClick={go}><Send size={16} /></button>
        </div>
      </div>
    </div>
  );
}
