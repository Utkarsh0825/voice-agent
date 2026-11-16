import { useEffect, useState } from "react";
import { AlertTriangle, ArrowUpDown, Radio } from "lucide-react";
import { api, type J } from "../api";
import Bullet from "./Bullet";

export default function StationPanel({ initial, showRef }: { initial: J; showRef: boolean }) {
  const [st, setSt] = useState<J>(initial);
  useEffect(() => {
    setSt(initial);
    if (!initial?.key) return;
    const t = setInterval(() => api.get(`/api/live/station/${initial.key}`).then(setSt).catch(() => {}), 30000);
    return () => clearInterval(t);
  }, [initial?.key]);
  if (!st) return null;
  return (
    <div className="space-y-3">
      <div className="panel p-4">
        <div className="flex items-center justify-between">
          <div className="text-[11px] font-semibold uppercase tracking-wider muted">Your station</div>
          <div className={`flex items-center gap-1 text-[11px] ${st.live_ok ? "text-[color:var(--good)]" : "muted"}`}>
            <Radio size={11} />{st.live_ok ? `Live · ${st.updated ?? ""}` : "Offline data"}</div>
        </div>
        <div className="mt-1 text-lg font-semibold">{st.name}</div>
        <div className="mt-2 flex flex-wrap gap-1">{st.routes?.map((r: J) => <Bullet key={r.route} route={r.route} color={r.color} />)}</div>
      </div>
      {st.arrivals?.length > 0 && (
        <div className="panel p-4">
          <div className="mb-2 text-[11px] font-semibold uppercase tracking-wider muted">Countdown clock</div>
          <div className="space-y-2">
            {st.arrivals.map((a: J, i: number) => (
              <div key={i} className="flex items-center gap-2 text-sm">
                <Bullet route={a.route} color={a.color} size={20} />
                <span className="min-w-0 flex-1 truncate muted text-xs">{a.direction}</span>
                <span className="font-semibold tabular-nums">{a.minutes.map((m: number) => (m === 0 ? "now" : `${m}`)).join(" · ")}</span>
                <span className="text-[10px] muted">min</span>
              </div>
            ))}
          </div>
        </div>
      )}
      {(st.alerts?.length > 0 || st.elevator_outages?.length > 0) && (
        <div className="panel p-4">
          <div className="mb-2 text-[11px] font-semibold uppercase tracking-wider muted">Service status</div>
          <div className="space-y-2.5 text-[13px] leading-snug">
            {st.alerts?.map((a: J) => (
              <div key={a.id} className="flex gap-2"><AlertTriangle size={14} className="mt-0.5 shrink-0 text-[color:var(--warn)]" />
                <div><span className="font-medium">{a.type || "Alert"}:</span> {a.header.replace(/\[(\w+)\]/g, "$1")}</div></div>
            ))}
            {st.elevator_outages?.map((e: J) => (
              <div key={e.equipment} className="flex gap-2"><ArrowUpDown size={14} className="mt-0.5 shrink-0 text-[color:var(--bad)]" />
                <div><span className="font-medium">Elevator {e.equipment} out</span> ({e.reason}) — {e.serving}. Back {e.eta}.</div></div>
            ))}
          </div>
        </div>
      )}
      {showRef && (
        <div className="panel p-4 text-[13px] leading-relaxed">
          <div className="mb-1 text-[11px] font-semibold uppercase tracking-wider muted">Quick reference</div>
          <div>Fare $3.00 · Reduced $1.50 · Weekly cap $35 (12 rides)</div>
          <div>Emergency 911 · Crisis 988 · Info 511 · OMNY 877-789-6669</div>
          <div>Lost items: lostandfound.mta.info · Shelter: 311</div>
          <div>Red Help Point = emergency · Green = info</div>
        </div>
      )}
    </div>
  );
}
