"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  ApiError,
  api,
  clearSessionHint,
  hasSessionHint,
  refreshSession,
  refreshSettled,
  setAccessToken,
  setSessionHandler,
  setSessionLostHandler,
} from "./api";
import type { AuthResponse, User } from "./types";

type AuthState = {
  user: User | null;
  /** False until the first refresh attempt has finished, so pages can wait instead of flashing "log in". */
  ready: boolean;
  isStaff: boolean;
  login: (email: string, password: string) => Promise<User>;
  register: (name: string, email: string, password: string) => Promise<User>;
  /** Resolves false if the server could not be told; this browser is signed out either way. */
  logout: () => Promise<boolean>;
  /** True from the moment the user asks to sign out, so guards do not send them to the login page. */
  signingOut: boolean;
  setUser: (user: User) => void;
};

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const queryClient = useQueryClient();

  useEffect(() => {
    let alive = true;
    setSessionLostHandler(() => {
      setUser(null);
      queryClient.clear();
    });
    // Another tab may have signed in as someone else: the shared cookie then refreshes into
    // their session. Follow it openly instead of showing one name over another person's data.
    setSessionHandler((session) => {
      setUser((current) => {
        if (current && current.id !== session.user.id) queryClient.clear();
        return current?.id === session.user.id ? current : session.user;
      });
    });
    (hasSessionHint() ? refreshSession() : Promise.resolve("expired" as const)).then(() => {
      if (alive) setReady(true);
    });
    return () => {
      alive = false;
      setSessionLostHandler(null);
      setSessionHandler(null);
    };
  }, [queryClient]);

  const login = useCallback(
    async (email: string, password: string) => {
      // Let a refresh that is still under way finish first, or it could overwrite this login.
      await refreshSettled();
      const data = await api<AuthResponse>("/auth/login", { method: "POST", body: { email, password } });
      setAccessToken(data.access_token);
      setSigningOut(false);
      queryClient.clear();
      setUser(data.user);
      return data.user;
    },
    [queryClient],
  );

  const register = useCallback(
    async (name: string, email: string, password: string) => {
      // Registration returns the user, not a token (README walkthrough), so log in straight after.
      await api<User>("/auth/register", { method: "POST", body: { name, email, password } });
      return login(email, password);
    },
    [login],
  );

  const logout = useCallback(async () => {
    setSigningOut(true);
    // api() renews an expired access token and retries, so the server really ends the session
    // even when the tab has been idle for longer than the token lives.
    let ended = true;
    try {
      await api<void>("/auth/logout", { method: "POST" });
    } catch (error) {
      ended = error instanceof ApiError && error.status === 401;
    }
    // Whatever the server said, this browser forgets the session.
    clearSessionHint();
    setAccessToken(null);
    setUser(null);
    queryClient.clear();
    return ended;
  }, [queryClient]);

  const value = useMemo<AuthState>(
    () => ({
      user,
      ready,
      isStaff: user?.role === "super_admin" || user?.role === "tutor",
      login,
      register,
      logout,
      signingOut,
      setUser,
    }),
    [user, ready, signingOut, login, register, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

export const homeFor = (user: User) => (user.role === "learner" ? "/jifunze" : "/studio");
