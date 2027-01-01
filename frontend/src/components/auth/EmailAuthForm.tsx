import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { ChevronLeft, Eye, EyeOff, Loader2 } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { formatApiErrorDetail } from "../../lib/api";
import {
  RESEND_COOLDOWN_SECONDS,
  apiErrorCode,
  checkResetCode,
  passwordProblem,
  resendSignupCode,
  retryAfterFromError,
  startEmailSignup,
  startPasswordReset,
} from "../../lib/emailAuth";

const inputClass =
  "w-full bg-white border border-gray-200 shadow-sm text-gray-900 text-sm rounded-lg px-3 py-2 " +
  "focus:outline-none focus:border-red-400 focus:ring-4 focus:ring-red-500/10 disabled:opacity-60";

const primaryButtonClass =
  "btn-gloss w-full inline-flex items-center justify-center gap-2 rounded-lg bg-red-600 hover:bg-red-700 " +
  "px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50 disabled:cursor-not-allowed";

const linkClass = "text-red-600 hover:text-red-700 font-medium disabled:opacity-50";

export type EmailMode = "signin" | "signup";

/**
 * The steps of the email flow (same shape as Blog2Video's). Every stage carries the
 * address, so stepping back or being routed back by an error never makes the user
 * retype it.
 */
type Stage =
  | { name: "credentials"; mode: EmailMode }
  | { name: "signup_code"; resendAt: number }
  | { name: "forgot_email" }
  | { name: "forgot_code"; resendAt: number }
  | { name: "forgot_password"; code: string };

const TITLES: Record<Stage["name"], string | null> = {
  credentials: null,
  signup_code: "Check your email",
  forgot_email: "Reset your password",
  forgot_code: "Check your email",
  forgot_password: "Choose a new password",
};

function resendAtFrom(seconds?: number | null) {
  return Date.now() + (seconds ?? RESEND_COOLDOWN_SECONDS) * 1000;
}

interface EmailAuthFormProps {
  /** Called once a session exists. Not called when the sign-in was diverted to the
   *  reactivation or blocked modal. */
  onSignedIn?: () => void;
  initialMode?: EmailMode;
}

/**
 * Built-in email + password sign-in: sign in, sign up with a 6-digit emailed code,
 * and reset a forgotten password with a code. Works inside in-app browsers, where
 * Google sign-in doesn't.
 */
