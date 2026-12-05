/**
 * Dedicated AudioWorklet thread for capturing microphone input at 16kHz Int16 PCM (20ms = 320 samples).
 * Includes a light 3-tap low-pass filter before downsampling to reduce high-frequency aliasing.
 */
class CaptureProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.targetRate = 16000;
    this.chunkSamples = 320; // 20ms @ 16kHz
    this.outBuffer = new Int16Array(this.chunkSamples);
    this.outIndex = 0;
    this.srcCursor = 0;
    this.prev1 = 0;
    this.prev2 = 0;
  }

  process(inputs) {
    const input = inputs[0];
    if (!input || !input[0] || input[0].length === 0) {
      return true;
    }
    const channel = input[0];
    const ratio = sampleRate / this.targetRate;

    // 3-tap smoothing [0.25, 0.5, 0.25] for clean downsampling from 44.1k/48k to 16k
    const filtered = new Float32Array(channel.length);
    for (let i = 0; i < channel.length; i++) {
      const cur = channel[i];
      filtered[i] = 0.25 * this.prev2 + 0.5 * this.prev1 + 0.25 * cur;
      this.prev2 = this.prev1;
      this.prev1 = cur;
    }

    while (this.srcCursor < filtered.length) {
      const idx = Math.floor(this.srcCursor);
      const frac = this.srcCursor - idx;
      const s0 = filtered[idx];
      const s1 = idx + 1 < filtered.length ? filtered[idx + 1] : s0;
      const sample = Math.max(-1, Math.min(1, s0 + frac * (s1 - s0)));

      this.outBuffer[this.outIndex++] = sample < 0 ? sample * 0x8000 : sample * 0x7fff;

      if (this.outIndex >= this.chunkSamples) {
        let sumSq = 0;
        for (let i = 0; i < this.chunkSamples; i++) {
          const norm = this.outBuffer[i] / 0x8000;
          sumSq += norm * norm;
        }
        const rms = Math.sqrt(sumSq / this.chunkSamples);
        const copy = new Int16Array(this.outBuffer);
        this.port.postMessage({ type: "pcm", buffer: copy.buffer, rms }, [copy.buffer]);
        this.outIndex = 0;
      }
      this.srcCursor += ratio;
    }
    this.srcCursor -= filtered.length;
    return true;
  }
}

registerProcessor("sahayak-capture-processor", CaptureProcessor);
