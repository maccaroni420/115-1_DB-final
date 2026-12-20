import { CloseOutlined, RobotOutlined } from "@ant-design/icons";
import { useQuery } from "@tanstack/react-query";
import { FloatButton } from "antd";
import { useState } from "react";
import { useLocation } from "react-router-dom";

import { assistantApi } from "../../api/assistant";
import { useAuth } from "../../auth/AuthContext";
import { AssistantPanel } from "./AssistantPanel";

const USER_PET = /^\/pets\/(\d+)$/;
const STAFF_PET = /^\/staff\/pets\/(\d+)$/;

/**
 * 右下角 AI 助理氣泡（全域）。
 * - 飼主：每一頁都有；在寵物詳情頁預設對象是那隻寵物，其他頁由後端用名字比對。
 * - 收容所員工：只在員工寵物詳情頁出現（對象固定為該寵物）。
 * - 管理者、未登入、後端沒有 LLM 金鑰或 MongoDB 沒開：不顯示。
 */
export function AssistantBubble() {
  const { account } = useAuth();
  const { pathname } = useLocation();
  const [open, setOpen] = useState(false);

  const staffMatch = STAFF_PET.exec(pathname);
  const userMatch = USER_PET.exec(pathname);
  const visible = account?.role === "USER" || (account?.role === "STAFF" && staffMatch !== null);
  const status = useQuery({
    queryKey: ["assistant-status", account?.account_id],
    queryFn: assistantApi.status,
    enabled: visible,
    staleTime: 5 * 60 * 1000,
    retry: false,
  });
  if (!visible || !status.data?.enabled) return null;

  const match = account?.role === "STAFF" ? staffMatch : userMatch;
  const petId = match ? Number(match[1]) : null;

  return (
    <>
      {open && <AssistantPanel key={petId ?? "none"} petId={petId} onClose={() => setOpen(false)} />}
      <FloatButton
        type="primary"
        icon={open ? <CloseOutlined /> : <RobotOutlined />}
        tooltip={open ? "關閉 AI 助理" : "AI 助理：用說的記錄寵物近況"}
        onClick={() => setOpen((v) => !v)}
        style={{ right: 24, bottom: 24, width: 52, height: 52 }}
      />
    </>
  );
}
