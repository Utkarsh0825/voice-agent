import { useEffect, useRef, useState } from "react";
import { api, type J } from "./api";
import { useConversation } from "./useConversation";
import { Avatar, Composer } from "./components/Voice";

export default function OpenChat({ settings }: { settings: J }) {
  const conv = useConversation({ replyUrl: (id) => `/api/open/${id}/reply`, handsFree: settings.hands_free, voice: settings.voice });
  const [ready, setReady] = useState(false);
  const started = useRef(false);
  const bottom = useRef<HTMLDivElement>(null);
  useEffect(() => { if (started.current) return; started.current = true;
    api.post("/api/open/start").then((r) => { setReady(true); conv.begin(r.session_id, r.turn); }); }, []);
  useEffect(() => { bottom.current?.scrollIntoView({ behavior: "smooth" }); }, [conv.turns]);
  const name = settings.open_name || "Ava";
  return (
    <div className="mx-auto flex h-full max-w-3xl flex-col px-6 py-5">
      <div className="flex flex-col items-center">
        <Avatar name={name} initials={name.slice(0, 2).toUpperCase()} level={conv.level} speaking={conv.phase === "speaking"} size={110} />
        <div className="-mt-2 text-lg font-semibold">{name}</div>
        <div className="text-xs muted">Open conversation · guardrails off · any topic</div>
      </div>
      <div className="mt-4 flex-1 space-y-3 overflow-auto pb-4">
        {conv.turns.map((t, i) => t.role === "user" ? (
          <div key={i} className="flex justify-end fade-in"><div className="max-w-[78%] rounded-3xl rounded-br-lg px-4 py-2.5 text-[15px] text-white" style={{ background: "var(--mta)" }}>{t.text}</div></div>
        ) : (
          <div key={i} className="flex fade-in"><div className="max-w-[78%] rounded-3xl rounded-bl-lg px-4 py-2.5 text-[15px]" style={{ background: "var(--panel)", border: "1px solid var(--line)" }}>{t.text}</div></div>
        ))}
        {conv.phase === "thinking" && <div className="dots px-4 text-xl muted"><span>•</span><span>•</span><span>•</span></div>}
        <div ref={bottom} />
      </div>
      <Composer phase={conv.phase} micLevel={conv.micLevel} onMic={conv.toggleMic} onSend={conv.send} handsFree={settings.hands_free}
        disabled={!ready} labels={{ thinking: `${name} is thinking…`, speaking: `${name} is talking`, idle: "Tap the mic or type" }} />
    </div>
  );
}
