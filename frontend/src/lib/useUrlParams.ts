import { useCallback } from "react";
import { useSearchParams } from "react-router-dom";

/**
 * 把篩選條件存在網址的查詢字串：可分享連結、上一頁會回到原本的條件，
 * 重新整理也不會遺失。
 */
export function useUrlParams() {
  const [params, setParams] = useSearchParams();

  const str = (key: string) => params.get(key) ?? undefined;
  const num = (key: string) => {
    const v = params.get(key);
    const n = v === null || v === "" ? NaN : Number(v);
    return Number.isFinite(n) ? n : undefined;
  };
  const nums = (key: string) => params.getAll(key).map(Number).filter(Number.isFinite);
  const strs = (key: string) => params.getAll(key).filter((v) => v !== "");
  const bool = (key: string) => {
    const v = params.get(key);
    return v === null ? undefined : v === "true";
  };

  /** 更新一或多個參數；除非明確指定，否則回到第一頁。 */
  const set = useCallback(
    (patch: Record<string, string | number | boolean | number[] | string[] | undefined | null>) => {
      setParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          if (!("page" in patch)) next.delete("page");
          for (const [key, value] of Object.entries(patch)) {
            next.delete(key);
            if (Array.isArray(value)) value.forEach((v) => next.append(key, String(v)));
            else if (value !== undefined && value !== null && value !== "") next.set(key, String(value));
          }
          return next;
        },
        { replace: true },
      );
    },
    [setParams],
  );

  const clear = useCallback(() => setParams({}, { replace: true }), [setParams]);

  return { str, num, nums, strs, bool, set, clear, hasAny: [...params.keys()].some((k) => k !== "page") };
}