export default function EmailAuthForm({ onSignedIn, initialMode = "signup" }: EmailAuthFormProps) {
  const { loginWithPassword, verifySignupCode, completePasswordReset } = useAuth();

  const [stage, setStage] = useState<Stage>({ name: "credentials", mode: initialMode });
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  /** Persistent, non-error note, e.g. "that address already has an account". */
  const [notice, setNotice] = useState<string | null>(null);

  const go = (next: Stage) => {
    setError(null);
    setStage(next);
  };

  const signedIn = (ok: boolean) => {
    if (ok) onSignedIn?.();
  };

  const fail = (err: unknown, fallback: string) => {
    setError(formatApiErrorDetail(err, fallback));
  };

  // ─── Step handlers ─────────────────────────────────────────────────────

  const submitCredentials = async (mode: EmailMode) => {
    const address = email.trim().toLowerCase();
    if (mode === "signup") {
      const problem = passwordProblem(password);
      if (problem) return setError(problem);
      if (password !== confirm) return setError("The passwords don't match.");
    }
    setBusy(true);
    setError(null);
    try {
      if (mode === "signup") {
        const res = await startEmailSignup(address, password);
        setCode("");
        setNotice(null);
        go({ name: "signup_code", resendAt: resendAtFrom(res.data.resend_in) });
      } else {
        signedIn(await loginWithPassword(address, password));
      }
    } catch (err) {
      if (apiErrorCode(err) === "email_already_registered") {
        // They meant to sign in. Drop the signup password rather than offering it
        // under a "Sign in" button.
        setPassword("");
        setConfirm("");
        setNotice("You already have an account with this email. Sign in below.");
        go({ name: "credentials", mode: "signin" });
      } else {
        fail(err, mode === "signup" ? "Couldn't start signing up. Please retry." : "Sign-in failed. Please retry.");
      }
    } finally {
      setBusy(false);
    }
  };

  const submitSignupCode = async () => {
    setBusy(true);
    setError(null);
    try {
      signedIn(await verifySignupCode(email.trim().toLowerCase(), code));
    } catch (err) {
      const c = apiErrorCode(err);
      fail(err, "That code didn't work. Please retry.");
      if (c === "code_attempts_exceeded" || c === "code_expired") {
        setStage({ name: "credentials", mode: "signup" });
      } else if (c === "email_already_registered") {
        setPassword("");
        setConfirm("");
        setStage({ name: "credentials", mode: "signin" });
      }
    } finally {
      setBusy(false);
    }
  };

  const resend = async (kind: "signup" | "reset") => {
    const address = email.trim().toLowerCase();
    setBusy(true);
    setError(null);
    try {
      const res = kind === "signup" ? await resendSignupCode(address) : await startPasswordReset(address);
      const resendAt = resendAtFrom(res.data.resend_in);
      setCode("");
      setStage(kind === "signup" ? { name: "signup_code", resendAt } : { name: "forgot_code", resendAt });
    } catch (err) {
      const retry = retryAfterFromError(err);
      if (retry !== null) {
        const resendAt = resendAtFrom(retry);
        setStage(kind === "signup" ? { name: "signup_code", resendAt } : { name: "forgot_code", resendAt });
      }
      if (apiErrorCode(err) === "no_pending_registration") setStage({ name: "credentials", mode: "signup" });
      fail(err, "Couldn't send a new code. Please retry.");
    } finally {
      setBusy(false);
    }
  };

  const submitForgotEmail = async () => {
    setBusy(true);
    setError(null);
    try {
      const res = await startPasswordReset(email.trim().toLowerCase());
      setCode("");
      go({ name: "forgot_code", resendAt: resendAtFrom(res.data.resend_in) });
    } catch (err) {
      const retry = retryAfterFromError(err);
      // A code was sent recently: it's still valid, so go and enter it.
      if (retry !== null) go({ name: "forgot_code", resendAt: resendAtFrom(retry) });
      else fail(err, "Couldn't send a reset code. Please retry.");
    } finally {
      setBusy(false);
    }
  };

  const submitResetCode = async () => {
    setBusy(true);
    setError(null);
    try {
      // Checked up front so a typo is caught here, not after choosing a new password.
      // This doesn't spend the code; setting the password does.
      await checkResetCode(email.trim().toLowerCase(), code);
      setPassword("");
      setConfirm("");
      go({ name: "forgot_password", code });
    } catch (err) {
      const c = apiErrorCode(err);
      fail(err, "That code didn't work. Please retry.");
      if (c === "code_attempts_exceeded" || c === "code_expired") setStage({ name: "forgot_email" });
    } finally {
      setBusy(false);
    }
  };

  const submitNewPassword = async (resetCode: string) => {
    const problem = passwordProblem(password);
    if (problem) return setError(problem);
    if (password !== confirm) return setError("The passwords don't match.");
    setBusy(true);
    setError(null);
    try {
      signedIn(await completePasswordReset(email.trim().toLowerCase(), resetCode, password));
    } catch (err) {
      const c = apiErrorCode(err);
      fail(err, "Couldn't reset your password. Please retry.");
      if (c === "code_invalid" || c === "code_expired" || c === "code_attempts_exceeded") {
        setStage({ name: "forgot_email" });
      }
    } finally {
      setBusy(false);
    }
  };

  const back = () => {
    setError(null);
    setNotice(null);
    switch (stage.name) {
      case "signup_code":
        return setStage({ name: "credentials", mode: "signup" });
      case "forgot_email":
        return setStage({ name: "credentials", mode: "signin" });
      case "forgot_code":
        return setStage({ name: "forgot_email" });
      case "forgot_password":
        return setStage({ name: "forgot_code", resendAt: 0 });
    }
  };

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    switch (stage.name) {
      case "credentials":
        return void submitCredentials(stage.mode);
      case "signup_code":
        return void submitSignupCode();
      case "forgot_email":
        return void submitForgotEmail();
      case "forgot_code":
        return void submitResetCode();
      case "forgot_password":
        return void submitNewPassword(stage.code);
    }
  };

  // ─── Render ────────────────────────────────────────────────────────────

  const title = TITLES[stage.name];
  const signup = stage.name === "credentials" && stage.mode === "signup";

  return (
    <form onSubmit={onSubmit} className="w-full flex flex-col gap-3" noValidate>
      {title && (
        <div className="relative flex items-center justify-center">
          <button
            type="button"
            onClick={back}
            disabled={busy}
            aria-label="Back"
            className="absolute left-0 rounded-full p-1 text-gray-400 hover:bg-gray-100 hover:text-gray-700 disabled:opacity-40"
          >
            <ChevronLeft size={18} />
          </button>
          <h3 className="text-sm font-semibold text-gray-900">{title}</h3>
        </div>
      )}

      {notice && stage.name === "credentials" && (
        <p className="rounded-lg bg-amber-50 border border-amber-200 px-3 py-2 text-sm text-amber-900">{notice}</p>
      )}

      {stage.name === "credentials" && (
        <>
          {/* Both choices up front, so someone with an account doesn't have to hunt
              for a link under the sign-up form. */}
          <div role="tablist" className="grid grid-cols-2 gap-1 rounded-lg bg-gray-100 p-1">
            {(["signin", "signup"] as const).map((m) => (
              <button
                key={m}
                type="button"
                role="tab"
                aria-selected={stage.mode === m}
                disabled={busy}
                onClick={() => {
                  if (stage.mode === m) return;
                  setNotice(null);
                  setConfirm("");
                  go({ name: "credentials", mode: m });
                }}
                className={`rounded-md py-1.5 text-sm font-medium transition-colors ${
                  stage.mode === m ? "bg-white text-gray-900 shadow-sm" : "text-gray-500 hover:text-gray-800"
                }`}
              >
                {m === "signin" ? "Sign in" : "Sign up"}
              </button>
            ))}
          </div>
          <Field label="Email">
            <input
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              className={inputClass}
              disabled={busy}
              required
            />
          </Field>
          <Field
            label="Password"
            aside={
              !signup && (
                <button
                  type="button"
                  className={`text-xs ${linkClass}`}
                  onClick={() => {
                    setNotice(null);
                    go({ name: "forgot_email" });
                  }}
                  disabled={busy}
                >
                  Forgot password?
                </button>
              )
            }
          >
            <PasswordInput
              value={password}
              onChange={setPassword}
              autoComplete={signup ? "new-password" : "current-password"}
              placeholder={signup ? "Choose a password" : "Your password"}
              disabled={busy}
            />
          </Field>
          {signup && (
            <>
              <Field label="Confirm password">
                <PasswordInput
                  value={confirm}
                  onChange={setConfirm}
                  autoComplete="new-password"
                  placeholder="Re-enter your password"
                  disabled={busy}
                />
              </Field>
              <p className="text-xs text-gray-400">
                At least 8 characters, with a capital letter and a symbol.
              </p>
            </>
          )}
          {error && <ErrorText>{error}</ErrorText>}
          <button
            type="submit"
            className={primaryButtonClass}
            disabled={busy || !email.trim() || !password || (signup && !confirm)}
          >
            {busy && <Loader2 size={16} className="animate-spin" />}
            {signup ? "Sign up with email" : "Sign in"}
          </button>
          <p className="text-center text-sm text-gray-500">
            {signup ? "Already have an account? " : "New to BlogHub? "}
            <button
              type="button"
              className={linkClass}
              disabled={busy}
              onClick={() => {
                setNotice(null);
                setConfirm("");
                go({ name: "credentials", mode: signup ? "signin" : "signup" });
              }}
            >
              {signup ? "Sign in" : "Create an account"}
            </button>
          </p>
        </>
      )}

      {(stage.name === "signup_code" || stage.name === "forgot_code") && (
        <>
          <p className="text-sm text-gray-500 text-center">
            We sent a 6-digit code to <span className="font-medium text-gray-800">{email.trim().toLowerCase()}</span>.
            It expires in 10 minutes.
          </p>
          <input
            type="text"
            inputMode="numeric"
            autoComplete="one-time-code"
            maxLength={6}
            value={code}
            onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
            placeholder="123456"
            className={`${inputClass} text-center text-lg tracking-[0.5em] font-mono`}
            disabled={busy}
            autoFocus
          />
          {error && <ErrorText>{error}</ErrorText>}
          <button type="submit" className={primaryButtonClass} disabled={busy || code.length !== 6}>
            {busy && <Loader2 size={16} className="animate-spin" />}
            {stage.name === "signup_code" ? "Verify and create account" : "Continue"}
          </button>
          <ResendButton
            resendAt={stage.resendAt}
            disabled={busy}
            onResend={() => resend(stage.name === "signup_code" ? "signup" : "reset")}
          />
        </>
      )}

      {stage.name === "forgot_email" && (
        <>
          <p className="text-sm text-gray-500 text-center">
            Enter your account&apos;s email and we&apos;ll send you a code to reset your password.
          </p>
          <input
            type="email"
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
            className={inputClass}
            disabled={busy}
          />
          {error && <ErrorText>{error}</ErrorText>}
          <button type="submit" className={primaryButtonClass} disabled={busy || !email.trim()}>
            {busy && <Loader2 size={16} className="animate-spin" />}
            Send reset code
          </button>
        </>
      )}

      {stage.name === "forgot_password" && (
        <>
          <Field label="New password">
            <PasswordInput
              value={password}
              onChange={setPassword}
              autoComplete="new-password"
              placeholder="Choose a new password"
              disabled={busy}
            />
          </Field>
          <Field label="Confirm new password">
            <PasswordInput
              value={confirm}
              onChange={setConfirm}
              autoComplete="new-password"
              placeholder="Re-enter your new password"
              disabled={busy}
            />
          </Field>
          <p className="text-xs text-gray-400">At least 8 characters, with a capital letter and a symbol.</p>
          {error && <ErrorText>{error}</ErrorText>}
          <button type="submit" className={primaryButtonClass} disabled={busy || !password || !confirm}>
            {busy && <Loader2 size={16} className="animate-spin" />}
            Set password and sign in
          </button>
        </>
      )}
    </form>
  );
}

