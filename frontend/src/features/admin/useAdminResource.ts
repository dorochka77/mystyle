"use client";

import { useEffect, useState } from "react";
import { adminGet, type AdminGetPath } from "@/features/admin/admin";
import { buildUrl, type ApiResponse } from "@/shared/api/client";

/** Поздний ответ предыдущего фильтра не подменяет текущую страницу. */
export function useAdminResource<P extends AdminGetPath>(
  path: P,
  query?: Record<string, string>,
  reload = 0,
) {
  type T = ApiResponse<"get", P>;
  const key = `${buildUrl(path, { query })}#${reload}`;
  const [state, setState] = useState<{ key: string; data: T | null; error: string | null }>({ key: "", data: null, error: null });
  useEffect(() => {
    let current = true;
    void adminGet(path, query).then((r) => {
      if (current) setState({ key, data: r.ok ? r.data : null, error: r.ok ? null : r.message });
    });
    return () => { current = false; };
    // key однозначно задаётся path, query и reload
  }, [key]);
  return state.key === key ? state : { key, data: null, error: null };
}
