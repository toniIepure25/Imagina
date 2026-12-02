"use client";

import { useEffect } from "react";

import { reloadPreferences } from "@/lib/preferencesStore";

export default function PreferenceSync() {
  useEffect(() => {
    reloadPreferences();
    const sync = () => reloadPreferences();
    window.addEventListener("storage", sync);
    return () => window.removeEventListener("storage", sync);
  }, []);
  return null;
}
