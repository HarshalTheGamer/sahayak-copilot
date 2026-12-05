/**
 * Dedicated AudioWorklet thread for 24kHz Int16 PCM ring-buffer playback.
 * Flushes immediately on receiving `{ type: "flush" }` during live barge-in interruptions.
 */
class PlaybackProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.srcRate = 24000;
    this.capacity = 24000 * 15; // 15s ring buffer
    this.ring = new Float32Array(this.capacity);
    this.readPtr = 0;
    this.writePtr = 0;
    this.available = 0;
    this.srcPhase = 0;

    this.port.onmessage = (event) => {
      const msg = event.data;
      if (!msg) return;
      if (msg.type === "flush") {
        this.readPtr = 0;
        this.writePtr = 0;
        this.available = 0;
        this.srcPhase = 0;
        return;
      }
      if (msg.type === "audio" && msg.buffer) {
        const pcm = new Int16Array(msg.buffer);
        for (let i = 0; i < pcm.length; i++) {
          if (this.available >= this.capacity) {
            // Overwrite oldest sample if ring fills
            this.readPtr = (this.readPtr + 1) % this.capacity;
            this.available--;
          }
          this.ring[this.writePtr] = pcm[i] / 0x8000;
          this.writePtr = (this.writePtr + 1) % this.capacity;
          this.available++;
        }
      }
    };
  }

  process(_inputs, outputs) {
    const output = outputs[0];
    if (!output || !output[0]) return true;
    const out = output[0];

    if (this.available < 2) {
      out.fill(0);
      return true;
    }

    const step = this.srcRate / sampleRate;
    for (let i = 0; i < out.length; i++) {
      if (this.available < 2) {
        out[i] = 0;
        continue;
      }
      const s0 = this.ring[this.readPtr];
      const nextPtr = (this.readPtr + 1) % this.capacity;
      const s1 = this.ring[nextPtr];
      out[i] = s0 + (s1 - s0) * this.srcPhase;

      this.srcPhase += step;
      while (this.srcPhase >= 1.0 && this.available > 0) {
        this.srcPhase -= 1.0;
        this.readPtr = (this.readPtr + 1) % this.capacity;
        this.available--;
      }
    }
    return true;
  }
}

registerProcessor("sahayak-playback-processor", PlaybackProcessor);
