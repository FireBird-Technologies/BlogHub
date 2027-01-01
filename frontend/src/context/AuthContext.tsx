import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { isAxiosError } from "axios";
import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import api, { onAccountStatusError } from "../lib/api";
import { getToken, removeToken, setToken } from "../lib/auth";
import type { User } from "../types/models";

interface AuthTokenResponse {
  token: string;
}

/** Which account-state screen to show instead of a signed-in session. */
export type AccountStatus = "inactive" | "blocked";

/** The credential that was rejected, kept so reactivation can re-present it. */
type PendingCredential =
  | { kind: "id_token"; value: string }
  | { kind: "access_token"; value: string }
  | { kind: "password"; email: string; password: string };

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  signingIn: boolean;
  /** Resolves true when a session was established. False means the sign-in was
   *  diverted (a deactivated account showing the reactivation prompt), so callers
   *  must NOT navigate as though the user were signed in. */
  loginWithGoogle: (idToken: string) => Promise<boolean>;
  loginWithGoogleAccessToken: (accessToken: string) => Promise<boolean>;
  /** Email + password sign-in. Same contract as loginWithGoogle. */
  loginWithPassword: (email: string, password: string) => Promise<boolean>;
  /** Finish an email signup with the emailed 6-digit code. */
  verifySignupCode: (email: string, code: string) => Promise<boolean>;
  /** Set a new password with a reset code, then sign in with it. */
  completePasswordReset: (email: string, code: string, newPassword: string) => Promise<boolean>;
  logout: () => void;
  setUser: (u: User | null) => void;
  refreshUser: () => Promise<void>;
  loginModalOpen: boolean;
  openLoginModal: () => void;
  closeLoginModal: () => void;
  accountStatus: AccountStatus | null;
  /** True only when we still hold the credential needed to call /auth/reactivate. */
  canReactivate: boolean;
  reactivating: boolean;
  reactivateAccount: () => Promise<void>;
  dismissAccountStatus: () => void;
  /** True after a sign-in in this page session (never on a session restored from a
   *  reload). Login-only surfaces like the "What's new" popup fire on it, then consume it. */
  justLoggedIn: boolean;
  consumeJustLoggedIn: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function isUnauthorized(err: unknown): boolean {
  return isAxiosError(err) && err.response?.status === 401;
}

