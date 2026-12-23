import { useEffect, useState } from "react";
import { Settings as Cog, TrainFront } from "lucide-react";
import { api, type J } from "./api";
import Home from "./Home";
import Session from "./Session";
import Settings from "./components/Settings";
import ScenarioForm from "./components/ScenarioForm";

export default function App() {
  const [meta, setMeta] = useState<J | null>(null);
  const [live, setLive] = useState<J | null>(null);
  const [view, setView] = useState<{ kind: "home" | "session"; id?: string; key: number }>({ kind: "home", key: 0 });
  const [showSettings, setShowSettings] = useState(false);
  const [editing, setEditing] = useState<J | null>(null);
  const load = () => api.get("/api/meta").then(setMeta);
  useEffect(() => {
    load();
    const t = () => api.get("/api/live/summary").then(setLive).catch(() => {});
    t(); const id = setInterval(t, 45000); return () => clearInterval(id);
  }, []);
  if (!meta) return <div className="grid h-full place-items-center muted">Starting…</div>;
  const home = () => setView({ kind: "home", key: Date.now() });
  return (
    <div className="flex h-full flex-col">
      <header className="sticky top-0 z-30 flex items-center gap-4 border-b px-6 py-3 hair" style={{ background: "var(--bg)" }}>
        <button className="flex items-center gap-2.5" onClick={home}>
          <span className="grid h-8 w-8 place-items-center rounded-full text-white" style={{ background: "var(--mta)" }}><TrainFront size={17} /></span>
          <span className="text-[15px] font-semibold">Station Agent Trainer</span>
        </button>
        {live && <span className="ml-auto flex items-center gap-1.5 text-xs muted"><span className={`h-2 w-2 rounded-full ${live.status?.ok ? "bg-[color:var(--good)]" : "bg-gray-400"}`} />{live.status?.ok ? "Live MTA" : "Live data offline"}</span>}
        <button className={`btn btn-soft !p-2 ${live ? "" : "ml-auto"}`} title="Settings" onClick={() => setShowSettings(true)}><Cog size={16} /></button>
      </header>
      <main className="min-h-0 flex-1 overflow-auto">
        {view.kind === "home" ? <Home scenarios={meta.scenarios} onStart={(id) => setView({ kind: "session", id, key: Date.now() })} live={live} onEdit={setEditing} />
          : <Session key={view.key} scenarioId={view.id} settings={meta.settings} onExit={home} onNext={(id) => setView({ kind: "session", id, key: Date.now() })} />}
      </main>
      {showSettings && <Settings meta={meta} onClose={() => setShowSettings(false)} onSaved={(s) => setMeta({ ...meta, settings: s })} />}
      {editing && <ScenarioForm initial={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); load(); }} />}
    </div>
  );
}
