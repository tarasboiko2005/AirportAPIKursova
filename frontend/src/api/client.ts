// The only place that talks to the backend. Every screen goes through apiFetch, so the
// X-API-Key header and the error messages are handled in one place.

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

// The chat WebSocket lives on the same server: http://host becomes ws://host, https becomes wss.
export const ASSISTANT_URL = `${API_URL.replace(/^http/, "ws")}/ws/assistant`;

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

// The backend always answers errors as {"detail": ...}. For validation errors (422) detail
// is a list of problems, which is too technical to show, so a short sentence is used instead.
function messageFor(status: number, detail: unknown, retryAfter: string | null): string {
  switch (status) {
    case 401:
      return "Invalid API key. Enter a valid key.";
    case 429: {
      const seconds = Number(retryAfter);
      return seconds > 0
        ? `Too many requests. Try again in ${seconds} seconds.`
        : "Too many requests. Try again in a moment.";
    }
    case 422:
      return "Some of the entered data is invalid.";
    case 503:
      return typeof detail === "string" ? detail : "The service is temporarily unavailable.";
    default:
      return typeof detail === "string" ? detail : `Request failed (error ${status}).`;
  }
}

export async function apiFetch<T>(
  path: string,
  apiKey: string,
  options: RequestInit = {},
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...options.headers,
        "X-API-Key": apiKey,
      },
    });
  } catch {
    // fetch rejects only when no answer arrived at all: the server is down or CORS blocked it.
    throw new ApiError(0, "Cannot reach the server. Check that the API is running.");
  }

  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new ApiError(
      response.status,
      messageFor(response.status, body?.detail, response.headers.get("Retry-After")),
    );
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}
