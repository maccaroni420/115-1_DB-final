import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, ReactNode, useCallback, useContext, useEffect, useMemo, useState } from "react";

import { setUnauthenticatedHandler, tokenStore } from "../api/client";
import { authApi } from "../api/endpoints";
import type { Account, AuthResult } from "../api/types";

interface AuthState {
  account: Account | null;
  /** 有登入憑證但帳號資料還在載入 */
  loading: boolean;
  signIn: (result: AuthResult) => void;
  signOut: () => void;
  refresh: () => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [hasToken, setHasToken] = useState(() => tokenStore.get() !== null);

  // 帳號資料以伺服器為準：每次重新整理或切回分頁都重抓，
  // 審核通過、被停權等狀態改變不必重新登入就會反映。
  const me = useQuery({
    queryKey: ["me"],
    queryFn: authApi.me,
    enabled: hasToken,
    retry: false,
    staleTime: 30_000,
  });

  const signOut = useCallback(() => {
    tokenStore.clear();
    setHasToken(false);
    queryClient.clear();
  }, [queryClient]);

  const signIn = useCallback(
    (result: AuthResult) => {
      tokenStore.set(result.token);
      queryClient.clear();
      queryClient.setQueryData(["me"], result.account);
      setHasToken(true);
    },
    [queryClient],
  );

  useEffect(() => {
    setUnauthenticatedHandler(signOut);
  }, [signOut]);

  const value = useMemo<AuthState>(
    () => ({
      account: hasToken ? (me.data ?? null) : null,
      loading: hasToken && me.isPending,
      signIn,
      signOut,
      refresh: () => void me.refetch(),
    }),
    [hasToken, me, signIn, signOut],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth 必須在 AuthProvider 內使用");
  return ctx;
}

/** Staff 是否已可使用專屬功能（帳號啟用且收容所為合作夥伴）。 */
export function isActiveStaff(account: Account | null): boolean {
  return account?.role === "STAFF" && account.status === "ACTIVE" && account.partner_status === "APPROVED";
}
