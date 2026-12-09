/* Phase 1: live in-app voice call client.
 *
 * Streams microphone audio up a WebSocket as raw PCM16 @ 16 kHz mono and plays
 * synthesised PCM16 frames (server-side TTS) back as they arrive. Browsers with
 * Web Speech support handle recognition locally; the server-mic path remains
 * available elsewhere. Browser speech synthesis fills in when server TTS is
 * unavailable or resolves to its silent mock provider.
 *
 * The server speaks a small JSON protocol plus binary audio:
 *   out:  ready, turn_status, user, agent, tool_calls, tool_result,
 *         needs_confirmation, provider_fallback, audio, audio_end, ended, error
 *   in :  { type: "start" | "end" | "text" | "confirm" | "hangup", ... }
 */
import { ensureAuthenticatedSession, voiceLiveUrl } from "./api";
import {
  createRecognizer,
  readRecognition,
  speak,
  speechInputSupported,
  stopSpeaking,
  type SpeechRecognitionLike,
} from "./voice";

export interface LiveEvent {
  type: string;
  [key: string]: unknown;
}

export interface LiveCallHandlers {
  onEvent?: (event: LiveEvent) => void;
  onMicLevel?: (level: number) => void;
  onClose?: (reason: string) => void;
  onError?: (message: string) => void;
}

function float32ToInt16(input: Float32Array): Int16Array {
  const out = new Int16Array(input.length);
  for (let i = 0; i < input.length; i += 1) {
    const s = Math.max(-1, Math.min(1, input[i]));
    out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
  }
  return out;
}

function downsample(input: Float32Array, from: number, to: number): Float32Array {
  if (to === from) return input;
  const ratio = from / to;
  const length = Math.max(1, Math.round(input.length / ratio));
  const out = new Float32Array(length);
  let i = 0;
  for (let o = 0; o < length; o += 1) {
    const next = Math.round((o + 1) * ratio);
    let sum = 0;
    let count = 0;
    for (; i < next && i < input.length; i += 1) {
      sum += input[i];
      count += 1;
    }
    out[o] = count ? sum / count : 0;
  }
  return out;
}

function base64ToInt16(b64: string): Int16Array {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i += 1) bytes[i] = bin.charCodeAt(i);
  const count = Math.floor(bytes.length / 2);
  return new Int16Array(bytes.buffer, bytes.byteOffset, count);
}

interface AudioWindow {
  webkitAudioContext?: typeof AudioContext;
}

export class LiveVoiceCall {
  private ws: WebSocket | null = null;
  private handlers: LiveCallHandlers;
  private micCtx: AudioContext | null = null;
  private playbackCtx: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private source: MediaStreamAudioSourceNode | null = null;
  private processor: ScriptProcessorNode | null = null;
  private sink: GainNode | null = null;
  private playTime = 0;
  private closed = false;
  private purpose: string;
  private conversationId: string | null;
  private callId: string | null;
  private pendingApprovalId: string | null = null;
  private browserSpeechEnabled = false;
  private browserTtsActive = false;
  private turnInProgress = false;
  private browserRecognizer: SpeechRecognitionLike | null = null;
  private latestAgentText = "";
  private playbackTimer: number | null = null;
  private sampleRate = 16000;
  private muted = false;

  constructor(
    purpose: string,
    handlers: LiveCallHandlers = {},
    conversationId?: string | null,
    callId?: string | null,
  ) {
    this.purpose = purpose;
    this.handlers = handlers;
    this.conversationId = conversationId || null;
    this.callId = callId || null;
  }

  get isClosed(): boolean {
    return this.closed;
  }

  get currentCallId(): string | null {
    return this.callId;
  }

