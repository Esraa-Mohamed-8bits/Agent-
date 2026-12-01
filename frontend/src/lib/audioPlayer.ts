import { pcm16ToFloat, SampleAligner } from "./pcm";

/**
 * Plays streamed PCM16 mono audio gaplessly with WebAudio.
 *
 * Chunks are scheduled back to back on the AudioContext clock. `stop()` cuts
 * playback immediately (barge-in). `onFirstSound` reports the wall-clock time
 * the first sample of a reply actually starts playing, which is the end point of
 * the client-side latency measurement.
 */
export class StreamingAudioPlayer {
  private ctx: AudioContext | null = null;
  private nextTime = 0;
  private sources = new Set<AudioBufferSourceNode>();
  private aligner = new SampleAligner();
  private replyStarted = false;
  private recorded: Uint8Array[] = [];
  private analyser: AnalyserNode | null = null;
  private levelBuffer: Float32Array<ArrayBuffer> | null = null;

  onPlayingChange: (playing: boolean) => void = () => {};
  onFirstSound: (wallClockMs: number) => void = () => {};

  constructor(private readonly sampleRate = 24000) {}

  private context(): AudioContext {
    if (!this.ctx) {
      this.ctx = new AudioContext({ sampleRate: this.sampleRate });
      // Every source plays through an analyser so the UI can show the voice level.
      this.analyser = this.ctx.createAnalyser();
      this.analyser.fftSize = 512;
      this.analyser.connect(this.ctx.destination);
      this.levelBuffer = new Float32Array(this.analyser.fftSize);
    }
    return this.ctx;
  }

  /** Current output loudness, 0..1 (for visualisation only). */
  level(): number {
    if (!this.analyser || !this.levelBuffer || !this.playing) return 0;
    this.analyser.getFloatTimeDomainData(this.levelBuffer);
    let sum = 0;
    for (const v of this.levelBuffer) sum += v * v;
    return Math.min(1, Math.sqrt(sum / this.levelBuffer.length) * 5);
  }

  /** Must be called from a user gesture once (browser autoplay policy). */
  async unlock(): Promise<void> {
    const ctx = this.context();
    if (ctx.state === "suspended") await ctx.resume();
  }

  get playing(): boolean {
    return this.sources.size > 0;
  }

  /** Start of a new reply: resets alignment and the per-reply recording. */
  beginReply(): void {
    this.aligner.reset();
    this.replyStarted = false;
    this.recorded = [];
  }

  /** Raw bytes of the current reply (for the replay button). */
  takeRecording(): Uint8Array {
    const total = this.recorded.reduce((n, c) => n + c.byteLength, 0);
    const out = new Uint8Array(total);
    let offset = 0;
    for (const chunk of this.recorded) {
      out.set(chunk, offset);
      offset += chunk.byteLength;
    }
    return out;
  }

  enqueue(bytes: ArrayBuffer | Uint8Array): void {
    const aligned = this.aligner.push(bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes));
    if (aligned.byteLength === 0) return;
    this.recorded.push(aligned.slice());
    this.schedule(pcm16ToFloat(aligned));
  }

  /** Play a complete recording (replay). Stops whatever is playing first. */
  playRecording(bytes: Uint8Array): void {
    this.stop();
    this.replyStarted = true; // replays are not part of latency measurement
    this.schedule(pcm16ToFloat(bytes));
  }

  private schedule(samples: Float32Array): void {
    if (samples.length === 0) return;
    const ctx = this.context();
    const buffer = ctx.createBuffer(1, samples.length, this.sampleRate);
    buffer.copyToChannel(samples as Float32Array<ArrayBuffer>, 0);
    const source = ctx.createBufferSource();
    source.buffer = buffer;
    source.connect(this.analyser ?? ctx.destination);
    const startAt = Math.max(ctx.currentTime + 0.02, this.nextTime);
    source.start(startAt);
    this.nextTime = startAt + buffer.duration;
    if (!this.replyStarted) {
      this.replyStarted = true;
      const wallClock = performance.now() + (startAt - ctx.currentTime) * 1000;
      this.onFirstSound(wallClock);
    }
    const wasPlaying = this.playing;
    this.sources.add(source);
    if (!wasPlaying) this.onPlayingChange(true);
    source.onended = () => {
      this.sources.delete(source);
      if (!this.playing) this.onPlayingChange(false);
    };
  }

  stop(): void {
    const wasPlaying = this.playing;
    for (const source of this.sources) {
      source.onended = null;
      try {
        source.stop();
      } catch {
        /* already stopped */
      }
    }
    this.sources.clear();
    this.nextTime = 0;
    this.aligner.reset();
    if (wasPlaying) this.onPlayingChange(false);
  }
}
