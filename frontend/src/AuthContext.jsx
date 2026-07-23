import { createContext, useContext, useState, useCallback, useEffect, useRef } from "react";
import { api } from "./api";

const AuthCtx = createContext(null);

export function AuthProvider({ children }) {
  const [loginToken, setLoginToken] = useState(null);
  const [contexts, setContexts] = useState([]);
  const [session, setSession] = useState(() => {
    const raw = sessionStorage.getItem("agencydesk_session");
    return raw ? JSON.parse(raw) : null;
  });
  const sessionRef = useRef(session);
  sessionRef.current = session;

  const login = useCallback(async (email, password) => {
    const res = await api.login(email, password);
    if (res.mfa_required) {
      // Password was correct, but this account has 2FA on - hand back the
      // challenge instead of a real identity. No context/login state is
      // set yet; that only happens once verify2FA succeeds.
      return { mfaRequired: true, mfaToken: res.mfa_token };
    }
    setLoginToken(res.login_token);
    setContexts(res.contexts);
    return { contexts: res.contexts, loginToken: res.login_token };
  }, []);

  const completeMfaLogin = useCallback(async (mfaToken, code) => {
    const res = await api.verify2FA(mfaToken, code);
    setLoginToken(res.login_token);
    setContexts(res.contexts);
    return { contexts: res.contexts, loginToken: res.login_token };
  }, []);

  const loginWithToken = useCallback(async (loginTokenFromInvite) => {
    const res = await api.listContexts(loginTokenFromInvite);
    setLoginToken(loginTokenFromInvite);
    setContexts(res.contexts);
    return { contexts: res.contexts, loginToken: loginTokenFromInvite };
  }, []);

  const selectContext = useCallback(async (ctx, tokenOverride) => {
    const tokenToUse = tokenOverride || loginToken;
    const res = await api.selectContext(tokenToUse, {
      kind: ctx.kind, agency_id: ctx.agency_id, client_id: ctx.client_id,
    });
    const s = { ...res, agency_name: ctx.agency_name, client_name: ctx.client_name };
    sessionStorage.setItem("agencydesk_session", JSON.stringify(s));
    setSession(s);
  }, [loginToken]);

  const logout = useCallback(() => {
    sessionStorage.removeItem("agencydesk_session");
    setSession(null);
    setLoginToken(null);
    setContexts([]);
  }, []);

  // A session token bakes in the role/status at the moment it's issued -
  // if an admin promotes/demotes someone, or puts them on standby/removes
  // them, that change sits inert in the browser until a fresh token comes
  // in. Rather than making everyone log out and back in for a role change
  // to "take", quietly refresh the token in the background: same session,
  // just re-verified against the current membership row. If access has
  // actually been revoked (fully removed), the backend returns 401 and we
  // log the person out cleanly instead of leaving them on a dead session.
  useEffect(() => {
    const interval = setInterval(async () => {
      const current = sessionRef.current;
      if (!current) return;
      try {
        const res = await api.refreshSession(current.access_token);
        const refreshed = { ...current, ...res };
        sessionStorage.setItem("agencydesk_session", JSON.stringify(refreshed));
        setSession(refreshed);
      } catch {
        sessionStorage.removeItem("agencydesk_session");
        setSession(null);
      }
    }, 6000);
    return () => clearInterval(interval);
  }, []);

  return (
    <AuthCtx.Provider value={{ loginToken, contexts, session, login, completeMfaLogin, loginWithToken, selectContext, logout }}>
      {children}
    </AuthCtx.Provider>
  );
}

export function useAuth() {
  return useContext(AuthCtx);
}