  async connect(): Promise<void> {
    await ensureAuthenticatedSession();
    this.browserSpeechEnabled = speechInputSupported();
    if (this.browserSpeechEnabled) {
      await this.startPlayback();
    } else {
      await this.startMic();
    }
    const url = voiceLiveUrl(this.conversationId, this.callId);
    const ws = new WebSocket(url);
    ws.binaryType = "arraybuffer";
    this.ws = ws;
    await new Promise<void>((resolve, reject) => {
      let settled = false;
      const timeout = window.setTimeout(() => {
        if (settled) return;
        settled = true;
        reject(new Error("The voice server did not respond in time."));
      }, 15000);
      ws.onopen = () => {
        if (settled) return;
        settled = true;
        window.clearTimeout(timeout);
        resolve();
      };
      ws.onerror = () => {
        if (settled) {
          this.handlers.onError?.("The voice connection encountered a network error.");
          return;
        }
        settled = true;
        window.clearTimeout(timeout);
        reject(new Error("Could not reach the voice server."));
      };
      ws.onmessage = (event) => this.handleMessage(event);
      ws.onclose = () => {
        if (!settled) {
          settled = true;
          window.clearTimeout(timeout);
          reject(new Error("The voice server closed the connection before it was ready."));
        }
        this.handleClose("socket closed");
      };
    });
    if (this.browserSpeechEnabled) {
      this.handlers.onEvent?.({
        type: "speech_input_mode",
        provider: "browser",
      });
    } else {
      this.handlers.onEvent?.({
        type: "speech_input_mode",
        provider: "server",
      });
    }
    this.send({ type: "start", purpose: this.purpose });
  }

  /** Finish a server-microphone utterance (VAD also auto-finishes). */
  finishUtterance(): void {
    this.send({ type: "end" });
  }

  /** Send typed text as if the user had spoken it. */
  sendText(text: string): void {
    const value = text.trim();
    if (!value) return;
    this.turnInProgress = true;
    this.stopBrowserRecognition();
    this.send({ type: "text", text: value });
  }

  /** Approve or decline a pending tool confirmation. */
  confirm(yes: boolean): void {
    if (!this.pendingApprovalId) return;
    this.send({
      type: "confirm",
      yes,
      approval_id: this.pendingApprovalId,
    });
  }

  setMuted(muted: boolean): void {
    this.muted = muted;
    if (this.stream) {
      this.stream.getAudioTracks().forEach((t) => (t.enabled = !muted));
    }
  }

  hangup(): void {
    this.send({ type: "hangup" });
    this.close("hangup");
  }

  close(reason = "closed"): void {
    if (this.closed) return;
    this.closed = true;
    if (this.processor) {
      this.processor.onaudioprocess = null;
      try {
        this.processor.disconnect();
      } catch {
        /* already detached */
      }
    }
    if (this.source) {
      try {
        this.source.disconnect();
      } catch {
        /* already detached */
      }
    }
    if (this.sink) {
      try {
        this.sink.disconnect();
      } catch {
        /* already detached */
      }
    }
    this.stream?.getTracks().forEach((t) => t.stop());
    this.stopBrowserRecognition();
    stopSpeaking();
    if (this.playbackTimer !== null) {
      window.clearTimeout(this.playbackTimer);
      this.playbackTimer = null;
    }
    void this.micCtx?.close().catch(() => undefined);
    void this.playbackCtx?.close().catch(() => undefined);
    this.micCtx = this.playbackCtx = null;
    this.stream = null;
    if (this.ws && this.ws.readyState <= WebSocket.OPEN) {
      try {
        this.ws.close(1000, reason);
      } catch {
        /* already closing */
      }
    }
    this.handlers.onClose?.(reason);
  }

