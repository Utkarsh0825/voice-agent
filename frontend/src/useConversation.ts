import { useCallback, useEffect, useRef, useState } from "react";
import { api, type J } from "./api";
import { Mic, play, transcribe } from "./audio";

export type Turn = { role: "customer" | "agent" | "assistant" | "user"; text: string; audio?: string; stats?: J };
export type Phase = "idle" | "thinking" | "speaking" | "listening" | "transcribing" | "ended";

/** Drives a spoken conversation: bot speaks → (hands-free) mic opens → you talk → transcribe → bot replies. */
export function useConversation(opts: { replyUrl: (id: string) => string; handsFree: boolean; voice: boolean;
  onEnded?: () => void }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [phase, setPhase] = useState<Phase>("idle");
  const [level, setLevel] = useState(0);
  const [micLevel, setMicLevel] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [meta, setMeta] = useState<J>({});
  const sid = useRef<string | null>(null);
  const mic = useRef(new Mic());
  const player = useRef<{ stop: () => void } | null>(null);
  const ended = useRef(false);
  const alive = useRef(true);
  const o = useRef(opts); o.current = opts;

  useEffect(() => () => { alive.current = false; mic.current.close(); player.current?.stop(); }, []);

  const listen = useCallback(async (vad: boolean) => {
    if (ended.current || !alive.current || mic.current.active) return;
    setError(null); setPhase("listening");
    try {
      const wav = await mic.current.listen({ vad, onLevel: setMicLevel });
      setMicLevel(0);
      if (!alive.current || ended.current) return;
      if (!wav) { if (vad && o.current.handsFree) return listen(true); setPhase("idle"); return; }
      setPhase("transcribing");
      const text = await transcribe(wav);
      if (!text.trim()) { if (o.current.handsFree) return listen(true); setPhase("idle"); return; }
      await send(text);
    } catch (e) { setError(String(e)); setPhase("idle"); }
  }, []);

  const speak = useCallback(async (t: Turn, endedNow: boolean) => {
    if (t.audio && o.current.voice) {
      setPhase("speaking");
      const p = play(t.audio, setLevel); player.current = p;
      await p.done;
    }
    if (!alive.current) return;
    if (endedNow) { setPhase("ended"); o.current.onEnded?.(); return; }
    if (o.current.handsFree) listen(true); else setPhase("idle");
  }, [listen]);

  const begin = useCallback(async (id: string, first: Turn, m: J = {}) => {
    sid.current = id; ended.current = false; setTurns([first]); setMeta(m);
    await speak(first, false);
  }, [speak]);

  const send = useCallback(async (text: string) => {
    if (!sid.current || ended.current || !text.trim()) return;
    mic.current.cancel(); player.current?.stop();
    const role = o.current.replyUrl("x").includes("/open/") ? "user" : "agent";
    setTurns((t) => [...t, { role, text: text.trim() }]);
    setPhase("thinking"); setError(null);
    try {
      const r = await api.post(o.current.replyUrl(sid.current), { text });
      const turn: Turn = r.turn;
      setTurns((t) => [...t, turn]);
      if (r.questions != null) setMeta((m) => ({ ...m, questions: r.questions }));
      const done = !!(r.ended || r.turn?.ended);
      ended.current = done;
      await speak(turn, done);
    } catch (e) { setError(String(e)); setPhase("idle"); }
  }, [speak]);

  const toggleMic = useCallback(() => {
    if (mic.current.active) { mic.current.finish(); return; }
    player.current?.stop();
    listen(o.current.handsFree);
  }, [listen]);

  const stopAll = useCallback(() => { ended.current = true; mic.current.cancel(); player.current?.stop(); setPhase("ended"); }, []);
  const replay = useCallback((t: Turn) => { if (t.audio) { player.current?.stop(); player.current = play(t.audio, setLevel); } }, []);

  return { turns, phase, level, micLevel, error, meta, begin, send, toggleMic, stopAll, replay, sid };
}
