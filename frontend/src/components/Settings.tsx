import { useState, type ReactNode } from "react";
import { X } from "lucide-react";
import { api, type J } from "../api";

function Row({ title, hint, children }: { title: string; hint?: string; children: ReactNode }) {
  return <div className="flex items-center gap-4 border-b py-3 hair last:border-0"><div className="flex-1"><div className="text-[15px]">{title}</div>
    {hint && <div className="text-xs muted">{hint}</div>}</div>{children}</div>;
}

export default function Settings({ meta, onClose, onSaved }: { meta: J; onClose: () => void; onSaved: (s: J) => void }) {
  const [s, setS] = useState<J>(meta.settings);
  const [busy, setBusy] = useState(false);
  const save = async (patch: J) => {
    setS({ ...s, ...patch }); setBusy("model" in patch);
    try { onSaved((await api.patch("/api/settings", patch)).settings); } catch (e) { alert(String(e)); }
    setBusy(false);
  };
  const pick = (k: string, options: [string | number, string][]) => (
    <select className="input !w-44 !py-1.5" value={s[k]} onChange={(e) => save({ [k]: typeof s[k] === "number" ? Number(e.target.value) : e.target.value })}>
      {options.map(([v, label]) => <option key={v} value={v}>{label}</option>)}</select>);
  const toggle = (k: string) => <button className={`toggle ${s[k] ? "on" : ""}`} onClick={() => save({ [k]: !s[k] })} />;
  return (
    <div className="fixed inset-0 z-40 flex justify-end backdrop fade-in" onClick={onClose}>
      <div className="h-full w-full max-w-md overflow-auto p-5" style={{ background: "var(--bg)" }} onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-center"><h2 className="flex-1 text-xl font-semibold">Settings</h2><button className="btn btn-soft !p-2" onClick={onClose}><X size={16} /></button></div>
        {busy && <div className="mb-3 rounded-xl px-3 py-2 text-sm" style={{ background: "var(--panel-2)" }}>Loading model…</div>}
        <div className="panel mb-4 px-4">
          <Row title="Microphone" hint="Hands-free listens by itself. Booth button: hold to talk, like on shift.">{pick("talk_mode", [["auto", "Hands-free"], ["hold", "Booth button"]])}</Row>
          {s.talk_mode === "hold" && <Row title="Booth speaker" hint="Hear yourself amplified while holding (headphones avoid feedback)">{toggle("booth_monitor")}</Row>}
          {s.talk_mode === "auto" && <Row title="Pause that ends your turn" hint="Shorter is snappier; longer lets you think">{pick("pause_ms", [[600, "Short"], [900, "Normal"], [1500, "Long"]])}</Row>}
        </div>
        <div className="panel mb-4 px-4">
          <Row title="Customer difficulty">{pick("difficulty", [["easy", "Easy"], ["normal", "Realistic"], ["hard", "Tough NYC"]])}</Row>
          <Row title="Longest conversation" hint="It ends sooner once resolved or if it stops moving">{pick("length", [["short", "8 replies · 4 min"], ["normal", "12 replies · 6 min"], ["long", "18 replies · 9 min"]])}</Row>
          <Row title="Customer speaking speed">{pick("voice_speed", [[0.9, "Slower"], [1, "Normal"], [1.15, "Faster"]])}</Row>
          <Row title="Show correct steps live" hint="A checklist that ticks while you talk">{toggle("show_steps")}</Row>
          <Row title="Show station panel">{toggle("show_station_panel")}</Row>
          <Row title="Show quick reference">{toggle("show_reference")}</Row>
        </div>
        <div className="panel mb-4 px-4">
          <Row title="Model">{pick("model", meta.models.map((m: J) => [m.id, m.id.startsWith("Qwen") ? "Qwen3 4B (best)" : "Llama 3.2 3B (fast)"]))}</Row>
        </div>
        <div className="text-xs leading-relaxed muted">
          {meta.runtime === "modal"
            ? "This trainer sends microphone audio to its Modal backend for transcription. Conversations are kept in memory for the session."
            : "The trainer runs on this Mac. Conversations are kept in memory and disappear when the app closes. Only live MTA feeds use the internet."}
        </div>
      </div>
    </div>
  );
}
