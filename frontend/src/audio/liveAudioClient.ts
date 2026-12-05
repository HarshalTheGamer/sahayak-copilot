export type WSMessageHandler = (msg: Record<string, unknown>) => void;
export type LevelHandler = (rms: number) => void;

/**
 * Manages bidirectional 16kHz mic capture + 24kHz ring-buffer playback over WebSockets,
 * plus an optional Web Audio Ambient Branch Noise generator (ceiling fan hum + crowd murmur + token bell)
 * so reviewers can test acoustic resilience directly in the browser.
 */
export class LiveAudioClient {
  private ws: WebSocket | null = null;
  private audioCtx: AudioContext | null = null;
  private micStream: MediaStream | null = null;
  private captureNode: AudioWorkletNode | null = null;
  private playbackNode: AudioWorkletNode | null = null;
  private micSource: MediaStreamAudioSourceNode | null = null;

  // Ambient branch noise test synthesizer nodes
  private noiseCtx: AudioContext | null = null;
  private noiseGain: GainNode | null = null;
  private bellTimer: number | null = null;

  private onMessage: WSMessageHandler;
  private onMicLevel: LevelHandler;
  private onDisconnect: () => void;

  constructor(
    onMessage: WSMessageHandler,
    onMicLevel: LevelHandler,
    onDisconnect: () => void
  ) {
    this.onMessage = onMessage;
    this.onMicLevel = onMicLevel;
    this.onDisconnect = onDisconnect;
  }

