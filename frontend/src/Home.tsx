import { useMemo, useState } from "react";
import { Pencil, Plus, Shuffle } from "lucide-react";
import type { J } from "./api";
import { ScIcon } from "./components/Icons";

const GROUPS: [string, (c: string, s: J) => boolean][] = [
  ["All", () => true], ["Emergencies", (_c, s) => s.emergency],
  ["Fares & OMNY", (c) => /fare|omny|customer service/i.test(c)], ["Accessibility", (c) => /access|language/i.test(c)],
  ["Lost & found", (c) => /lost/i.test(c)], ["Routes & delays", (c) => /route|disruption|timing/i.test(c)],
  ["Conduct & safety", (c) => /conduct|harass|hazard|assault|social/i.test(c)],
  ["My scenarios", (_c, s) => s.custom],
];

export default function Home({ scenarios, onStart, live, onEdit }: { scenarios: J[]; onStart: (id?: string) => void; live: J | null; onEdit: (s: J) => void }) {
  const [g, setG] = useState("All");
  const list = useMemo(() => scenarios.filter((s) => GROUPS.find(([n]) => n === g)![1](s.category, s)), [g, scenarios]);
  return (
    <div className="mx-auto max-w-6xl px-6 pb-16 pt-8 fade-in">
      <div className="flex flex-wrap items-end gap-4">
        <div className="flex-1">
          <h1 className="text-[34px] font-semibold tracking-tight">Who's at your booth today?</h1>
          <p className="mt-1 muted">Pick a situation. A New Yorker walks up and talks to you. Just talk. Afterwards you get coaching on what to say better.</p>
        </div>
        <button className="btn btn-soft !px-5 !py-3 text-[15px]" onClick={() => onEdit({})}><Plus size={16} />Add scenario</button>
        <button className="btn btn-blue !px-5 !py-3 text-[15px]" onClick={() => onStart()}><Shuffle size={16} />Random customer</button>
      </div>
      {live && live.alert_count > 0 && (
        <div className="mt-5 panel flex items-center gap-3 px-4 py-3 text-sm">
          <span className="h-2 w-2 shrink-0 animate-pulse rounded-full bg-[color:var(--good)]" />
          <span className="muted">Live right now:</span>
          <span className="truncate">{live.alert_count} service alerts · {live.elevator_outages} elevators out — scenarios marked LIVE use this real data.</span>
        </div>
      )}
      <div className="mt-6 flex gap-2 overflow-x-auto pb-1">
        {GROUPS.map(([n]) => <button key={n} className={`chip ${g === n ? "on" : ""}`} onClick={() => setG(n)}>{n}</button>)}
      </div>
      <div className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {list.map((s) => (
          <div key={s.id} className="relative grid">
          {s.custom && <button className="btn btn-soft absolute bottom-3 right-3 z-10 !p-2" title="Edit" onClick={() => onEdit(s)}><Pencil size={13} /></button>}
          <button onClick={() => onStart(s.id)} className="panel card p-5 text-left">
            <div className="flex items-center gap-2.5">
              <span className="grid h-8 w-8 place-items-center rounded-full" style={{ background: s.emergency ? "rgba(215,0,21,.1)" : "rgba(0,57,166,.1)",
                color: s.emergency ? "var(--bad)" : "var(--mta-2)" }}><ScIcon name={s.icon} size={16} /></span>
              <span className="text-[16px] font-semibold">{s.title}</span>
              {s.live && <span className="ml-auto rounded-full px-2 py-0.5 text-[10px] font-semibold text-white" style={{ background: "var(--good)" }}>LIVE</span>}
            </div>
            <p className="mt-3 line-clamp-2 text-[15px] leading-snug muted">{s.opener.replace(/\{line\}/g, "the train")}</p>
            <div className="mt-3 text-[11px] uppercase tracking-wider muted">{s.category}</div>
          </button>
          </div>
        ))}
      </div>
    </div>
  );
}
