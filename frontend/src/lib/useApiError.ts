import { useQueryClient } from "@tanstack/react-query";
import { App } from "antd";
import { useCallback } from "react";

import { ApiError } from "../api/client";

/**
 * mutation 共用的錯誤處理。
 * 409 代表資料已被別人（或另一個分頁）改動：以警告顯示後端訊息，並重新抓取畫面上的資料，
 * 讓使用者立刻看到最新狀態——這就是併行控制在介面上的樣子。
 */
export function useApiError() {
  const { message } = App.useApp();
  const queryClient = useQueryClient();
  return useCallback(
    (error: unknown) => {
      const e = error as ApiError;
      if (e.status === 409) {
        message.warning(e.message);
        void queryClient.invalidateQueries();
      } else {
        message.error(e.message ?? "發生錯誤");
      }
    },
    [message, queryClient],
  );
}
