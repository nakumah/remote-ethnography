import type { Session, SessionResponse } from "./types";

/** Fetch and validate the authenticated session and its CSRF token. */
export async function getSession(): Promise<Session> {
  const response = await api<SessionResponse>("/auth/session");
  const username = response.username ?? response.user?.username;
  if (!username || !response.csrf_token) throw new Error("The service returned an invalid session. Please try again.");
  return { username, csrf_token: response.csrf_token };
}

/** An API failure with its HTTP status for authentication and error handling. */
export class ApiError extends Error {
  /** Preserve the service's error message and response status. */
  constructor(message: string, public status: number) {
    super(message);
  }
}

/** Send a same-origin API request, adding CSRF and reporting service errors. */
export async function apiResponse(path: string, options: RequestInit = {}, csrf?: string): Promise<Response> {
  const headers = new Headers(options.headers);
  if (typeof options.body === "string" && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  if (csrf) headers.set("X-CSRF-Token", csrf);
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      ...options,
      headers,
      credentials: "same-origin",
    });
  } catch {
    throw new Error("Cannot reach the local service. Check that it is running and try again.");
  }
  if (!response.ok) {
    let message = `Request failed (${response.status}). Please try again.`;
    try {
      const body: unknown = await response.json();
      if (body && typeof body === "object" && "detail" in body && typeof body.detail === "string") {
        message = body.detail;
      }
    } catch {
      // The service may return a non-JSON error.
    }
    throw new ApiError(message, response.status);
  }
  return response;
}

/** Request JSON from the API, treating a 204 response as an empty result. */
export async function api<T>(path: string, options: RequestInit = {}, csrf?: string): Promise<T> {
  const response = await apiResponse(path, options, csrf);
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

/** Convert an unknown error into a message suitable for the interface. */
export function errorText(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong. Please try again.";
}

