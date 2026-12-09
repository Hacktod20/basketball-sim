"use client";

import { useCallback, useEffect, useState } from "react";

const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8080"
).replace(/\/+$/, "");

export interface ApiPage<T> {
  data: T[];
  pagination?: {
    limit: number;
    next_cursor: string | number | null;
  };
}

export class ApiRequestError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiRequestError";
    this.status = status;
    this.code = code;
  }
}

export async function fetchApi<T>(
  path: string,
  signal?: AbortSignal,
): Promise<T> {
  const response = await fetch(`${API_BASE_URL}/api/v1${path}`, {
    cache: "no-store",
    headers: { Accept: "application/json" },
    signal,
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null) as {
      error?: { code?: string; message?: string };
    } | null;
    throw new ApiRequestError(
      response.status,
      body?.error?.code ?? "request_failed",
      body?.error?.message ?? `API request failed (${response.status})`,
    );
  }
  return response.json() as Promise<T>;
}

export interface ApiResource<T> {
  data: T | undefined;
  error: string | undefined;
  isLoading: boolean;
  reload: () => void;
}

export function useApiResource<T>(
  path: string | null,
  refreshIntervalMs?: number,
): ApiResource<T> {
  const [state, setState] = useState<{
    path: string | null;
    data: T | undefined;
    error: string | undefined;
    isLoading: boolean;
  }>({
    path,
    data: undefined,
    error: undefined,
    isLoading: path !== null,
  });
  const [revision, setRevision] = useState(0);
  const reload = useCallback(() => setRevision((value) => value + 1), []);

  useEffect(() => {
    if (path === null) {
      return;
    }
    let active = true;
    let requestInFlight = false;
    const controller = new AbortController();
    const load = () => {
      if (requestInFlight) return;
      requestInFlight = true;
      fetchApi<T>(path, controller.signal)
        .then((data) => {
          if (active) {
            setState({ path, data, error: undefined, isLoading: false });
          }
        })
        .catch((cause: unknown) => {
          if (
            !active ||
            (cause instanceof DOMException && cause.name === "AbortError")
          ) return;
          setState((current) => ({
            path,
            data: current.path === path ? current.data : undefined,
            error: cause instanceof Error ? cause.message : "API request failed",
            isLoading: false,
          }));
        })
        .finally(() => {
          requestInFlight = false;
        });
    };
    load();
    const intervalId = refreshIntervalMs && refreshIntervalMs > 0
      ? window.setInterval(load, refreshIntervalMs)
      : undefined;
    return () => {
      active = false;
      controller.abort();
      if (intervalId !== undefined) window.clearInterval(intervalId);
    };
  }, [path, refreshIntervalMs, revision]);

  const matchesPath = state.path === path;
  return {
    data: path !== null && matchesPath ? state.data : undefined,
    error: path !== null && matchesPath ? state.error : undefined,
    isLoading: path !== null && (!matchesPath || state.isLoading),
    reload,
  };
}

export function apiUrl(path: string): string {
  return `${API_BASE_URL}/api/v1${path}`;
}