  async connect(params: {
    sessionId: string;
    token: string;
    mode: "auto" | "sandbox";
    customerId: string;
    enableMic: boolean;
  }): Promise<void> {
    this.disconnect();

    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${proto}//${window.location.host}/ws/counter/${encodeURIComponent(
      params.sessionId
    )}?mode=${encodeURIComponent(
      params.mode
    )}&customer_id=${encodeURIComponent(params.customerId)}`;

    this.ws = new WebSocket(wsUrl);
    this.ws.binaryType = "arraybuffer";

    await new Promise<void>((resolve, reject) => {
      if (!this.ws) return reject(new Error("WebSocket not initialized"));
      this.ws.onopen = () => {
        // Send token via first WebSocket frame so credentials never appear in URL/access logs
        this.ws?.send(JSON.stringify({ type: "auth", token: params.token }));
        resolve();
      };
      this.ws.onerror = () => reject(new Error("WebSocket handshake failed"));
    });

    this.ws.onmessage = (evt) => {
      if (evt.data instanceof ArrayBuffer) {
        if (this.playbackNode) {
          const copy = evt.data.slice(0);
          this.playbackNode.port.postMessage({ type: "audio", buffer: copy }, [copy]);
        }
        return;
      }
      if (typeof evt.data === "string") {
        try {
          const parsed = JSON.parse(evt.data) as Record<string, unknown>;
          if (parsed.type === "interrupted" && this.playbackNode) {
            this.playbackNode.port.postMessage({ type: "flush" });
          }
          this.onMessage(parsed);
        } catch {
          // Ignore malformed frame
        }
      }
    };

    this.ws.onclose = () => {
      this.onDisconnect();
    };

    if (params.enableMic) {
      await this.startAudioEngine();
    }
  }

  async startAudioEngine(): Promise<void> {
    if (this.audioCtx) {
      if (this.audioCtx.state === "suspended") {
        await this.audioCtx.resume();
      }
      return;
    }
    this.audioCtx = new AudioContext();
    if (this.audioCtx.state === "suspended") {
      await this.audioCtx.resume();
    }
    await this.audioCtx.audioWorklet.addModule("/worklets/capture.worklet.js");
    await this.audioCtx.audioWorklet.addModule("/worklets/playback.worklet.js");

    this.playbackNode = new AudioWorkletNode(this.audioCtx, "sahayak-playback-processor");
    this.playbackNode.connect(this.audioCtx.destination);

    this.micStream = await navigator.mediaDevices.getUserMedia({
      audio: {
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
        channelCount: 1,
      },
    });

    this.micSource = this.audioCtx.createMediaStreamSource(this.micStream);
    this.captureNode = new AudioWorkletNode(this.audioCtx, "sahayak-capture-processor");

    this.captureNode.port.onmessage = (evt) => {
      const data = evt.data;
      if (data?.type === "pcm") {
        this.onMicLevel(typeof data.rms === "number" ? data.rms : 0);
        if (this.ws && this.ws.readyState === WebSocket.OPEN) {
          this.ws.send(data.buffer);
        }
      }
    };

    // Connect mic -> capture worklet (do NOT connect captureNode to destination to prevent feedback)
    this.micSource.connect(this.captureNode);
  }

  sendControl(payload: Record<string, unknown>): void {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(payload));
    }
  }

  flushPlayback(): void {
    if (this.playbackNode) {
      this.playbackNode.port.postMessage({ type: "flush" });
    }
  }

  setBranchAmbientNoise(levelPct: number): void {
    if (levelPct <= 0) {
      this.stopBranchAmbientNoise();
      return;
    }
    if (!this.noiseCtx) {
      this.noiseCtx = new AudioContext();
      this.noiseGain = this.noiseCtx.createGain();
      this.noiseGain.connect(this.noiseCtx.destination);

      // Pink-ish crowd chatter buffer (3 seconds loop)
      const len = this.noiseCtx.sampleRate * 3;
      const buf = this.noiseCtx.createBuffer(1, len, this.noiseCtx.sampleRate);
      const ch = buf.getChannelData(0);
      let b0 = 0, b1 = 0, b2 = 0;
      for (let i = 0; i < len; i++) {
        const white = Math.random() * 2 - 1;
        b0 = 0.997 * b0 + white * 0.029;
        b1 = 0.985 * b1 + white * 0.032;
        b2 = 0.950 * b2 + white * 0.048;
        ch[i] = (b0 + b1 + b2 + white * 0.04) * 0.35;
      }
      const noiseSrc = this.noiseCtx.createBufferSource();
      noiseSrc.buffer = buf;
      noiseSrc.loop = true;

      // Ceiling fan low hum (95Hz + 190Hz)
      const fanOsc = this.noiseCtx.createOscillator();
      fanOsc.type = "sine";
      fanOsc.frequency.value = 98;
      const fanGain = this.noiseCtx.createGain();
      fanGain.gain.value = 0.16;

      noiseSrc.connect(this.noiseGain);
      fanOsc.connect(fanGain);
      fanGain.connect(this.noiseGain);
      noiseSrc.start();
      fanOsc.start();

      // Periodic branch token bell ding every 6 seconds
      this.bellTimer = window.setInterval(() => {
        if (!this.noiseCtx || !this.noiseGain) return;
        const osc = this.noiseCtx.createOscillator();
        const env = this.noiseCtx.createGain();
        osc.type = "triangle";
        osc.frequency.setValueAtTime(1180, this.noiseCtx.currentTime);
        env.gain.setValueAtTime(0.08, this.noiseCtx.currentTime);
        env.gain.exponentialRampToValueAtTime(0.001, this.noiseCtx.currentTime + 0.55);
        osc.connect(env);
        env.connect(this.noiseGain);
        osc.start();
        osc.stop(this.noiseCtx.currentTime + 0.6);
      }, 6000);
    }

    if (this.noiseGain && this.noiseCtx) {
      this.noiseGain.gain.setTargetAtTime(
        Math.min(0.45, (levelPct / 100) * 0.45),
        this.noiseCtx.currentTime,
        0.05
      );
    }
  }

  stopBranchAmbientNoise(): void {
    if (this.bellTimer !== null) {
      window.clearInterval(this.bellTimer);
      this.bellTimer = null;
    }
    if (this.noiseCtx) {
      void this.noiseCtx.close();
      this.noiseCtx = null;
      this.noiseGain = null;
    }
  }

  disconnect(): void {
    if (this.captureNode) {
      this.captureNode.disconnect();
      this.captureNode = null;
    }
    if (this.micSource) {
      this.micSource.disconnect();
      this.micSource = null;
    }
    if (this.playbackNode) {
      this.playbackNode.disconnect();
      this.playbackNode = null;
    }
    if (this.micStream) {
      for (const t of this.micStream.getTracks()) t.stop();
      this.micStream = null;
    }
    if (this.audioCtx) {
      void this.audioCtx.close();
      this.audioCtx = null;
    }
    if (this.ws) {
      this.ws.onclose = null;
      if (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING) {
        this.ws.close();
      }
      this.ws = null;
    }
  }
}
