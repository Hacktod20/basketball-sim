"use client";

import { useSyncExternalStore } from "react";

function subscribeToTimeZone() {
  return () => undefined;
}

function getUserTimeZoneSnapshot() {
  return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
}

function getServerTimeZoneSnapshot() {
  return "UTC";
}

export function useUserTimeZone() {
  return useSyncExternalStore(
    subscribeToTimeZone,
    getUserTimeZoneSnapshot,
    getServerTimeZoneSnapshot,
  );
}
