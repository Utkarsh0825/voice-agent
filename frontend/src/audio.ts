// Microphone capture with simple voice-activity detection (hands-free) or push-to-talk.
// Audio is encoded to 16 kHz mono WAV and sent only to the local backend for whisper.cpp transcription.

export type Level = (v: number) => void;

function encodeWav(samples: Float32Array, rate: number) {
  const buf = new ArrayBuffer(44 + samples.length * 2), v = new DataView(buf);
  const w = (o: number, s: string) => [...s].forEach((c, i) => v.setUint8(o + i, c.charCodeAt(0)));
  w(0, "RIFF"); v.setUint32(4, 36 + samples.length * 2, true); w(8, "WAVE"); w(12, "fmt ");
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, rate, true);
  v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); w(36, "data");
  v.setUint32(40, samples.length * 2, true);
  for (let i = 0; i < samples.length; i++) v.setInt16(44 + i * 2, Math.max(-1, Math.min(1, samples[i])) * 0x7fff, true);
  return new Blob([buf], { type: "audio/wav" });
}

function resample(input: Float32Array, from: number, to: number) {
  if (from === to) return input;
  const ratio = from / to, out = new Float32Array(Math.floor(input.length / ratio));
  for (let i = 0; i < out.length; i++) {
    const x = i * ratio, i0 = Math.floor(x), i1 = Math.min(i0 + 1, input.length - 1);
    out[i] = input[i0] + (input[i1] - input[i0]) * (x - i0);
  }
  return out;
}

export class Mic {
  private ctx: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private proc: ScriptProcessorNode | null = null;
  private chunks: Float32Array[] = [];
  private resolve: ((b: Blob | null) => void) | null = null;
  private speaking = false;
  private silenceMs = 0;
  private spokenMs = 0;
  private noise = 0.01;
  active = false;

  async open() {
    if (this.stream) return;
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
  }

  /** Start capturing. In VAD mode resolves automatically after ~1.1 s of silence following speech. */
  async listen(opts: { vad: boolean; onLevel?: Level; maxMs?: number }): Promise<Blob | null> {
    await this.open();
    this.ctx = new AudioContext();
    const src = this.ctx.createMediaStreamSource(this.stream!);
    this.proc = this.ctx.createScriptProcessor(2048, 1, 1);
    this.chunks = []; this.speaking = false; this.silenceMs = 0; this.spokenMs = 0; this.active = true;
    const rate = this.ctx.sampleRate, frameMs = (2048 / rate) * 1000, maxMs = opts.maxMs ?? 30000;
    let elapsed = 0, calib = 0;
    this.proc.onaudioprocess = (e) => {
      const d = e.inputBuffer.getChannelData(0);
      let s = 0; for (let i = 0; i < d.length; i++) s += d[i] * d[i];
      const rms = Math.sqrt(s / d.length);
      opts.onLevel?.(Math.min(1, rms * 12));
      elapsed += frameMs;
      if (calib < 6) { this.noise = calib === 0 ? rms : (this.noise * calib + rms) / (calib + 1); calib++; }
      const thr = Math.max(0.012, this.noise * 3);
      if (this.speaking || rms > thr) this.chunks.push(new Float32Array(d));
      if (!opts.vad) { if (elapsed > maxMs) this.finish(); return; }
      if (rms > thr) { this.speaking = true; this.silenceMs = 0; this.spokenMs += frameMs; }
      else if (this.speaking) { this.silenceMs += frameMs; if (this.silenceMs > 1100 && this.spokenMs > 300) this.finish(); }
      if (elapsed > maxMs) this.finish();
    };
    src.connect(this.proc); this.proc.connect(this.ctx.destination);
    return new Promise((res) => { this.resolve = res; });
  }

  finish() {
    if (!this.active) return;
    this.active = false;
    this.proc?.disconnect();
    const rate = this.ctx?.sampleRate || 48000;
    this.ctx?.close();
    const total = this.chunks.reduce((n, c) => n + c.length, 0);
    const pcm = new Float32Array(total); let o = 0;
    for (const c of this.chunks) { pcm.set(c, o); o += c.length; }
    const r = this.resolve; this.resolve = null;
    r?.(total < rate * 0.25 ? null : encodeWav(resample(pcm, rate, 16000), 16000));
  }

  cancel() { if (this.active) { this.chunks = []; this.finish(); } }

  close() { this.cancel(); this.stream?.getTracks().forEach((t) => t.stop()); this.stream = null; }
}

/** Play a WAV URL and report its loudness for the speaking animation. */
export function play(url: string, onLevel?: Level): { done: Promise<void>; stop: () => void } {
  const a = new Audio(url);
  let raf = 0, ctx: AudioContext | null = null;
  const stop = () => { a.pause(); cancelAnimationFrame(raf); onLevel?.(0); ctx?.close(); };
  const done = new Promise<void>((res) => {
    a.onended = () => { stop(); res(); };
    a.onerror = () => { stop(); res(); };
    try {
      ctx = new AudioContext();
      const an = ctx.createAnalyser(); an.fftSize = 512;
      ctx.createMediaElementSource(a).connect(an); an.connect(ctx.destination);
      const buf = new Uint8Array(an.fftSize);
      const tick = () => { an.getByteTimeDomainData(buf); let s = 0; for (const x of buf) s += ((x - 128) / 128) ** 2;
        onLevel?.(Math.min(1, Math.sqrt(s / buf.length) * 5)); raf = requestAnimationFrame(tick); };
      tick();
    } catch { /* level meter optional */ }
    a.play().catch(() => res());
  });
  return { done, stop };
}

export async function transcribe(wav: Blob): Promise<string> {
  const fd = new FormData(); fd.append("file", wav, "agent.wav");
  const r = await fetch("/api/stt", { method: "POST", body: fd });
  if (!r.ok) throw new Error("Transcription failed");
  return (await r.json()).text || "";
}
