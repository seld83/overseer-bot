import axios from "axios";
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

export const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const TOKEN_KEY = "overseer_token";

export const http = axios.create({ baseURL: API });
http.interceptors.request.use((c) => {
  const t = localStorage.getItem(TOKEN_KEY);
  if (t) c.headers.Authorization = `Bearer ${t}`;
  return c;
});

export const errMsg = (e) => {
  const d = e?.response?.data?.detail;
  if (Array.isArray(d)) return d.map((x) => x.msg).join(", ");
  if (d && typeof d === "object") return d.message || "Something went wrong";
  return d || e?.message || "Something went wrong";
};

const AuthContext = createContext(null);
export const MeContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(undefined);
  const refresh = useCallback(async () => {
    if (!localStorage.getItem(TOKEN_KEY)) return setUser(null);
    try { setUser((await http.get("/auth/me")).data); }
    catch { localStorage.removeItem(TOKEN_KEY); setUser(null); }
  }, []);
  useEffect(() => { refresh(); }, [refresh]);
  const signIn = useCallback(async (token) => { localStorage.setItem(TOKEN_KEY, token); await refresh(); }, [refresh]);
  const signOut = useCallback(() => { localStorage.removeItem(TOKEN_KEY); setUser(null); }, []);
  const value = useMemo(() => ({ user, setUser, refresh, signIn, signOut }), [user, refresh, signIn, signOut]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export const useAuth = () => useContext(AuthContext);
export const useApi = () => http;
export const useMe = () => useContext(AuthContext).user;
export const avatarUrl = (u) => (u?.has_avatar ? `${API}/avatars/${u.user_id}?v=${u.avatar_v || 0}` : u?.discord_avatar || "");
export const displayName = (u) => u?.username || u?.email || "account";
