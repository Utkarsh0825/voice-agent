import { useEffect, useState } from "react";
import { History as HistoryIcon, Settings as Cog, TrainFront } from "lucide-react";
import { api, type J } from "./api";
import Home from "./Home";
import Session from "./Session";
import OpenChat from "./OpenChat";
import Settings from "./components/Settings";

export default function App() {
  const [meta, setMeta] = useState<J | null>(null);
  const [live, setLive] = useState<J | null>(null);
  const [view, setView] = useState<{ kind: "home" | "session"; id?: string; key: number }>({ kind: "home", key: 0 });
  const [showSettings, setShowSettings] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [history, setHistory] = useState<J[]>([]);
  useEffect(() => {
    api.get("/api/meta").then(setMeta);
    const t = () => api.get("/api/live/summary").then(setLive).catch(() => {});
    t(); const id = setInterval(t, 60000); return () => clearInterval(id);
  }, []);
  if (!meta) return <div className="grid h-full place-items-center muted">Starting…</div>;
  const s = meta.settings;
  const setGuard = (v: boolean) => api.patch("/api/settings", { guardrails: v }).then((r) => { setMeta({ ...meta, settings: r.settings }); setView({ kind: "home", key: Date.now() }); });
  const start = (id?: string) => setView({ kind: "session", id, key: Date.now() });
  const avg = history.length ? (history.reduce((a, h) => a + h.percent, 0) / history.length).toFixed(0) : null;

  return (
    <div className="flex h-full flex-col">
      <header className="sticky top-0 z-30 flex items-center gap-4 border-b hair px-6 py-3" style={{ background: "color-mix(in srgb, var(--bg) 82%, transparent)", backdropFilter: "saturate(180%) blur(20px)" }}>
        <button className="flex items-center gap-2.5" onClick={() => setView({ kind: "home", key: Date.now() })}>
          <span className="grid h-8 w-8 place-items-center rounded-full text-white" style={{ background: "var(--mta)" }}><TrainFront size={17} /></span>
          <span className="text-[15px] font-semibold">Station Agent Trainer</span>
        </button>
        <div className="mx-auto flex rounded-full p-1 text-sm" style={{ background: "var(--panel-2)" }}>
          <button className={`rounded-full px-4 py-1.5 transition ${s.guardrails ? "bg-[color:var(--panel)] shadow-sm font-medium" : "muted"}`} onClick={() => setGuard(true)}>Training</button>
          <button className={`rounded-full px-4 py-1.5 transition ${!s.guardrails ? "bg-[color:var(--panel)] shadow-sm font-medium" : "muted"}`} onClick={() => setGuard(false)}>Open chat</button>
        </div>
        {live && <span className="hidden items-center gap-1.5 text-xs muted md:flex"><span className={`h-2 w-2 rounded-full ${live.status?.ok ? "bg-[color:var(--good)]" : "bg-gray-400"}`} />{live.status?.ok ? "Live MTA" : "Live data offline"}</span>}
        <button className="btn btn-soft !p-2" title="History" onClick={() => { api.get("/api/history").then((r) => setHistory(r.sessions)); setShowHistory(true); }}><HistoryIcon size={16} /></button>
        <button className="btn btn-soft !p-2" title="Settings" onClick={() => setShowSettings(true)}><Cog size={16} /></button>
      </header>
      <main className="min-h-0 flex-1 overflow-auto">
        {!s.guardrails ? <OpenChat key={view.key} settings={s} meta={meta} />
          : view.kind === "home" ? <Home scenarios={meta.scenarios} onStart={start} live={live} />
          : <Session key={view.key} scenarioId={view.id} settings={s} onExit={() => setView({ kind: "home", key: Date.now() })} onNext={start} />}
      </main>
      {showSettings && <Settings meta={meta} onClose={() => setShowSettings(false)} onSaved={(ns) => setMeta({ ...meta, settings: ns })} />}
      {showHistory && (
        <div className="fixed inset-0 z-40 flex justify-end backdrop fade-in" onClick={() => setShowHistory(false)}>
          <div className="h-full w-full max-w-md overflow-auto p-5" style={{ background: "var(--bg)" }} onClick={(e) => e.stopPropagation()}>
            <h2 className="text-xl font-semibold">Your sessions</h2>
            {avg && <div className="mt-1 text-sm muted">{history.length} sessions · average {avg}%</div>}
            <div className="mt-4 space-y-2">{history.map((h) => (
              <div key={h.id} className="panel flex items-center gap-3 p-3">
                <div className="grid h-10 w-10 place-items-center rounded-full text-sm font-bold text-white" style={{ background: h.percent >= 85 ? "#1a8f3c" : h.percent >= 70 ? "#0039A6" : h.percent >= 55 ? "#b26b00" : "#d70015" }}>{h.score}</div>
                <div className="min-w-0 flex-1"><div className="truncate font-medium">{h.title}</div><div className="text-xs muted">{h.persona} · {h.label} · {h.percent}% · {new Date(h.ended * 1000).toLocaleString()}</div></div>
              </div>))}
              {!history.length && <div className="text-sm muted">No scored sessions yet.</div>}</div>
          </div>
        </div>
      )}
    </div>
  );
}
