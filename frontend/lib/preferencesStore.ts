import {
  applyPreferences,
  DEFAULT_PREFERENCES,
  loadPreferences,
  savePreferences,
  type PlatformPreferences,
} from "./preferences";

let cached: PlatformPreferences = DEFAULT_PREFERENCES;
let loaded = false;
const listeners = new Set<() => void>();

export function getPreferences(): PlatformPreferences {
  if (!loaded && typeof window !== "undefined") {
    cached = loadPreferences();
    loaded = true;
  }
  return cached;
}

export function subscribePreferences(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function reloadPreferences(): void {
  cached = loadPreferences();
  loaded = true;
  applyPreferences(cached);
  listeners.forEach((listener) => listener());
}

export function setPreference(
  key: keyof PlatformPreferences,
  value: boolean,
): void {
  cached = { ...getPreferences(), [key]: value };
  savePreferences(cached);
  applyPreferences(cached);
  listeners.forEach((listener) => listener());
}