function Field({ label, aside, children }: { label: string; aside?: ReactNode; children: ReactNode }) {
  return (
    <div>
      <div className="flex items-center justify-between mb-1">
        <label className="block text-xs font-medium text-gray-600">{label}</label>
        {aside}
      </div>
      {children}
    </div>
  );
}

function ErrorText({ children }: { children: ReactNode }) {
  return (
    <p role="alert" className="text-sm text-red-600">
      {children}
    </p>
  );
}

function PasswordInput({
  value,
  onChange,
  autoComplete,
  placeholder,
  disabled,
}: {
  value: string;
  onChange: (v: string) => void;
  autoComplete: string;
  placeholder: string;
  disabled?: boolean;
}) {
  const [visible, setVisible] = useState(false);
  return (
    <div className="relative">
      <input
        type={visible ? "text" : "password"}
        autoComplete={autoComplete}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className={`${inputClass} pr-9`}
        disabled={disabled}
      />
      <button
        type="button"
        onClick={() => setVisible((v) => !v)}
        aria-label={visible ? "Hide password" : "Show password"}
        className="absolute inset-y-0 right-0 flex items-center px-2.5 text-gray-400 hover:text-gray-700"
        tabIndex={-1}
      >
        {visible ? <EyeOff size={16} /> : <Eye size={16} />}
      </button>
    </div>
  );
}

function ResendButton({
  resendAt,
  disabled,
  onResend,
}: {
  resendAt: number;
  disabled: boolean;
  onResend: () => void;
}) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (resendAt <= Date.now()) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [resendAt]);

  const wait = Math.max(0, Math.ceil((resendAt - now) / 1000));
  return (
    <p className="text-center text-sm text-gray-500">
      Didn&apos;t get it?{" "}
      {wait > 0 ? (
        <span className="text-gray-400">Resend in {wait}s</span>
      ) : (
        <button type="button" className={linkClass} onClick={onResend} disabled={disabled}>
          Resend code
        </button>
      )}
    </p>
  );
}
