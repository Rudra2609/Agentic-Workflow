"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback } from "react";

/**
 * One query-string value as page state, so a tab or selection has its own address (shareable, survives a reload,
 * Back/Forward move between them). Setting the fallback (or null) removes the parameter to keep URLs short.
 * `push` adds a history entry (tabs); `replace` does not (selections clicked often).
 * Pages that use this must render inside <Suspense> (Next.js needs it for useSearchParams).
 */
type Mode = "push" | "replace";
type Setter = (value: string | null) => void;
export function useUrlParam(name: string, fallback: string, mode?: Mode): [string, Setter];
export function useUrlParam(name: string, fallback: null, mode?: Mode): [string | null, Setter];
export function useUrlParam(name: string, fallback: string | null, mode: Mode = "push"): [string | null, Setter] {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const value = params.get(name) ?? fallback;

  const setValue = useCallback(
    (next: string | null) => {
      const qs = new URLSearchParams(window.location.search);
      if (next === null || next === fallback) qs.delete(name);
      else qs.set(name, next);
      const s = qs.toString();
      const url = s ? `${pathname}?${s}` : pathname;
      if (mode === "push") router.push(url, { scroll: false });
      else router.replace(url, { scroll: false });
    },
    [fallback, mode, name, pathname, router],
  );

  return [value, setValue];
}
