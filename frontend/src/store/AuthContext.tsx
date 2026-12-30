import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, setAccessToken, setAuthFailureHandler } from "@/api/client";
import type { User } from "@/types";

interface AuthContextValue {
  user: User | null;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
  hasPermission: (perm: string) => boolean;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

const SESSION_HINT_KEY = "praviz_has_session";

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  const clearAuth = useCallback(() => {
    setAccessToken(null);
    setUser(null);
    localStorage.removeItem(SESSION_HINT_KEY);
  }, []);

  const refreshUser = useCallback(async () => {
    const res = await api.get<User>("/auth/me");
    setUser(res.data);
  }, []);

  useEffect(() => {
    setAuthFailureHandler(clearAuth);
    if (localStorage.getItem(SESSION_HINT_KEY) !== "1") {
      setIsLoading(false);
      return;
    }
    let active = true;
    (async () => {
      try {
        const res = await api.post("/auth/refresh");
        if (active && res.data?.access_token) {
          setAccessToken(res.data.access_token);
          setUser(res.data.user);
        }
      } catch {
        if (active) clearAuth();
      } finally {
        if (active) setIsLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [clearAuth]);

  const login = useCallback(async (email: string, password: string) => {
    const res = await api.post("/auth/login", { email, password });
    if (!res.data?.access_token || !res.data?.user) {
      throw new Error(
        "Backend API URL is misconfigured (received unexpected response). Check VITE_API_BASE_URL on Render."
      );
    }
    setAccessToken(res.data.access_token);
    setUser(res.data.user);
    localStorage.setItem(SESSION_HINT_KEY, "1");
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.post("/auth/logout");
    } finally {
      clearAuth();
    }
  }, [clearAuth]);

  const hasPermission = useCallback(
    (perm: string) => {
      if (!user) return false;
      if (user.is_founder) return true;
      return (user.permissions || []).includes(perm);
    },
    [user]
  );

  return (
    <AuthContext.Provider value={{ user, isLoading, login, logout, refreshUser, hasPermission }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
