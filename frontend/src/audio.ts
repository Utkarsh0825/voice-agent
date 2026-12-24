// One always-open microphone. Hands-free: detects speech and ends the turn on a short pause.
// Booth mode: captures only while the talk button is held, optionally amplified like a booth speaker.
// Audio goes to the trainer backend as 16 kHz WAV.

export type Level = (v: number) => void;
export type ListenOpts = { mode: "auto" | "hold"; pauseMs: number; onLevel?: Level; onSpeech?: (active: boolean) => void; idleMs?: number };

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

type Job = ListenOpts & { resolve: (b: Blob | null) => void; chunks: Float32Array[]; speaking: boolean; silence: number; spoken: number; waited: number; captured: number; onset: number; peak: number };

export class Mic {
  private ctx: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private src: MediaStreamAudioSourceNode | null = null;
  private speaker: GainNode | null = null;
  private job: Job | null = null;
  private pre: Float32Array[] = [];
  private noise = 0.006;
  private held = false;

  constructor(private readonly hosted = false) {}

  async open() {
    if (this.ctx) { await this.ctx.resume(); return; }
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
    const ctx = (this.ctx = new AudioContext());
    this.src = ctx.createMediaStreamSource(this.stream);
    const proc = ctx.createScriptProcessor(this.hosted ? 1024 : 2048, 1, 1);
    proc.onaudioprocess = (e) => this.frame(e.inputBuffer.getChannelData(0));
    this.src.connect(proc); proc.connect(ctx.destination);
    // booth speaker chain: narrow band like a PA, silent until the button is held
    const hp = ctx.createBiquadFilter(); hp.type = "highpass"; hp.frequency.value = 350;
    const lp = ctx.createBiquadFilter(); lp.type = "lowpass"; lp.frequency.value = 3200;
    this.speaker = ctx.createGain(); this.speaker.gain.value = 0;
    this.src.connect(hp); hp.connect(lp); lp.connect(this.speaker); this.speaker.connect(ctx.destination);
  }

  private frame(d: Float32Array) {
    const j = this.job;
    if (!j) return;
    const rate = this.ctx!.sampleRate;
    let s = 0; for (let i = 0; i < d.length; i++) s += d[i] * d[i];
    const rms = Math.sqrt(s / d.length), ms = (d.length / rate) * 1000;
    const copy = new Float32Array(d);
    const thr = Math.max(0.012, this.noise * 3);
    j.onLevel?.(Math.min(1, rms * 12));
    if (j.mode === "hold") { if (this.held) j.chunks.push(copy); return; }
    if (!j.speaking) {
      j.onset = rms > thr ? j.onset + ms : 0;
      if (j.onset >= (this.hosted ? 35 : ms)) {
        j.speaking = true;
        j.chunks.push(...this.pre, copy);   // keep the first syllable
        j.captured = (this.pre.length + 1) * ms;
        j.spoken = j.onset;
        j.peak = rms;
        j.onSpeech?.(true);
      } else {
        if (!j.onset) this.noise = this.noise * 0.95 + rms * 0.05;
        this.pre.push(copy);
        if (this.pre.length > (this.hosted ? Math.ceil(200 / ms) : 7)) this.pre.shift();
        j.waited += ms; if (j.idleMs && j.waited > j.idleMs) this.finish();
      }
      return;
    }
    j.captured += ms;
    j.chunks.push(copy);
    // A quiet tail should count as a pause even when mic gain keeps room noise above the onset threshold.
    j.peak = Math.max(rms, j.peak * Math.exp(-ms / 1500));
    const continuing = this.hosted ? Math.max(thr, j.peak * 0.14) : thr;
    if (rms > continuing) { j.silence = 0; j.spoken += ms; } else j.silence += ms;
    if (j.silence > j.pauseMs || j.captured >= 30000) {
      if (j.spoken < (this.hosted ? 150 : 250)) {
        j.speaking = false; j.chunks = []; j.silence = 0; j.spoken = 0; j.onset = 0;
        this.pre = [];
        j.onSpeech?.(false);
      } else this.finish();
    }
  }

