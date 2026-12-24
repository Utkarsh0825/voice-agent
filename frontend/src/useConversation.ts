import { useCallback, useEffect, useRef, useState } from "react";
import { api, type J } from "./api";
import { Mic, play, transcribe } from "./audio";

export type Turn = { role: "customer" | "agent"; text: string; audio?: string };
export type Phase = "thinking" | "transcribing" | "recording" | "speaking" | "listening" | "ended";

const IDLE_MS = 90_000;   // walk-away protection: nothing said for 90 s ends the conversation


type VoiceEvent =
  | { type: "transcript"; text: string; retry: boolean }
  | { type: "reply"; turn: Turn & { ended: boolean }; steps: J[] }
  | { type: "error"; detail: string };

async function* voiceEvents(id: string, wav: Blob, signal: AbortSignal): AsyncGenerator<VoiceEvent> {
  const form = new FormData();
  form.append("file", wav, "agent.wav");
  const response = await fetch(`/api/session/${id}/voice-reply`, {
    method: "POST", body: form, headers: { Accept: "application/x-ndjson" }, signal,
  });
  if (!response.ok || !response.body) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail || "Voice reply failed");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let pending = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      pending += decoder.decode(value, { stream: !done });
      const lines = pending.split("\n");
      pending = lines.pop() ?? "";
      for (const line of lines) if (line) yield JSON.parse(line);
      if (done) {
        if (pending) yield JSON.parse(pending);
        break;
      }
    }
  } finally {
    reader.releaseLock();
  }
}

/** Fully automatic loop: customer speaks → mic listens → you talk → customer replies … until it resolves. */
export function useConversation(settings: J, onEnded: () => void, hosted: boolean) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [steps, setSteps] = useState<J[]>([]);
  const [phase, setPhase] = useState<Phase>("thinking");
  const [level, setLevel] = useState(0);
  const [micLevel, setMicLevel] = useState(0);
  const [micError, setMicError] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const sid = useRef<string | null>(null);
  const mic = useRef(new Mic(hosted));
  const player = useRef<{ stop: () => void } | null>(null);
  const over = useRef(false);
  const voiceRequest = useRef<AbortController | null>(null);
  const s = useRef(settings); s.current = settings;
  const cb = useRef(onEnded); cb.current = onEnded;

  const end = useCallback(() => {
    if (over.current) return;
    over.current = true; voiceRequest.current?.abort(); mic.current.close(); player.current?.stop();
    setPhase("ended"); cb.current();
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
    const pauseMs = hosted && s.current.pause_ms === 600 ? 450 : s.current.pause_ms;
    const wav = await mic.current.listen({
      mode, pauseMs, onLevel: setMicLevel, idleMs: IDLE_MS,
      onSpeech: hosted ? (active) => setPhase(active ? "recording" : "listening") : undefined,
    });
    if (over.current) return;
    if (!wav) { if (mode === "auto") end(); return; }
    setPhase(hosted ? "transcribing" : "thinking");
    setError(null);
    try {
      if (hosted && sid.current) {
        const controller = new AbortController();
        voiceRequest.current = controller;
        let replied = false;
        try {
          for await (const event of voiceEvents(sid.current, wav, controller.signal)) {
            if (over.current) return;
            if (event.type === "error") throw new Error(event.detail);
            if (event.type === "transcript") {
              if (event.retry) setError("I couldn’t hear that clearly. Please say it again.");
              if (event.text) {
                setTurns((t) => [...t, { role: "agent", text: event.text }]);
                setPhase("thinking");
              }
            } else {
              setTurns((t) => [...t, event.turn]);
              setSteps(event.steps);
              replied = true;
              await speak(event.turn, event.turn.ended);
            }
          }
        } finally {
          if (voiceRequest.current === controller) voiceRequest.current = null;
        }
        if (!replied) listen();
      } else {
        const text = await transcribe(wav);
        if (!text.trim()) return listen();
        await send(text);
      }
    } catch (e) { if (!over.current) { setError(String(e)); listen(); } }
  }, [send, end, hosted]);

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

  const sendNow = useCallback(() => mic.current.sendNow(), []);
  const hold = useCallback((down: boolean) => mic.current.hold(down, s.current.booth_monitor), []);

  // leaving the screen: stop quietly, without opening a review
  useEffect(() => () => { over.current = true; voiceRequest.current?.abort(); mic.current.close(); player.current?.stop(); }, []);

  return { turns, steps, phase, level, micLevel, micError, error, sid, begin, send, sendNow, end, hold };
}