  private send(payload: Record<string, unknown>): void {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(payload));
    }
  }

  private async startMic(): Promise<void> {
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        echoCancellation: true,
        noiseSuppression: true,
        channelCount: 1,
      },
    });
    this.stream = stream;
    const Ctor =
      window.AudioContext || (window as unknown as AudioWindow).webkitAudioContext;
    const ctx = this.playbackCtx ?? new Ctor();
    this.micCtx = ctx;
    this.playbackCtx = ctx;
    await ctx.resume();
    this.source = ctx.createMediaStreamSource(stream);
    this.processor = ctx.createScriptProcessor(4096, 1, 1);
    this.sink = ctx.createGain();
    this.sink.gain.value = 0; // keep the graph alive without echoing the mic
    this.processor.onaudioprocess = (event) => {
      if (this.muted || this.ws?.readyState !== WebSocket.OPEN) return;
      const channel = event.inputBuffer.getChannelData(0);
      let energy = 0;
      for (let i = 0; i < channel.length; i += 1) energy += channel[i] * channel[i];
      const level = channel.length
        ? Math.min(1, Math.sqrt(energy / channel.length))
        : 0;
      this.handlers.onMicLevel?.(level);
      const pcm = float32ToInt16(downsample(channel, ctx.sampleRate, this.sampleRate));
      this.ws.send(pcm.buffer);
    };
    this.source.connect(this.processor);
    this.processor.connect(this.sink);
    this.sink.connect(ctx.destination);
  }

  private async startPlayback(): Promise<void> {
    const Ctor =
      window.AudioContext || (window as unknown as AudioWindow).webkitAudioContext;
    const ctx = new Ctor();
    this.playbackCtx = ctx;
    await ctx.resume();
  }

  private handleMessage(event: MessageEvent): void {
    if (typeof event.data !== "string") return;
    let payload: LiveEvent;
    try {
      payload = JSON.parse(event.data) as LiveEvent;
    } catch {
      return;
    }
    if (payload.type === "ready" && typeof payload.sample_rate === "number") {
      this.sampleRate = payload.sample_rate;
    }
    if (payload.type === "ready") {
      if (typeof payload.call_id === "string") this.callId = payload.call_id;
      if (typeof payload.conversation_id === "string") {
        this.conversationId = payload.conversation_id;
      }
    }
    if (payload.type === "needs_confirmation") {
      this.pendingApprovalId =
        typeof payload.approval_id === "string" ? payload.approval_id : null;
    } else if (payload.type === "approval_state") {
      this.pendingApprovalId = null;
    } else if (
      payload.type === "task_state"
      && payload.status !== "paused_approval"
    ) {
      this.pendingApprovalId = null;
    }
    if (payload.type === "greeting" || payload.type === "agent") {
      this.latestAgentText = String(payload.text ?? "");
    }
    if (payload.type === "turn_status") {
      if (payload.status === "processing") {
        this.turnInProgress = true;
        this.stopBrowserRecognition();
        if (!this.browserSpeechEnabled) this.setMuted(true);
      }
      this.handlers.onEvent?.(payload);
      return;
    }
    if (payload.type === "audio_begin" && payload.provider === "mock") {
      this.startBrowserSpeech(this.latestAgentText);
    } else if (payload.type === "tts_error") {
      this.startBrowserSpeech(this.latestAgentText);
    }
    if (payload.type === "audio" && typeof payload.data === "string") {
      if (!this.browserTtsActive) {
        this.enqueueAudio(payload.data, Number(payload.sample_rate) || 22050);
      }
      return;
    }
    if (payload.type === "audio_end") {
      this.schedulePlaybackFinished();
    }
    if (payload.type === "stt_empty" || payload.type === "stt_error") {
      this.handlers.onEvent?.(payload);
      return;
    }
    if (payload.type === "error") {
      this.handlers.onError?.(String(payload.detail ?? payload.code ?? "voice error"));
    }
    this.handlers.onEvent?.(payload);
  }

  private startBrowserSpeech(text: string): void {
    if (!text.trim() || this.browserTtsActive) return;
    this.stopBrowserRecognition();
    this.browserTtsActive = true;
    this.handlers.onEvent?.({ type: "browser_speech_start" });
    void speak(text).finally(() => {
      this.browserTtsActive = false;
      this.finishPlayback();
    });
  }

  private schedulePlaybackFinished(): void {
    if (this.browserTtsActive) return;
    if (this.playbackTimer !== null) window.clearTimeout(this.playbackTimer);
    const ctx = this.playbackCtx;
    const delay = ctx ? Math.max(0, this.playTime - ctx.currentTime) * 1000 : 0;
    this.playbackTimer = window.setTimeout(
      () => this.finishPlayback(),
      delay + 25,
    );
  }

  private finishPlayback(): void {
    if (this.closed) return;
    if (this.playbackTimer !== null) {
      window.clearTimeout(this.playbackTimer);
      this.playbackTimer = null;
    }
    this.handlers.onEvent?.({ type: "playback_finished" });
    if (this.browserSpeechEnabled) {
      this.turnInProgress = false;
      this.startBrowserRecognition();
    } else {
      this.setMuted(false);
    }
  }

  private startBrowserRecognition(): void {
    if (
      !this.browserSpeechEnabled
      || this.closed
      || this.turnInProgress
      || this.browserTtsActive
      || this.browserRecognizer
    ) return;
    const recognition = createRecognizer();
    if (!recognition) {
      this.browserSpeechEnabled = false;
      this.handlers.onEvent?.({
        type: "speech_input_error",
        detail: "Browser speech recognition is unavailable. Use the message field instead.",
      });
      return;
    }
    recognition.lang = navigator.language || "en-US";
    recognition.continuous = true;
    recognition.interimResults = false;
    recognition.onresult = (event) => {
      const text = readRecognition(event).finalText.trim();
      if (!text) return;
      this.turnInProgress = true;
      this.stopBrowserRecognition();
      this.send({ type: "text", text });
    };
    recognition.onerror = (event) => {
      if (event.error !== "no-speech" && event.error !== "aborted") {
        void this.fallbackToServerSpeech(
          `Browser speech recognition failed (${event.error}).`,
        );
      }
    };
    recognition.onend = () => {
      if (this.browserRecognizer === recognition) {
        this.browserRecognizer = null;
      }
      if (
        this.browserSpeechEnabled
        && !this.closed
        && !this.turnInProgress
        && !this.browserTtsActive
      ) {
        window.setTimeout(() => this.startBrowserRecognition(), 250);
      }
    };
    this.browserRecognizer = recognition;
    try {
      recognition.start();
    } catch (error) {
      this.browserRecognizer = null;
      void this.fallbackToServerSpeech(
        error instanceof Error
          ? error.message
          : "Browser speech recognition could not start.",
      );
    }
  }

  private async fallbackToServerSpeech(reason: string): Promise<void> {
    if (!this.browserSpeechEnabled || this.closed) return;
    this.browserSpeechEnabled = false;
    this.turnInProgress = false;
    this.stopBrowserRecognition();
    try {
      await this.startMic();
      this.handlers.onEvent?.({
        type: "speech_input_mode",
        provider: "server",
      });
      this.handlers.onEvent?.({
        type: "speech_input_error",
        detail: `${reason} Switched to server speech recognition.`,
      });
      this.setMuted(false);
    } catch (error) {
      this.handlers.onEvent?.({
        type: "speech_input_error",
        detail: `${reason} Use the message field instead.`,
      });
      this.handlers.onError?.(
        error instanceof Error ? error.message : "Could not access the microphone.",
      );
    }
  }

  private stopBrowserRecognition(): void {
    const recognition = this.browserRecognizer;
    if (!recognition) return;
    this.browserRecognizer = null;
    recognition.onend = null;
    recognition.onresult = null;
    recognition.onerror = null;
    recognition.abort();
  }

  private enqueueAudio(b64: string, rate: number): void {
    const ctx = this.playbackCtx;
    if (!ctx) return;
    const samples = base64ToInt16(b64);
    if (!samples.length) return;
    const floats = new Float32Array(samples.length);
    for (let i = 0; i < samples.length; i += 1) floats[i] = samples[i] / 32768;
    const buffer = ctx.createBuffer(1, floats.length, rate);
    buffer.copyToChannel(floats, 0);
    const node = ctx.createBufferSource();
    node.buffer = buffer;
    node.connect(ctx.destination);
    const now = ctx.currentTime;
    if (this.playTime < now) this.playTime = now + 0.05;
    node.start(this.playTime);
    this.playTime += buffer.duration;
  }

  private handleClose(reason: string): void {
    if (!this.closed) {
      this.close(reason);
    }
  }
}
