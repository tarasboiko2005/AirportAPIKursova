import { useCallback, useEffect, useRef, useState } from "react";

import { ASSISTANT_URL } from "../api/client";
import { useKey } from "../auth/KeyContext";

export interface ChatMessage {
  id: number;
  role: "user" | "assistant" | "error";
  text: string;
}

export type ChatStatus = "idle" | "connecting" | "ready" | "disconnected";

// Messages the server sends (see the protocol in the README).
type ServerMessage =
  | { type: "ready" }
  | { type: "answer"; text: string }
  | { type: "error"; detail: string };

// Close code 1008 means "policy violation": the server refused our API key.
const KEY_REJECTED = 1008;

// Talks to /ws/assistant. The socket is opened only when `enabled` becomes true (the first time
// the chat is opened) and is closed when the component using the hook goes away.
export function useAssistant(enabled: boolean) {
  const { apiKey, clearKey } = useKey();
  const [status, setStatus] = useState<ChatStatus>("idle");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [waiting, setWaiting] = useState(false);
  // Changing this number makes the effect below open a fresh connection ("Reconnect").
  const [attempt, setAttempt] = useState(0);
  const socket = useRef<WebSocket | null>(null);
  const nextId = useRef(1);

  const addMessage = useCallback((role: ChatMessage["role"], text: string) => {
    setMessages((current) => [...current, { id: nextId.current++, role, text }]);
  }, []);

  useEffect(() => {
    if (!enabled || apiKey === null) return;

    const ws = new WebSocket(ASSISTANT_URL);
    socket.current = ws;
    // React may run this effect twice in development; events of a socket that was already
    // replaced must not change the screen.
    let stale = false;
    setStatus("connecting");
    setWaiting(false);

    // The key goes in the first message, not in the address, so it never lands in server logs.
    ws.onopen = () => ws.send(JSON.stringify({ type: "auth", api_key: apiKey }));

    ws.onmessage = (event) => {
      if (stale) return;
      const message = JSON.parse(event.data) as ServerMessage;
      if (message.type === "ready") {
        setStatus("ready");
      } else if (message.type === "answer") {
        addMessage("assistant", message.text);
        setWaiting(false);
      } else {
        addMessage("error", message.detail);
        setWaiting(false);
      }
    };

    ws.onclose = (event) => {
      if (stale) return;
      setStatus("disconnected");
      setWaiting(false);
      if (event.code === KEY_REJECTED) {
        // Same as a 401 on a normal request: the saved key no longer works.
        clearKey();
      } else {
        addMessage("error", "The connection to the assistant was lost.");
      }
    };

    return () => {
      stale = true;
      ws.close();
    };
  }, [enabled, apiKey, attempt, addMessage, clearKey]);

  const send = useCallback(
    (text: string) => {
      const ws = socket.current;
      const question = text.trim();
      if (ws === null || ws.readyState !== WebSocket.OPEN || question === "" || waiting) return;
      addMessage("user", question);
      setWaiting(true);
      ws.send(JSON.stringify({ type: "message", text: question }));
    },
    [addMessage, waiting],
  );

  const reconnect = useCallback(() => setAttempt((current) => current + 1), []);

  return { status, messages, waiting, send, reconnect };
}
