import { isAxiosError } from "axios";
import api from "./api";

/** Seconds between code resends; matches RESEND_COOLDOWN_SECONDS on the backend. */
export const RESEND_COOLDOWN_SECONDS = 60;

interface CodeSentResponse {
  status: "code_sent";
  expires_in: number;
  resend_in: number;
}

// These calls need no session, and a 401 from them means "wrong password", not
// "your session expired", so none of them may trigger the forced logout.
const opts = { skipAuthRedirect: true } as const;

export const startEmailSignup = (email: string, password: string, name?: string) =>
  api.post<CodeSentResponse>("/auth/email/register/start", { email, password, name }, opts);

export const resendSignupCode = (email: string) =>
  api.post<CodeSentResponse>("/auth/email/register/resend", { email }, opts);

export const startPasswordReset = (email: string) =>
  api.post<CodeSentResponse>("/auth/password/forgot/start", { email }, opts);

export const checkResetCode = (email: string, code: string) =>
  api.post<{ status: string }>("/auth/password/forgot/check", { email, code }, opts);

/** The machine-readable `code` the auth endpoints put in a structured `detail`. */
export function apiErrorCode(err: unknown): string | null {
  if (!isAxiosError(err)) return null;
  const detail = (err.response?.data as { detail?: unknown } | undefined)?.detail;
  if (detail && typeof detail === "object" && !Array.isArray(detail)) {
    const code = (detail as { code?: unknown }).code;
    return typeof code === "string" ? code : null;
  }
  return null;
}

/** For a 409 wrong_auth_provider: which provider owns the address. */
export function wrongProviderFromError(err: unknown): string | null {
  if (apiErrorCode(err) !== "wrong_auth_provider" || !isAxiosError(err)) return null;
  const detail = (err.response?.data as { detail?: { provider?: unknown } }).detail;
  return typeof detail?.provider === "string" ? detail.provider : null;
}

/** Seconds from a 429 resend_too_soon, if that's what this is. */
export function retryAfterFromError(err: unknown): number | null {
  if (apiErrorCode(err) !== "resend_too_soon" || !isAxiosError(err)) return null;
  const detail = (err.response?.data as { detail?: { retry_after?: unknown } }).detail;
  return typeof detail?.retry_after === "number" ? detail.retry_after : null;
}

/**
 * Mirrors the backend's password policy for instant feedback. The backend is the
 * authority; this only saves a round trip. Returns the first unmet rule, or null.
 */
export function passwordProblem(password: string): string | null {
  if (password.length < 8) return "Use at least 8 characters.";
  if (!/[A-Z]/.test(password)) return "Include at least one capital letter.";
  if (!/[^A-Za-z0-9]/.test(password)) return "Include at least one symbol, such as ! or #.";
  return null;
}
