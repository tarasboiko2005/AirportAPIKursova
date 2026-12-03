import { useEffect, useRef, useState, type FormEvent } from "react";

import { useAssistant } from "../hooks/useAssistant";

// The server accepts questions up to this length.
const MAX_LENGTH = 1000;

const EXAMPLES = [
  "Which flights go from KBP to WAW?",
  "What is the weather in London?",
  "What are my orders?",
];

export function AssistantWidget() {
  const [open, setOpen] = useState(false);
  // The connection is made the first time the chat is opened and kept while the page is used.
  const [everOpened, setEverOpened] = useState(false);
  const [draft, setDraft] = useState("");
  const { status, messages, waiting, send, reconnect } = useAssistant(everOpened);
  const endOfMessages = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endOfMessages.current?.scrollIntoView({ block: "end" });
  }, [messages, waiting, open]);

  function toggle() {
    setOpen((current) => !current);
    setEverOpened(true);
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    send(draft);
    setDraft("");
  }

  if (!open) {
    return (
      <button
        type="button"
        className="assistant-toggle"
        onClick={toggle}
        aria-label="Ask the assistant"
        title="Ask the assistant"
      >
        <span aria-hidden="true">💬</span>
      </button>
    );
  }

  return (
    <div className="assistant-window" role="dialog" aria-label="Assistant chat">
      <div className="assistant-head">
        <strong>Assistant</strong>
        <button type="button" className="link" onClick={toggle} aria-label="Close the chat">
          ✕
        </button>
      </div>

      <div className="assistant-messages">
        {messages.length === 0 && (
          <div className="assistant-intro">
            <p>
              Ask about flights, free seats, airport weather or your orders. I cannot book or pay,
              please use the website for that.
            </p>
            {status === "ready" &&
              EXAMPLES.map((example) => (
                <button
                  key={example}
                  type="button"
                  className="chip"
                  onClick={() => send(example)}
                  disabled={waiting}
                >
                  {example}
                </button>
              ))}
          </div>
        )}

        {messages.map((message) => (
          <p key={message.id} className={`bubble ${message.role}`}>
            {message.text}
          </p>
        ))}

        {waiting && <p className="bubble assistant typing">Thinking…</p>}
        {status === "connecting" && <p className="hint">Connecting…</p>}
        {status === "disconnected" && (
          <p className="hint">
            Disconnected.{" "}
            <button type="button" className="link" onClick={reconnect}>
              Reconnect
            </button>
          </p>
        )}
        <div ref={endOfMessages} />
      </div>

      <form className="assistant-form" onSubmit={handleSubmit}>
        <input
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          maxLength={MAX_LENGTH}
          placeholder="Type your question"
          aria-label="Your question"
          disabled={status !== "ready"}
        />
        <button type="submit" disabled={status !== "ready" || waiting || draft.trim() === ""}>
          Send
        </button>
      </form>
    </div>
  );
}