/** Read the `code` the backend attaches to a 403 for a blocked/deleted account. */
export function accountStatusFromError(err: unknown): AccountStatus | null {
  if (!isAxiosError(err) || err.response?.status !== 403) return null;
  const detail = (err.response?.data as { detail?: unknown } | undefined)?.detail;
  const code =
    detail && typeof detail === "object"
      ? (detail as { code?: unknown }).code
      : undefined;
  if (code === "account_blocked") return "blocked";
  if (code === "account_inactive") return "inactive";
  return null;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [signingIn, setSigningIn] = useState(false);
  const [loginModalOpen, setLoginModalOpen] = useState(false);
  const [accountStatus, setAccountStatus] = useState<AccountStatus | null>(null);
  const [pendingCredential, setPendingCredential] = useState<PendingCredential | null>(null);
  const [reactivating, setReactivating] = useState(false);
  const [justLoggedIn, setJustLoggedIn] = useState(false);

  const openLoginModal = useCallback(() => setLoginModalOpen(true), []);
  const closeLoginModal = useCallback(() => setLoginModalOpen(false), []);
  const consumeJustLoggedIn = useCallback(() => setJustLoggedIn(false), []);

  useEffect(() => {
    const token = getToken();
    if (!token) {
      setLoading(false);
      return;
    }
    api
      .get<User>("/api/me", { skipAuthRedirect: true })
      .then((res) => setUser(res.data))
      .catch((err) => {
        if (isUnauthorized(err) && getToken() === token) {
          removeToken();
        }
      })
      .finally(() => setLoading(false));
  }, []);

  /**
   * Shared tail of every sign-in: POST for our JWT, load /api/me, and route a
   * blocked or self-deleted account to its modal instead of reporting an error.
   * `credential` is held for the deleted case so reactivation can re-present it.
   */
  const runSignIn = useCallback(
    async (path: string, body: object, credential: PendingCredential | null) => {
      setSigningIn(true);
      let issuedToken: string | null = null;
      try {
        const res = await api.post<AuthTokenResponse>(path, body, { skipAuthRedirect: true });
        issuedToken = res.data.token;
        setToken(issuedToken);
        const me = await api.get<User>("/api/me", { skipAuthRedirect: true });
        setUser(me.data);
        setJustLoggedIn(true);
        return true;
      } catch (err) {
        if (issuedToken && isUnauthorized(err) && getToken() === issuedToken) {
          removeToken();
        }
        // Neither a blocked nor a self-deleted account is an error to report under the
        // sign-in button — both get their own modal.
        const status = accountStatusFromError(err);
        if (status) {
          setPendingCredential(credential);
          setAccountStatus(status);
          setLoginModalOpen(false);
          return false;
        }
        throw err;
      } finally {
        setSigningIn(false);
      }
    },
    []
  );

  const loginWithGoogle = useCallback(
    (idToken: string) =>
      runSignIn("/auth/google/id-token", { id_token: idToken }, { kind: "id_token", value: idToken }),
    [runSignIn]
  );

  const loginWithGoogleAccessToken = useCallback(
    (accessToken: string) =>
      runSignIn(
        "/auth/google/token",
        { access_token: accessToken },
        { kind: "access_token", value: accessToken }
      ),
    [runSignIn]
  );

  const loginWithPassword = useCallback(
    (email: string, password: string) =>
      runSignIn("/auth/email/login", { email, password }, { kind: "password", email, password }),
    [runSignIn]
  );

  // A brand-new account can't be deleted or blocked, so there is nothing to hold.
  const verifySignupCode = useCallback(
    (email: string, code: string) =>
      runSignIn("/auth/email/register/verify", { email, code }, null),
    [runSignIn]
  );

  // The password is changed even when the account turns out to be deleted, so the
  // new one is what reactivation re-presents.
  const completePasswordReset = useCallback(
    (email: string, code: string, newPassword: string) =>
      runSignIn(
        "/auth/password/forgot/complete",
        { email, code, new_password: newPassword },
        { kind: "password", email, password: newPassword }
      ),
    [runSignIn]
  );

  const reactivateAccount = useCallback(async () => {
    if (!pendingCredential) return;
    setReactivating(true);
    try {
      const body =
        pendingCredential.kind === "password"
          ? { email: pendingCredential.email, password: pendingCredential.password }
          : pendingCredential.kind === "id_token"
            ? { id_token: pendingCredential.value }
            : { access_token: pendingCredential.value };
      const res = await api.post<AuthTokenResponse>("/auth/reactivate", body, {
        skipAuthRedirect: true,
      });
      setToken(res.data.token);
      const me = await api.get<User>("/api/me", { skipAuthRedirect: true });
      setUser(me.data);
      setJustLoggedIn(true);
      setAccountStatus(null);
      setPendingCredential(null);
    } finally {
      setReactivating(false);
    }
  }, [pendingCredential]);

  const dismissAccountStatus = useCallback(() => {
    setAccountStatus(null);
    setPendingCredential(null);
  }, []);

  const queryClient = useQueryClient();
  const navigate = useNavigate();

  // Client-side navigation (not a full reload) so the publications cache survives
  // logout and the landing page renders instantly. The effect below refreshes it.
  const logout = useCallback(() => {
    removeToken();
    setUser(null);
    navigate("/", { replace: true });
  }, [navigate]);

  // Cached publications carry per-viewer fields (is_upvoted) and some queries are
  // private to the signed-in user. When the signed-in user changes (login, logout,
  // account switch, blocked mid-session), drop private data and mark everything
  // else stale: pages keep showing the cached lists and refetch in the background,
  // so there is no loading spinner. The first resolution after page load is skipped,
  // since every query fetched so far already sent the stored token.
  const prevUserId = useRef<string | null | undefined>(undefined);
  useEffect(() => {
    if (loading) return;
    const id = user?.id ?? null;
    if (prevUserId.current === undefined) {
      prevUserId.current = id;
      return;
    }
    if (prevUserId.current === id) return;
    prevUserId.current = id;
    queryClient.removeQueries({ queryKey: ["featured", "my-bookings"] });
    queryClient.removeQueries({ queryKey: ["featured", "my-emails"] });
    queryClient.invalidateQueries();
  }, [user?.id, loading, queryClient]);

  const refreshUser = useCallback(async () => {
    try {
      const res = await api.get<User>("/api/me", { skipAuthRedirect: true });
      setUser(res.data);
    } catch (err) {
      if (isUnauthorized(err)) {
        removeToken();
        setUser(null);
      }
      const status = accountStatusFromError(err);
      if (status) {
        removeToken();
        setUser(null);
        setAccountStatus(status);
      }
    }
  }, []);

  // An operator can block a user mid-session. The interceptor spots the 403 on any
  // request and hands it here, so the user gets an explanation rather than a page
  // that has quietly stopped working.
  useEffect(() => {
    return onAccountStatusError((status) => {
      removeToken();
      setUser(null);
      // Nothing to reactivate with: they were already signed in, not signing in.
      setPendingCredential(null);
      setAccountStatus(status);
    });
  }, []);

  return (
    <AuthContext.Provider value={{ user, loading, signingIn, loginWithGoogle, loginWithGoogleAccessToken, loginWithPassword, verifySignupCode, completePasswordReset, logout, setUser, refreshUser, loginModalOpen, openLoginModal, closeLoginModal, accountStatus, canReactivate: pendingCredential !== null, reactivating, reactivateAccount, dismissAccountStatus, justLoggedIn, consumeJustLoggedIn }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be inside AuthProvider");
  return ctx;
}
