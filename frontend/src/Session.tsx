import { useEffect, useRef, useState } from "react";
import { ChevronLeft, Flag, Volume2 } from "lucide-react";
import { api, type J } from "./api";
import { useConversation } from "./useConversation";
import { Avatar, Composer } from "./components/Voice";
import StationPanel from "./components/StationPanel";
import ScoreModal from "./components/ScoreModal";
import { ScIcon } from "./components/Icons";

export default function Session({ scenarioId, settings, onExit, onNext }: { scenarioId?: string; settings: J; onExit: () => void; onNext: (id?: string) => void }) {
  const [info, setInfo] = useState<J | null>(null);
  const [score, setScore] = useState<J | null>(null);
  const [scoring, setScoring] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const bottom = useRef<HTMLDivElement>(null);
  const conv = useConversation({ replyUrl: (id) => `/api/session/${id}/reply`, handsFree: settings.hands_free, voice: settings.voice,
    onEnded: () => doScore() });
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return; started.current = true;
    api.post("/api/session/start", { scenario_id: scenarioId }).then((r) => { setInfo(r); conv.begin(r.session_id, r.turn, { questions: 1 }); })
      .catch((e) => setErr(String(e)));
  }, []);
  useEffect(() => { bottom.current?.scrollIntoView({ behavior: "smooth" }); }, [conv.turns, conv.phase]);

  async function doScore() {
    if (!info && !conv.sid.current) return;
    setScoring(true);
    try { setScore(await api.post(`/api/session/${conv.sid.current}/score`)); } catch (e) { setErr(String(e)); }
    setScoring(false);
  }
  const endNow = () => { conv.stopAll(); doScore(); };

  if (err) return <div className="p-10 text-center"><div className="text-[color:var(--bad)]">{err}</div><button className="btn btn-soft mt-4" onClick={onExit}>Back</button></div>;
  if (!info) return <div className="grid h-full place-items-center"><div className="text-center"><div className="dots text-3xl"><span>•</span><span>•</span><span>•</span></div>
    <div className="mt-2 muted">A customer is walking up to your booth…</div></div></div>;

  const p = info.persona, q = Math.min(conv.meta.questions ?? 1, info.max_questions);
  const speaking = conv.phase === "speaking";
  return (
    <div className="mx-auto flex h-full max-w-7xl gap-6 px-6 py-5">
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex items-center gap-3">
          <button className="btn btn-soft !p-2" onClick={() => { conv.stopAll(); onExit(); }}><ChevronLeft size={16} /></button>
          <span className="grid h-8 w-8 place-items-center rounded-full" style={{ background: "rgba(0,57,166,.1)", color: "var(--mta-2)" }}><ScIcon name={info.scenario.icon} size={16} /></span>
          <div className="min-w-0 flex-1"><div className="font-semibold">{info.scenario.title}</div><div className="text-xs muted">{info.scenario.category}{info.live_used ? " · using live MTA data" : ""}</div></div>
          <div className="flex items-center gap-1.5" title="Customer questions (max 5)">
            {Array.from({ length: info.max_questions }).map((_, i) => <span key={i} className="h-2 w-6 rounded-full" style={{ background: i < q ? "var(--mta)" : "var(--panel-2)" }} />)}
          </div>
          <button className="btn btn-soft" disabled={scoring || !!score} onClick={endNow}><Flag size={14} />End & score</button>
        </div>

        <div className="mt-4 flex flex-col items-center">
          <Avatar name={p.name} initials={p.initials} level={conv.level} speaking={speaking} size={96} />
          <div className="-mt-2 text-lg font-semibold">{p.name}</div>
          <div className="text-xs muted">{p.age} · {p.mood.replace("_", " ")}{p.language !== "English" ? ` · speaks ${p.language}` : ""}</div>
        </div>

        <div className="mt-4 flex-1 space-y-3 overflow-auto px-1 pb-4">
          {conv.turns.map((t, i) => t.role === "agent" ? (
            <div key={i} className="flex justify-end fade-in"><div className="max-w-[78%] rounded-3xl rounded-br-lg px-4 py-2.5 text-[15px] text-white" style={{ background: "var(--mta)" }}>{t.text}</div></div>
          ) : (
            <div key={i} className="flex items-end gap-2 fade-in">
              <div className="max-w-[78%] rounded-3xl rounded-bl-lg px-4 py-2.5 text-[15px]" style={{ background: "var(--panel)", border: "1px solid var(--line)" }}>{t.text}</div>
              {t.audio && <button className="muted hover:opacity-70" onClick={() => conv.replay(t)} title="Replay"><Volume2 size={14} /></button>}
            </div>
          ))}
          {conv.phase === "thinking" && <div className="dots px-4 text-xl muted"><span>•</span><span>•</span><span>•</span></div>}
          {conv.error && <div className="text-sm text-[color:var(--bad)]">{conv.error}</div>}
          <div ref={bottom} />
        </div>

        <div className="pb-2">
          {scoring ? <div className="panel flex items-center justify-center gap-3 py-5 text-sm"><span className="dots text-xl"><span>•</span><span>•</span><span>•</span></span>Reviewing your conversation…</div>
            : score ? <div className="panel flex items-center justify-center gap-3 py-4"><span>Score: <b>{score.score}/5 · {score.label}</b></span>
              <button className="btn btn-soft" onClick={() => setScore({ ...score })}>View review</button><button className="btn btn-blue" onClick={() => onNext()}>Next customer</button></div>
            : <Composer phase={conv.phase} micLevel={conv.micLevel} onMic={conv.toggleMic} onSend={conv.send} handsFree={settings.hands_free} />}
        </div>
      </div>
      {settings.show_station_panel && <div className="hidden w-80 shrink-0 overflow-auto pb-6 lg:block"><StationPanel initial={info.station} showRef={settings.show_reference} /></div>}
      {score && <ScoreModal score={score} onClose={() => setScore(null)} onRetry={() => onNext(info.scenario.id)} onNew={() => onNext()} />}
    </div>
  );
}
