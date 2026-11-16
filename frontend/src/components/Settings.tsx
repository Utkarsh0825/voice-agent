import { useState } from "react";
import { Play, X } from "lucide-react";
import { api, type J } from "../api";

function Row({ title, hint, children }: { title: string; hint?: string; children: React.ReactNode }) {
  return <div className="flex items-center gap-4 py-3 border-b hair last:border-0"><div className="flex-1"><div className="text-[15px]">{title}</div>
    {hint && <div className="text-xs muted">{hint}</div>}</div>{children}</div>;
}
function Toggle({ on, set }: { on: boolean; set: (v: boolean) => void }) {
  return <button className={`toggle ${on ? "on" : ""}`} onClick={() => set(!on)} />;
}

export default function Settings({ meta, onClose, onSaved }: { meta: J; onClose: () => void; onSaved: (s: J) => void }) {
  const [s, setS] = useState<J>(meta.settings);
  const [busy, setBusy] = useState<string | null>(null);
  const save = async (patch: J) => {
    const next = { ...s, ...patch }; setS(next);
    if ("chat_model" in patch || "judge_model" in patch) setBusy("Loading model…");
    try { const r = await api.patch("/api/settings", patch); onSaved(r.settings); } catch (e) { alert(String(e)); }
    setBusy(null);
  };
  const preview = async () => {
    const r = await fetch("/api/tts/preview", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ voice: s.open_voice, text: `Hey, I'm ${s.open_name}. Nice to meet you!` }) });
    new Audio(URL.createObjectURL(await r.blob())).play();
  };
  return (
    <div className="fixed inset-0 z-40 flex justify-end backdrop fade-in" onClick={onClose}>
      <div className="h-full w-full max-w-md overflow-auto p-5" style={{ background: "var(--bg)" }} onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-center"><h2 className="flex-1 text-xl font-semibold">Settings</h2><button className="btn btn-soft !p-2" onClick={onClose}><X size={16} /></button></div>
        {busy && <div className="mb-3 rounded-xl px-3 py-2 text-sm" style={{ background: "var(--panel-2)" }}>{busy}</div>}
        <div className="panel px-4 mb-4">
          <Row title="NYCT guardrails" hint={s.guardrails ? "On: the bot is a NYC Subway customer only (training + scoring)" : "Off: free conversation on any topic, no scoring"}>
            <Toggle on={s.guardrails} set={(v) => save({ guardrails: v })} /></Row>
          <Row title="Customer difficulty" hint="How tough the New Yorker is">
            <select className="input !w-auto !py-1.5" value={s.difficulty} onChange={(e) => save({ difficulty: e.target.value })}>
              <option value="easy">Easy</option><option value="normal">Realistic</option><option value="hard">Tough NYC</option></select></Row>
          <Row title="Show station panel" hint="Live countdown clock, alerts and elevator status"><Toggle on={s.show_station_panel} set={(v) => save({ show_station_panel: v })} /></Row>
          <Row title="Show quick-reference card" hint="Fares and key numbers (training aid)"><Toggle on={s.show_reference} set={(v) => save({ show_reference: v })} /></Row>
        </div>
        <div className="panel px-4 mb-4">
          <Row title="Voice" hint="Natural neural voices (Kokoro), different per customer"><Toggle on={s.voice} set={(v) => save({ voice: v })} /></Row>
          <Row title="Hands-free" hint="Mic opens automatically after the customer speaks"><Toggle on={s.hands_free} set={(v) => save({ hands_free: v })} /></Row>
        </div>
        <div className="panel px-4 mb-4">
          <Row title="Conversation model" hint="Plays the customer / chats with you">
            <select className="input !w-44 !py-1.5" value={s.chat_model} onChange={(e) => save({ chat_model: e.target.value })}>
              {meta.models.map((m: J) => <option key={m.id} value={m.id}>{m.label}</option>)}</select></Row>
          <Row title="Scoring model" hint="Evaluates the Station Agent">
            <select className="input !w-44 !py-1.5" value={s.judge_model} onChange={(e) => save({ judge_model: e.target.value })}>
              {meta.models.map((m: J) => <option key={m.id} value={m.id}>{m.label}</option>)}</select></Row>
        </div>
        <div className="panel px-4 mb-4">
          <Row title="Open-chat companion name"><input className="input !w-32 !py-1.5" defaultValue={s.open_name} onBlur={(e) => save({ open_name: e.target.value || "Ava" })} /></Row>
          <Row title="Open-chat voice">
            <select className="input !w-32 !py-1.5" value={s.open_voice} onChange={(e) => save({ open_voice: e.target.value })}>
              {meta.voices.map((v: string) => <option key={v}>{v}</option>)}</select>
            <button className="btn btn-soft !p-2" onClick={preview}><Play size={14} /></button></Row>
        </div>
        <div className="text-xs muted leading-relaxed">
          Everything runs on this Mac: MLX language models, Kokoro voices ({meta.tts_engine}), whisper.cpp speech recognition ({meta.stt?.model}).
          Only live MTA status feeds come from the internet.
        </div>
      </div>
    </div>
  );
}