  listen(opts: ListenOpts): Promise<Blob | null> {
    this.cancel();
    this.pre = [];
    return new Promise((resolve) => {
      this.job = { ...opts, resolve, chunks: [], speaking: false, silence: 0, spoken: 0, waited: 0,
        captured: 0, onset: 0, peak: 0 };
    });
  }

  sendNow() {
    const j = this.job;
    if (j?.mode === "auto" && j.speaking && j.captured >= 300) this.finish();
  }

  /** Booth button. Releasing sends what was said. */
  hold(down: boolean, monitor: boolean) {
    if (!this.ctx || down === this.held) return;
    this.held = down;
    this.speaker!.gain.setTargetAtTime(down && monitor ? 0.55 : 0, this.ctx.currentTime, 0.015);
    this.click(down ? 880 : 520);
    if (!down && this.job?.mode === "hold" && this.job.chunks.length) this.finish();
  }

  private click(freq: number) {
    const ctx = this.ctx!, o = ctx.createOscillator(), g = ctx.createGain();
    o.frequency.value = freq; g.gain.setValueAtTime(0.05, ctx.currentTime); g.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.07);
    o.connect(g); g.connect(ctx.destination); o.start(); o.stop(ctx.currentTime + 0.08);
  }

  private finish() {
    const j = this.job; if (!j) return;
    this.job = null; j.onLevel?.(0);
    const rate = this.ctx!.sampleRate, total = j.chunks.reduce((n, c) => n + c.length, 0);
    const pcm = new Float32Array(total); let o = 0;
    for (const c of j.chunks) { pcm.set(c, o); o += c.length; }
    // Keep a small tail for soft syllables and skip uploading most of the pause that ended the turn.
    const trimMs = this.hosted && j.mode === "auto" ? Math.max(0, j.silence - 240) : 0;
    const length = total - Math.floor(rate * trimMs / 1000);
    j.resolve(length < rate * 0.3 ? null : encodeWav(resample(pcm.subarray(0, length), rate, 16000), 16000));
  }

  cancel() { const j = this.job; this.job = null; j?.onLevel?.(0); j?.resolve(null); }

  close() {
    this.cancel(); this.held = false;
    this.stream?.getTracks().forEach((t) => t.stop()); this.ctx?.close();
    this.ctx = null; this.stream = null;
  }
}

/** Play a WAV URL and report its loudness for the speaking animation. */
export function play(url: string, onLevel?: Level): { done: Promise<void>; stop: () => void } {
  const a = new Audio(url);
  let raf = 0, ctx: AudioContext | null = null, finish = () => {};
  const stop = () => { a.pause(); cancelAnimationFrame(raf); onLevel?.(0); ctx?.close().catch(() => {}); ctx = null; finish(); };
  const done = new Promise<void>((res) => {
    finish = res;
    a.onended = stop; a.onerror = stop;
    try {
      ctx = new AudioContext();
      const an = ctx.createAnalyser(); an.fftSize = 512;
      ctx.createMediaElementSource(a).connect(an); an.connect(ctx.destination);
      const buf = new Uint8Array(an.fftSize);
      const tick = () => { an.getByteTimeDomainData(buf); let s = 0; for (const x of buf) s += ((x - 128) / 128) ** 2;
        onLevel?.(Math.min(1, Math.sqrt(s / buf.length) * 5)); raf = requestAnimationFrame(tick); };
      tick();
    } catch { /* level meter optional */ }
    a.play().catch(() => stop());
  });
  return { done, stop };
}

export async function transcribe(wav: Blob): Promise<string> {
  const fd = new FormData(); fd.append("file", wav, "agent.wav");
  const r = await fetch("/api/stt", { method: "POST", body: fd });
  if (!r.ok) throw new Error("Transcription failed");
  return (await r.json()).text || "";
}
