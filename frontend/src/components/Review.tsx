import { Check, ExternalLink, Home, RotateCcw, Shuffle, X } from "lucide-react";
import type { J } from "../api";

const OUTCOME: Record<string, string> = { resolved: "Customer left with a solution", no_progress: "Customer gave up — the conversation stopped moving forward",
  time_limit: "Closed at the time limit before it was resolved", agent_closed: "You closed it before it was resolved", agent_ended: "You ended the conversation" };

const Say = ({ text }: { text: string }) => <div className="mt-1.5 rounded-xl px-3 py-2 text-[14px]" style={{ background: "rgba(26,143,60,.1)" }}>
  <span className="mr-1 text-xs font-semibold text-[color:var(--good)]">Say:</span>“{text}”</div>;

export default function Review({ review: r, onAgain, onNext, onHome }: { review: J; onAgain: () => void; onNext: () => void; onHome: () => void }) {
  const missed = r.steps.filter((s: J) => !s.done), done = r.steps.filter((s: J) => s.done);
  return (
    <div className="mx-auto max-w-3xl space-y-4 px-6 pb-16 pt-6 fade-in">
      <div>
        <div className="text-[11px] font-semibold uppercase tracking-wider muted">Coaching notes · {r.title}</div>
        <h1 className="text-2xl font-semibold">{OUTCOME[r.outcome] || "Conversation review"}</h1>
        {r.summary && <p className="mt-1 text-[15px]">{r.summary}</p>}
        <p className="mt-1 text-sm muted">{r.situation}</p>
      </div>
      {missed.length > 0 && <section className="panel p-5">
        <h2 className="mb-3 font-semibold">You missed</h2>
        <div className="space-y-3">{missed.map((s: J) => <div key={s.id}>
          <div className="flex gap-2 text-[14px]"><X size={16} className="mt-0.5 shrink-0 text-[color:var(--bad)]" /><span>{s.text}
            {s.critical && <span className="ml-1.5 text-[10px] font-semibold text-[color:var(--bad)]">SAFETY</span>}</span></div>
          {s.say && <Say text={s.say} />}</div>)}</div>
      </section>}
      {r.fixes.length > 0 && <section className="panel p-5">
        <h2 className="mb-3 font-semibold">Say it better</h2>
        <div className="space-y-3">{r.fixes.map((f: J, i: number) => <div key={i}>
          <div className="text-[14px] muted">You said: “{f.said}”</div><div className="text-[14px]">{f.why}</div><Say text={f.better} /></div>)}</div>
      </section>}
      {r.ask.length > 0 && <section className="panel p-5">
        <h2 className="mb-2 font-semibold">Ask for more clarity</h2>
        <ul className="list-disc space-y-1 pl-5 text-[14px]">{r.ask.map((a: string, i: number) => <li key={i}>{a}</li>)}</ul>
      </section>}
      {done.length > 0 && <section className="panel p-5">
        <h2 className="mb-2 font-semibold">You did well</h2>
        <ul className="space-y-1.5 text-[14px]">{done.map((s: J) => <li key={s.id} className="flex gap-2"><Check size={16} className="mt-0.5 shrink-0 text-[color:var(--good)]" />{s.text}</li>)}</ul>
      </section>}
      <details className="panel p-5 text-[14px]">
        <summary className="cursor-pointer font-semibold">Full conversation</summary>
        <div className="mt-3 space-y-1.5">{r.transcript.map((t: J, i: number) => <div key={i}><b>{t.role === "agent" ? "You" : "Customer"}:</b> {t.text}</div>)}</div>
      </details>
      {r.links.length > 0 && <div className="flex flex-wrap gap-2">{r.links.map((l: J) => <a key={l.url} href={l.url} target="_blank" rel="noreferrer" className="chip inline-flex items-center gap-1 hover:underline">{l.label}<ExternalLink size={11} /></a>)}</div>}
      <div className="flex flex-wrap justify-end gap-2">
        <button className="btn btn-soft" onClick={onHome}><Home size={14} />Scenarios</button>
        <button className="btn btn-soft" onClick={onAgain}><RotateCcw size={14} />Practice this again</button>
        <button className="btn btn-blue" onClick={onNext}><Shuffle size={14} />Next customer</button>
      </div>
      <div className="text-[11px] muted">Coaching is AI-generated and can be wrong. Follow official NYCT procedure.</div>
    </div>
  );
}
