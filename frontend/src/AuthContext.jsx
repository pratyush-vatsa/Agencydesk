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
  const [platformToken, setPlatformToken] = useState(() => sessionStorage.getItem("agencydesk_platform_token"));
  const sessionRef = useRef(session);
  sessionRef.current = session;

  const login = useCallback(async (email, password) => {
    const res = await api.login(email, password);
    if (res.mfa_required) {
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

  const enterPlatform = useCallback(async (tokenOverride) => {
    // Prefer whatever's already valid right now: a live agency/client
    // session token works directly (the backend re-verifies is_superadmin
    // against the DB), so a superadmin who's already signed into their own
    // agency doesn't need a separate login-token round trip at all - this
    // is what makes the sidebar's "Platform Admin" link work even after a
    // page refresh, when the original short-lived login token is long gone.
    const tokenToUse = tokenOverride || sessionRef.current?.access_token || loginToken;
    const res = await api.createPlatformSession(tokenToUse);
    sessionStorage.setItem("agencydesk_platform_token", res.platform_token);
    setPlatformToken(res.platform_token);
    return res.platform_token;
  }, [loginToken]);

  const exitPlatform = useCallback(() => {
    sessionStorage.removeItem("agencydesk_platform_token");
    setPlatformToken(null);
  }, []);

  const logout = useCallback(() => {
    sessionStorage.removeItem("agencydesk_session");
    sessionStorage.removeItem("agencydesk_platform_token");
    setSession(null);
    setPlatformToken(null);
    setLoginToken(null);
    setContexts([]);
  }, []);

  useEffect(() => {
    const interval = setInterval(async () => {
      const current = sessionRef.current;
      if (!current) return;
      try {
        const res = await api.refreshSession(current.access_token);
        const refreshed = { ...current, ...res };
        sessionStorage.setItem("agencydesk_session", JSON.stringify(refreshed));
        setSession(refreshed);
      } catch (err) {
        // Only a genuine 401 from the server means access was actually
        // revoked (role changed, membership removed, agency suspended,
        // account deleted). Anything else - a network blip, the backend
        // dev server auto-reloading after a code change, a request that
        // timed out because the tab was backgrounded - has no .status at
        // all (the request never got a real response) and should just be
        // retried on the next tick, not treated as "log this person out."
        // This was a real bug: any transient failure was previously
        // force-logging people out of a perfectly valid session.
        if (err?.status === 401) {
          sessionStorage.removeItem("agencydesk_session");
          setSession(null);
        }
      }
    }, 6000);
    return () => clearInterval(interval);
  }, []);

  return (
    <AuthCtx.Provider value={{
      loginToken, contexts, session, platformToken,
      login, completeMfaLogin, loginWithToken, selectContext, logout,
      enterPlatform, exitPlatform,
    }}>
      {children}
    </AuthCtx.Provider>
  );
}

export function useAuth() {
  return useContext(AuthCtx);
}
