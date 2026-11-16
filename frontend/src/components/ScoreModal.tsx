import { useEffect, useState } from "react";
import confetti from "canvas-confetti";
import { Check, ExternalLink, Minus, RotateCcw, Shuffle, X } from "lucide-react";
import type { J } from "../api";

const COLOR = (p: number) => (p >= 85 ? "#1a8f3c" : p >= 70 ? "#0039A6" : p >= 55 ? "#b26b00" : "#d70015");
const SUBS: [string, string][] = [["understanding", "Understanding"], ["accuracy", "Accuracy"], ["empathy", "Empathy"],
  ["clarity", "Clarity"], ["resolution", "Resolution"]];

export default function ScoreModal({ score, onClose, onRetry, onNew }: { score: J; onClose: () => void; onRetry: () => void; onNew: () => void }) {
  const [p, setP] = useState(0);
  const color = COLOR(score.percent);
  useEffect(() => {
    let v = 0; const id = setInterval(() => { v += 2; setP(Math.min(v, score.percent)); if (v >= score.percent) clearInterval(id); }, 14);
    if (score.score >= 4) setTimeout(() => confetti({ particleCount: score.score === 5 ? 160 : 90, spread: 75, origin: { y: 0.35 },
      colors: ["#0039A6", "#FF6319", "#00933C", "#FCCC0A", "#EE352E", "#B933AD"] }), 500);
    return () => clearInterval(id);
  }, [score]);
  const R = 54, C = 2 * Math.PI * R;
  return (
    <div className="fixed inset-0 z-50 grid place-items-center backdrop p-4 fade-in" onClick={onClose}>
      <div className="panel pop max-h-[92vh] w-full max-w-2xl overflow-auto p-6 shadow-2xl" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start gap-5">
          <div className="relative h-32 w-32 shrink-0">
            <svg viewBox="0 0 128 128" className="h-32 w-32 -rotate-90">
              <circle cx="64" cy="64" r={R} fill="none" stroke="var(--panel-2)" strokeWidth="10" />
              <circle cx="64" cy="64" r={R} fill="none" stroke={color} strokeWidth="10" strokeLinecap="round"
                strokeDasharray={C} strokeDashoffset={C * (1 - p / 100)} />
            </svg>
            <div className="absolute inset-0 grid place-items-center text-center">
              <div><div className="text-4xl font-bold tabular-nums" style={{ color }}>{score.score}<span className="text-lg muted">/5</span></div>
                <div className="text-xs muted tabular-nums">{p}%</div></div>
            </div>
          </div>
          <div className="min-w-0 flex-1">
            <div className="text-[11px] font-semibold uppercase tracking-wider muted">Conversation review</div>
            <div className="text-2xl font-semibold" style={{ color }}>{score.label}</div>
            <div className="mt-1 text-sm leading-relaxed">{score.summary}</div>
            {score.critical_fail && <div className="mt-2 rounded-xl bg-[color:var(--bad)]/10 px-3 py-2 text-xs font-medium text-[color:var(--bad)]">A safety-critical step was missed — scored as Poor.</div>}
            <div className="mt-2 text-xs muted">Customer: {score.persona?.name}, {score.persona?.age} · {score.persona?.background} · outcome: {score.outcome}</div>
          </div>
          <button className="btn btn-soft !p-2" onClick={onClose}><X size={16} /></button>
        </div>

        <div className="mt-5 grid grid-cols-5 gap-2">
          {SUBS.map(([k, label]) => (
            <div key={k} className="rounded-xl p-2" style={{ background: "var(--panel-2)" }}>
              <div className="text-[10px] muted">{label}</div>
              <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-black/10"><div className="h-full rounded-full transition-all duration-700"
                style={{ width: `${(score.subscores[k] / 5) * 100}%`, background: COLOR(score.subscores[k] * 20) }} /></div>
              <div className="mt-1 text-xs font-semibold">{score.subscores[k]}/5</div>
            </div>
          ))}
        </div>

        <div className="mt-5 grid gap-4 md:grid-cols-2">
          {score.fell_short?.length > 0 && <div><div className="mb-1 text-sm font-semibold">Where it fell short</div>
            <ul className="space-y-1 text-[13px]">{score.fell_short.map((s: string, i: number) => <li key={i} className="flex gap-2"><X size={14} className="mt-0.5 shrink-0 text-[color:var(--bad)]" />{s}</li>)}</ul></div>}
          {score.improve?.length > 0 && <div><div className="mb-1 text-sm font-semibold">Do this next time</div>
            <ul className="space-y-1 text-[13px]">{score.improve.map((s: string, i: number) => <li key={i} className="flex gap-2"><Check size={14} className="mt-0.5 shrink-0 text-[color:var(--good)]" />{s}</li>)}</ul></div>}
        </div>
        {score.ideal_line && <div className="mt-4 rounded-2xl p-3 text-sm" style={{ background: "var(--panel-2)" }}><span className="muted text-xs">Try saying: </span>“{score.ideal_line}”</div>}

        <details className="mt-4 text-[13px]">
          <summary className="cursor-pointer font-medium">Checklist ({score.checklist.filter((c: J) => c.status === "met").length}/{score.checklist.length} met) & what the customer needed</summary>
          <div className="mt-2 text-xs muted">{score.situation}</div>
          <ul className="mt-2 space-y-1.5">{score.checklist.map((c: J) => (
            <li key={c.id} className="flex gap-2">
              {c.status === "met" ? <Check size={14} className="mt-0.5 shrink-0 text-[color:var(--good)]" /> : c.status === "partial" ? <Minus size={14} className="mt-0.5 shrink-0 text-[color:var(--warn)]" /> : <X size={14} className="mt-0.5 shrink-0 text-[color:var(--bad)]" />}
              <div>{c.text}{c.critical && <span className="ml-1 text-[10px] font-semibold text-[color:var(--bad)]">SAFETY</span>}{c.evidence && <div className="text-[11px] muted">“{c.evidence}”</div>}</div>
            </li>))}</ul>
        </details>
        {score.links?.length > 0 && <div className="mt-4 flex flex-wrap gap-2">{score.links.map((l: J) => (
          <a key={l.url} href={l.url} target="_blank" rel="noreferrer" className="chip inline-flex items-center gap-1 hover:underline">{l.label}<ExternalLink size={11} /></a>))}</div>}
        <div className="mt-6 flex justify-end gap-2">
          <button className="btn btn-soft" onClick={onRetry}><RotateCcw size={14} />Same scenario, new customer</button>
          <button className="btn btn-blue" onClick={onNew}><Shuffle size={14} />Next scenario</button>
        </div>
        <div className="mt-3 text-[10px] muted">Scored by {score.judge_model} against a scenario checklist. AI scoring can err — use as coaching, not certification.</div>
      </div>
    </div>
  );
}
