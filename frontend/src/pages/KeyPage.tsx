import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router";

import { ApiError, apiFetch } from "../api/client";
import { useKey } from "../auth/KeyContext";

export function KeyPage() {
  const { apiKey, saveKey, clearKey } = useKey();
  const navigate = useNavigate();
  const [value, setValue] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    const candidate = value.trim();
    if (candidate === "") {
      setError("Enter an API key.");
      return;
    }

    setChecking(true);
    setError(null);
    try {
      // Any protected endpoint will do: it answers 401 for a wrong key. The key is saved
      // only after the server has accepted it.
      await apiFetch("/countries?limit=1", candidate);
      saveKey(candidate);
      navigate("/");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Something went wrong.");
    } finally {
      setChecking(false);
    }
  }

  return (
    <main className="key-page">
      <form className="card key-card" onSubmit={handleSubmit}>
        <div className="key-logo" aria-hidden="true">
          ✈
        </div>
        <h1>Airport</h1>
        <p>Enter your API key to search flights, book seats and manage your orders.</p>

        <label htmlFor="api-key">API key</label>
        {/* type="password" hides the key on screen; autoComplete="off" stops the browser
            from offering to store it as a password. */}
        <input
          id="api-key"
          type="password"
          autoComplete="off"
          value={value}
          onChange={(event) => setValue(event.target.value)}
          disabled={checking}
        />

        {error !== null && (
          <p className="error" role="alert">
            {error}
          </p>
        )}

        <button type="submit" disabled={checking}>
          {checking ? "Checking…" : "Continue"}
        </button>

        {apiKey !== null && (
          <p className="hint">
            A key is already saved.{" "}
            <button type="button" className="link" onClick={clearKey}>
              Remove it
            </button>
          </p>
        )}
      </form>
    </main>
  );
}
