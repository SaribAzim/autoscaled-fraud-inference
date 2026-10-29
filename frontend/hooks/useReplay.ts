"use client";

import { useEffect, useState } from "react";
import { loadReplay } from "@/lib/replay";

export function useReplayData<T>(name: string): T | null {
  const [data, setData] = useState<T | null>(null);
  useEffect(() => {
    let alive = true;
    loadReplay<T>(name)
      .then((d) => alive && setData(d))
      .catch(() => alive && setData(null));
    return () => {
      alive = false;
    };
  }, [name]);
  return data;
}
