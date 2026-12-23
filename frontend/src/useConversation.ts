import { useCallback, useEffect, useRef, useState } from "react";
import { api, type J } from "./api";
import { Mic, play, transcribe } from "./audio";

export type Turn = { role: "customer" | "agent"; text: string; audio?: string };
export type Phase = "thinking" | "speaking" | "listening" | "ended";

const IDLE_MS = 90_000;   // walk-away protection: nothing said for 90 s ends the conversation

/** Fully automatic loop: customer speaks → mic listens → you talk → customer replies … until it resolves. */
export function useConversation(settings: J, onEnded: () => void) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [steps, setSteps] = useState<J[]>([]);
  const [phase, setPhase] = useState<Phase>("thinking");
  const [level, setLevel] = useState(0);
  const [micLevel, setMicLevel] = useState(0);
  const [micError, setMicError] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const sid = useRef<string | null>(null);
  const mic = useRef(new Mic());
  const player = useRef<{ stop: () => void } | null>(null);
  const over = useRef(false);
  const s = useRef(settings); s.current = settings;
  const cb = useRef(onEnded); cb.current = onEnded;

  const end = useCallback(() => {
    if (over.current) return;
    over.current = true; mic.current.close(); player.current?.stop(); setPhase("ended"); cb.current();
  }, []);

  const send = useCallback(async (text: string) => {
    if (!sid.current || over.current || !text.trim()) return;
    mic.current.cancel();
    setTurns((t) => [...t, { role: "agent", text: text.trim() }]);
    setPhase("thinking"); setError(null);
    try {
      const r = await api.post(`/api/session/${sid.current}/reply`, { text });
      if (over.current) return;
      setTurns((t) => [...t, r.turn]); setSteps(r.steps);
      await speak(r.turn, r.turn.ended);
    } catch (e) { setError(String(e)); listen(); }
  }, []);

  const listen = useCallback(async () => {
    if (over.current) return;
    setPhase("listening");
    try { await mic.current.open(); } catch { setMicError(true); return; }
    const mode = s.current.talk_mode;
    const wav = await mic.current.listen({ mode, pauseMs: s.current.pause_ms, onLevel: setMicLevel, idleMs: IDLE_MS });
    if (over.current) return;
    if (!wav) { if (mode === "auto" && document.visibilityState) end(); return; }
    setPhase("thinking");
    try {
      const text = await transcribe(wav);
      if (!text.trim()) return listen();
      await send(text);
    } catch (e) { setError(String(e)); listen(); }
  }, [send, end]);

  const speak = useCallback(async (t: Turn, last?: boolean) => {
    if (t.audio) { setPhase("speaking"); const p = play(t.audio, setLevel); player.current = p; await p.done; }
    if (over.current) return;
    if (last) end(); else listen();
  }, [listen, end]);

  const begin = useCallback(async (id: string, first: Turn, st: J[]) => {
    sid.current = id; over.current = false; setTurns([first]); setSteps(st);
    mic.current.open().catch(() => setMicError(true));   // ask for the mic while the customer is still talking
    await speak(first);
  }, [speak]);

  const hold = useCallback((down: boolean) => mic.current.hold(down, s.current.booth_monitor), []);

  // leaving the screen: stop quietly, without opening a review
  useEffect(() => () => { over.current = true; mic.current.close(); player.current?.stop(); }, []);

  return { turns, steps, phase, level, micLevel, micError, error, sid, begin, send, end, hold };
}
