export type PlatformPreferences = {
  reduceMotion: boolean;
  largeText: boolean;
};

export const PREFERENCES_KEY = "imagina.platform.preferences";
export const PREFERENCES_EVENT = "imagina:preferences";

export const DEFAULT_PREFERENCES: PlatformPreferences = {
  reduceMotion: false,
  largeText: false,
};

export function parsePreferences(raw: string | null): PlatformPreferences {
  if (!raw) return { ...DEFAULT_PREFERENCES };
  try {
    const value = JSON.parse(raw) as Partial<PlatformPreferences> | null;
    return {
      reduceMotion: value?.reduceMotion === true,
      largeText: value?.largeText === true,
    };
  } catch {
    return { ...DEFAULT_PREFERENCES };
  }
}

export function loadPreferences(storage?: Storage): PlatformPreferences {
  if (storage === undefined) {
    if (typeof window === "undefined") return { ...DEFAULT_PREFERENCES };
    storage = window.localStorage;
  }
  return parsePreferences(storage.getItem(PREFERENCES_KEY));
}

export function savePreferences(preferences: PlatformPreferences, storage?: Storage): void {
  if (storage === undefined) {
    if (typeof window === "undefined") return;
    storage = window.localStorage;
  }
  storage.setItem(PREFERENCES_KEY, JSON.stringify(preferences));
}

export function applyPreferences(
  preferences: PlatformPreferences,
  root?: HTMLElement,
): void {
  if (root === undefined) {
    if (typeof document === "undefined") return;
    root = document.documentElement;
  }
  root.dataset.motion = preferences.reduceMotion ? "reduced" : "auto";
  root.dataset.text = preferences.largeText ? "large" : "normal";
}
