import { Result, Spin } from "antd";
import { ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";

import type { Role } from "../api/types";
import { useAuth } from "./AuthContext";

/** 路由守衛：未登入導向登入頁（登入後回到原頁），角色不符顯示無權限。 */
export function RequireRole({ roles, children }: { roles?: Role[]; children: ReactNode }) {
  const { account, loading } = useAuth();
  const location = useLocation();

  if (loading) return <Spin size="large" style={{ display: "block", margin: "120px auto" }} />;
  if (!account) {
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  }
  if (roles && !roles.includes(account.role)) {
    return <Result status="403" title="沒有權限" subTitle="你的帳號無法使用這個頁面。" />;
  }
  return <>{children}</>;
}
