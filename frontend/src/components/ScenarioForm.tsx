import { useState } from "react";
import { Trash2, X } from "lucide-react";
import { api, type J } from "../api";

export default function ScenarioForm({ initial, onClose, onSaved }: { initial: J; onClose: () => void; onSaved: () => void }) {
  const [f, setF] = useState<J>({ title: "", category: "", opener: "", situation: "", goal: "", emergency: false, ...initial, steps: (initial.steps || []).join("\n") });
  const [err, setErr] = useState("");
  const set = (k: string, v: unknown) => setF({ ...f, [k]: v });
  const field = (k: string, label: string, placeholder: string, rows = 1) => (
    <label className="block text-sm"><span className="font-medium">{label}</span>
      {rows > 1 ? <textarea className="input mt-1" rows={rows} placeholder={placeholder} value={f[k]} onChange={(e) => set(k, e.target.value)} />
        : <input className="input mt-1" placeholder={placeholder} value={f[k]} onChange={(e) => set(k, e.target.value)} />}</label>);
  const save = () => api.post("/api/scenarios", { ...f, steps: f.steps.split("\n") }).then(onSaved).catch((e) => setErr(e.message));
  const remove = () => fetch(`/api/scenarios/${f.id}`, { method: "DELETE" }).then(onSaved);
  return (
    <div className="fixed inset-0 z-50 grid place-items-center p-4 backdrop fade-in" onClick={onClose}>
      <div className="panel max-h-[92vh] w-full max-w-xl space-y-3 overflow-auto p-6" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center"><h2 className="flex-1 text-xl font-semibold">{f.id ? "Edit scenario" : "Add a scenario"}</h2><button className="btn btn-soft !p-2" onClick={onClose}><X size={16} /></button></div>
        {field("title", "Title", "Lost wallet at the booth")}
        {field("category", "Category (optional)", "Lost item")}
        {field("opener", "Customer's first line", "I think I left my wallet on the counter.")}
        {field("situation", "What really happened (hidden from the trainee)", "You left a brown wallet at the booth about ten minutes ago…", 3)}
        {field("goal", "What the customer wants (optional)", "Get the wallet back.")}
        {field("steps", "Correct steps, one per line. Start safety-critical ones with !", "Ask what the wallet looks like\nCheck with the other agent\nExplain lost and found", 5)}
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.emergency} onChange={(e) => set("emergency", e.target.checked)} />This is an emergency</label>
        {err && <div className="text-sm text-[color:var(--bad)]">{err}</div>}
        <div className="flex gap-2">
          {f.id && <button className="btn btn-soft" onClick={remove}><Trash2 size={14} />Delete</button>}
          <button className="btn btn-blue ml-auto" onClick={save}>Save scenario</button>
        </div>
      </div>
    </div>
  );
}
