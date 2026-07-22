import { createContext, useContext, useState, useCallback } from "react";
import { api } from "./api";

const AuthCtx = createContext(null);

export function AuthProvider({ children }) {
  const [loginToken, setLoginToken] = useState(null);
  const [contexts, setContexts] = useState([]);
  const [session, setSession] = useState(() => {
    const raw = sessionStorage.getItem("agencydesk_session");
    return raw ? JSON.parse(raw) : null;
  });

  const login = useCallback(async (email, password) => {
    const res = await api.login(email, password);
    setLoginToken(res.login_token);
    setContexts(res.contexts);
    // Return the token directly (not via state) so callers that immediately
    // need to select a context don't hit React's async state-update delay -
    // that stale-closure gap was exactly what caused the "Missing token"
    // error on the very first sign-in attempt.
    return { contexts: res.contexts, loginToken: res.login_token };
  }, []);

  const loginWithToken = useCallback(async (loginTokenFromInvite) => {
    // Used right after accepting an invite: we already have a valid login
    // token (returned by /invites/accept) without ever asking for a
    // password, so just fetch this identity's contexts directly instead of
    // sending them back through the credentials form.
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

  return (
    <AuthCtx.Provider value={{ loginToken, contexts, session, login, loginWithToken, selectContext, logout }}>
      {children}
    </AuthCtx.Provider>
  );
}

export function useAuth() {
  return useContext(AuthCtx);
}
