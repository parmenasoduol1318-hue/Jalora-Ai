import { useEffect, useRef, useState } from "react";
import { LiveVoiceCall, type LiveEvent } from "../lib/voiceLive";

interface Turn {
  who: "user" | "agent" | "tool";
  text: string;
}

/* Phase 1: start and drive a live in-app voice call with the assistant. */
export function LiveCallView({
  onToast,
  conversationId,
  onActiveChange,
  onConnectingChange,
}: {
  t?: (k: string) => string;
  onToast: (m: string, e?: boolean) => void;
  conversationId?: string | null;
  onActiveChange?: (active: boolean) => void;
  onConnectingChange?: (connecting: boolean) => void;
}) {
  const callRef = useRef<LiveVoiceCall | null>(null);
  const [active, setActive] = useState(false);
  const [connecting, setConnecting] = useState(false);
  const [browserInput, setBrowserInput] = useState(false);
  const [status, setStatus] = useState("");
  const [levels, setLevels] = useState(0);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [pending, setPending] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [ended, setEnded] = useState<string | null>(null);
  const [lastCallId, setLastCallId] = useState<string | null>(null);

  useEffect(() => () => callRef.current?.close("unmount"), []);

  const pushTurn = (who: Turn["who"], text: string) =>
    setTurns((prev) => [...prev, { who, text }]);

  const handleEvent = (event: LiveEvent) => {
    switch (event.type) {
      case "ready":
        if (typeof event.call_id === "string") setLastCallId(event.call_id);
        setStatus("Connected - listening");
        break;
      case "speech_input_mode":
        setBrowserInput(event.provider === "browser");
        setStatus(event.provider === "browser"
          ? "Connected - browser speech recognition"
          : "Connected - server speech recognition");
        break;
      case "speech_input_error":
        setStatus(String(event.detail ?? "Speech input needs attention."));
        onToast(String(event.detail ?? "Speech input needs attention."), true);
        break;
      case "turn_status":
        setStatus(event.status === "processing"
          ? "Jalora is thinking..."
          : "Finishing response audio...");
        break;
      case "user":
        pushTurn("user", String(event.text));
        break;
      case "agent":
        pushTurn("agent", String(event.text));
        setStatus("Jalora is responding...");
        break;
      case "greeting":
        pushTurn("agent", String(event.text));
        setStatus("Jalora is greeting you...");
        break;
      case "browser_speech_start":
        setStatus("Jalora is speaking...");
        break;
      case "playback_finished":
        setStatus("Connected - listening");
        break;
      case "stt_empty":
        setStatus("I couldn't make out that speech. Try again or type a message.");
        break;
      case "stt_error":
        setStatus(String(event.detail ?? "Speech recognition is unavailable."));
        break;
      case "tool_result":
        pushTurn("tool", "tool: " + String(event.name ?? ""));
        break;
      case "provider_fallback":
        setStatus("switching provider (" + String(event.provider ?? "") + ")");
        break;
      case "needs_confirmation":
        setPending(String(event.question ?? "Should I go ahead?"));
        break;
      case "ended":
        if (typeof event.call_id === "string") setLastCallId(event.call_id);
        setEnded(String(event.summary ?? "Call ended."));
        setActive(false);
        onActiveChange?.(false);
        setStatus("");
        break;
      case "tts_error":
        setStatus("Using browser speech playback.");
        break;
      default:
        break;
    }
  };

  const start = async (callId?: string | null) => {
    if (connecting) return;
    setEnded(null);
    setTurns([]);
    setPending(null);
    setBrowserInput(false);
    const call = new LiveVoiceCall("a natural two-way conversation", {
      onEvent: handleEvent,
      onMicLevel: (level) => setLevels(level),
      onClose: () => {
        setActive(false);
        setConnecting(false);
        onActiveChange?.(false);
        onConnectingChange?.(false);
        setStatus("");
        if (callRef.current?.currentCallId) {
          setLastCallId(callRef.current.currentCallId);
        }
        callRef.current = null;
      },
      onError: (m) => onToast(m, true),
    }, conversationId, callId);
    callRef.current = call;
    setConnecting(true);
    onConnectingChange?.(true);
    setStatus("connecting...");
    try {
      await call.connect();
      setActive(true);
      setConnecting(false);
      onActiveChange?.(true);
      onConnectingChange?.(false);
    } catch (err) {
      call.close("failed");
      callRef.current = null;
      setConnecting(false);
      onConnectingChange?.(false);
      onToast(err instanceof Error ? err.message : "Could not start the call.", true);
    }
  };

  const hangup = () => {
    callRef.current?.hangup();
    callRef.current = null;
    setActive(false);
    onActiveChange?.(false);
    setStatus("");
    setPending(null);
  };

  const confirmPending = (yes: boolean) => {
    callRef.current?.confirm(yes);
    setPending(null);
  };

  const sendDraft = () => {
    const text = draft.trim();
    if (!text) return;
    callRef.current?.sendText(text);
    setDraft("");
  };

  return (
    <div className="call-panel in_progress" style={{ marginBottom: 16 }}>
      <div className="call-head">
        <span className="call-phone">🎙 Live call</span>
        {status && <span className="call-purpose">{status}</span>}
        {active ? (
          <>
            {!browserInput && (
              <button className="btn small" onClick={() => callRef.current?.finishUtterance()}>
                Done talking
              </button>
            )}
            <button className="btn small danger" onClick={hangup}>
              Hang up
            </button>
          </>
        ) : (
          <>
            <button
              className="btn small primary"
              disabled={connecting}
              onClick={() => void start(lastCallId)}
            >
              {connecting
                ? "Connecting..."
                : lastCallId ? "Reconnect voice session" : "Start live call"}
            </button>
            {lastCallId && (
              <button className="btn small" onClick={() => void start(null)}>
                New call
              </button>
            )}
          </>
        )}
        {active && (
          <span className="call-mock" title="microphone level">
            {"▁▂▃▄▅▆▇"[Math.min(6, Math.floor(levels * 7))] ?? "▁"}
          </span>
        )}
      </div>

      {pending && (
        <div className="error-bubble" style={{ marginTop: 8 }}>
          {pending}
          <div className="row gap" style={{ marginTop: 8 }}>
            <button className="btn small primary" onClick={() => confirmPending(true)}>
              Yes, go ahead
            </button>
            <button className="btn small" onClick={() => confirmPending(false)}>
              No
            </button>
          </div>
        </div>
      )}

      {ended && <div className="call-summary">{ended}</div>}

      {active && (
        <div className="row gap" style={{ marginTop: 8 }}>
          <input
            value={draft}
            placeholder="Or type a message..."
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") sendDraft();
            }}
            style={{ flex: 1 }}
          />
          <button className="btn small" onClick={sendDraft}>
            Send
          </button>
        </div>
      )}

      {turns.length > 0 && (
        <div className={`call-transcript${active ? " live" : ""}`}>
          {turns.map((turn, i) => (
            <div key={i} className={`turn ${turn.who}`}>
              <span className="turn-who">
                {turn.who === "agent" ? "◆" : turn.who === "user" ? "🧑" : "🔧"}
              </span>
              <span className="turn-text">{turn.text}</span>
            </div>
          ))}
          {active && <span className="turn-live" />}
        </div>
      )}
    </div>
  );
}

export default LiveCallView;
