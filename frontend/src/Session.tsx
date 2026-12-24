import { useEffect, useRef, useState } from "react";
import { Check, ChevronLeft, Circle, LoaderCircle, Mic, Square } from "lucide-react";
import { api, type J } from "./api";
import { useConversation } from "./useConversation";
import { Avatar, BoothButton, Status } from "./components/Voice";
import StationPanel from "./components/StationPanel";
import Review from "./components/Review";
import { ScIcon } from "./components/Icons";

export default function Session({ scenarioId, hosted, settings, onExit, onNext }: { scenarioId?: string; hosted: boolean; settings: J; onExit: () => void; onNext: (id?: string) => void }) {
  const [info, setInfo] = useState<J | null>(null);
  const [review, setReview] = useState<J | null>(null);
  const [reviewing, setReviewing] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [typed, setTyped] = useState("");
  const [waitSeconds, setWaitSeconds] = useState(0);
  const bottom = useRef<HTMLDivElement>(null);
  const conv = useConversation(settings, doReview, hosted);
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return; started.current = true;
    api.post("/api/session/start", { scenario_id: scenarioId }).then((r) => { setInfo(r); conv.begin(r.session_id, r.turn, r.steps); })
      .catch((e) => setErr(String(e)));
  }, []);
  useEffect(() => {
    if (!hosted || info || err) return;
    const startedAt = Date.now();
    const timer = setInterval(() => setWaitSeconds(Math.floor((Date.now() - startedAt) / 1000)), 1000);
    return () => clearInterval(timer);
  }, [hosted, info, err]);
  useEffect(() => { bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [conv.turns, conv.phase]);

  async function doReview() {
    setReviewing(true);
    try { setReview(await api.post(`/api/session/${conv.sid.current}/review`)); } catch (e) { setErr(String(e)); }
    setReviewing(false);
  }

  if (err) return <div className="p-10 text-center"><div className="text-[color:var(--bad)]">{err}</div><button className="btn btn-soft mt-4" onClick={onExit}>Back</button></div>;
  if (review) return <Review review={review} onAgain={() => onNext(info?.scenario.id)} onNext={() => onNext()} onHome={onExit} />;
  if (!info) return (
    <div className="grid min-h-full place-items-center px-6 py-10">
      <section className="panel w-full max-w-sm p-7 text-center">
        <LoaderCircle size={30} className="mx-auto mb-4 animate-spin text-[color:var(--mta)]" aria-hidden="true" />
        <h1 className="text-xl font-semibold" role="status">{hosted ? "Getting your practice session ready" : "Starting session"}</h1>
        {hosted && <>
          <p className="mt-2 text-sm leading-relaxed muted">The GPU starts on demand. Your customer will speak when the model is ready.</p>
          <p className="mt-4 text-xs tabular-nums muted">{waitSeconds} s elapsed</p>
        </>}
        <button className="btn btn-soft mt-5" onClick={onExit}>Back to scenarios</button>
      </section>
    </div>
  );

  const p = info.persona, done = conv.steps.filter((x) => x.done).length;
  const side = settings.show_steps || settings.show_station_panel;
  return (
    <div className="mx-auto flex h-full max-w-7xl gap-6 px-6 py-4">
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex items-center gap-3">
          <button className="btn btn-soft !p-2" title="Back" onClick={onExit}><ChevronLeft size={16} /></button>
          <span className="grid h-8 w-8 place-items-center rounded-full" style={{ background: "rgba(0,57,166,.1)", color: "var(--mta-2)" }}><ScIcon name={info.scenario.icon} size={16} /></span>
          <div className="min-w-0 flex-1"><div className="truncate font-semibold">{info.scenario.title}</div><div className="text-xs muted">{info.scenario.category}{info.live_used ? " · live MTA data" : ""}</div></div>
          <button className="btn btn-red" disabled={reviewing} onClick={conv.end}><Square size={12} fill="currentColor" />End conversation</button>
        </div>

        <div className="mt-2 flex items-center justify-center gap-3">
          <Avatar name={p.name} initials={p.initials} level={conv.level} speaking={conv.phase === "speaking"} size={64} />
          <div><div className="text-lg font-semibold">{p.name}</div><div className="text-xs muted">{p.age} · {p.mood.replace("_", " ")}{p.language !== "English" ? ` · speaks ${p.language}` : ""}</div></div>
        </div>

        <div className="mt-2 flex-1 space-y-3 overflow-auto px-1 pb-4">
          {conv.turns.map((t, i) => <div key={i} className={`flex fade-in ${t.role === "agent" ? "justify-end" : ""}`}>
            <div className={`max-w-[78%] rounded-3xl px-4 py-2.5 text-[15px] ${t.role === "agent" ? "rounded-br-lg text-white" : "panel rounded-bl-lg"}`}
              style={t.role === "agent" ? { background: "var(--mta)" } : undefined}>{t.text}</div></div>)}
          {conv.error && <div className="text-sm text-[color:var(--bad)]">{conv.error}</div>}
          <div ref={bottom} />
        </div>

        <div className="pb-2">
          {reviewing ? <div className="panel flex items-center justify-center gap-3 py-5 text-sm"><span className="dots text-xl"><span>•</span><span>•</span><span>•</span></span>Preparing your coaching notes…</div>
            : conv.micError ? (
              <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); conv.send(typed); setTyped(""); }}>
                <input className="input" placeholder="Microphone blocked — allow it in the browser, or type here and press Return" value={typed} onChange={(e) => setTyped(e.target.value)} />
              </form>)
            : settings.talk_mode === "hold" ? <BoothButton phase={conv.phase} level={conv.micLevel} onHold={conv.hold} />
            : <Status phase={conv.phase} level={conv.micLevel} onSend={hosted ? conv.sendNow : undefined} icon={<Mic size={16} />} />}
        </div>
      </div>
      {side && <div className="hidden w-80 shrink-0 space-y-3 overflow-auto pb-6 lg:block">
        {settings.show_steps && <div className="panel p-4">
          <div className="mb-2 text-[11px] font-semibold uppercase tracking-wider muted">Correct steps · {done}/{conv.steps.length}</div>
          <ul className="space-y-1.5 text-[13px]">{conv.steps.map((x) => <li key={x.id} className="flex gap-2">
            {x.done ? <Check size={14} className="mt-0.5 shrink-0 text-[color:var(--good)]" /> : <Circle size={14} className="mt-0.5 shrink-0 muted" />}
            <span className={x.done ? "muted" : ""}>{x.text}</span></li>)}</ul>
        </div>}
        {settings.show_station_panel && <StationPanel initial={info.station} showRef={settings.show_reference} />}
      </div>}
    </div>
  );
}
