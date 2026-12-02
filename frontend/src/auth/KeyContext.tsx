import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";

import { ApiError, apiFetch } from "../api/client";

const STORAGE_NAME = "airport.apiKey";

interface KeyContextValue {
  apiKey: string | null;
  saveKey: (key: string) => void;
  clearKey: () => void;
  // Like apiFetch, but with the saved key. A 401 means the saved key stopped working
  // (disabled or replaced), so it is forgotten and the user is sent to the key screen.
  request: <T>(path: string, options?: RequestInit) => Promise<T>;
}

const KeyContext = createContext<KeyContextValue | null>(null);

export function KeyProvider({ children }: { children: ReactNode }) {
  // localStorage keeps the key between visits. It is readable by any script on this site,
  // which is acceptable here: the key is a client identifier, not a user password.
  const [apiKey, setApiKey] = useState<string | null>(() => localStorage.getItem(STORAGE_NAME));

  const saveKey = useCallback((key: string) => {
    localStorage.setItem(STORAGE_NAME, key);
    setApiKey(key);
  }, []);

  const clearKey = useCallback(() => {
    localStorage.removeItem(STORAGE_NAME);
    setApiKey(null);
  }, []);

  const request = useCallback(
    async <T,>(path: string, options?: RequestInit): Promise<T> => {
      if (apiKey === null) {
        throw new ApiError(401, "Enter your API key first.");
      }
      try {
        return await apiFetch<T>(path, apiKey, options);
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) {
          clearKey();
        }
        throw error;
      }
    },
    [apiKey, clearKey],
  );

  const value = useMemo(
    () => ({ apiKey, saveKey, clearKey, request }),
    [apiKey, saveKey, clearKey, request],
  );
  return <KeyContext.Provider value={value}>{children}</KeyContext.Provider>;
}

export function useKey(): KeyContextValue {
  const value = useContext(KeyContext);
  if (value === null) {
    throw new Error("useKey must be used inside KeyProvider");
  }
  return value;
}
